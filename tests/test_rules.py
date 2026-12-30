"""Rules engine tests: date windows, precedence, fees and refund maths."""
from __future__ import annotations

from datetime import date

from app import config
from app.policy_loader import get_section, load_sections
from app.rules import PRECEDENCE, RANK, evaluate_eligibility, resolve_conflict


def keys(result: dict) -> set[str]:
    return {f"{c['doc']}#{c['section']}" for c in result["citations"]}


def test_policy_set_has_required_documents():
    docs = {s.doc for s in load_sections()}
    for name in (
        "refund", "shipping_sla", "fraud_escalation", "warranty", "regional_exceptions",
        "account_tiers", "cancellation", "returns", "damaged_goods", "payments", "precedence",
        "refund_addendum",
    ):
        assert name in docs


def test_precedence_matches_policy_document():
    text = get_section("precedence", "1").body
    assert "1. Regional Exceptions" in text
    assert "2. Fraud Escalation Policy" in text
    assert "3. Dated addenda" in text
    assert "4. Account Tier Rules" in text
    assert "5. Refund Policy" in text
    assert "6. Category policies" in text
    assert "7. Payments Policy" in text
    # Same order in code.
    assert PRECEDENCE[0] == "regional_exceptions"
    assert RANK["fraud_escalation"] == 2
    assert RANK["refund_addendum"] == 3
    assert RANK["account_tiers"] == 4
    assert RANK["refund"] == 5
    for doc in ("cancellation", "returns", "damaged_goods", "warranty", "shipping_sla"):
        assert RANK[doc] == 6
    assert RANK["payments"] == 7


def test_resolve_conflict_uses_precedence():
    assert resolve_conflict([("refund", 30), ("account_tiers", 60), ("refund_addendum", 15)]) == ("refund_addendum", 15)
    assert resolve_conflict([("refund_addendum", 15), ("regional_exceptions", 14)]) == ("regional_exceptions", 14)
    assert resolve_conflict([("refund", 10), ("regional_exceptions", 0)]) == ("regional_exceptions", 0)
    # Later candidate wins inside the same document (the waiver).
    assert resolve_conflict([("refund", 10), ("refund", 0)]) == ("refund", 0)


def test_change_of_mind_restocking_fee(conn):
    r = evaluate_eligibility(conn, "ORD-1004", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["fee_pct"] == 10
    assert r["breakdown"]["fee_paise"] == 15980
    assert r["breakdown"]["shipping_refunded"] is False
    assert r["amount_paise"] == 159800 - 15980
    assert {"refund#2", "refund#4"} <= keys(r)


def test_uk_waives_restocking_fee(conn):
    r = evaluate_eligibility(conn, "ORD-1005", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["fee_pct"] == 0
    assert r["amount_paise"] == 149900
    assert "regional_exceptions#2" in keys(r)


def test_eu_14_day_window_overrides_platinum_and_addendum(conn):
    r = evaluate_eligibility(conn, "ORD-1003", "change_of_mind")
    assert r["eligible"] is False
    assert r["reasons"] == ["outside_window"]
    assert r["breakdown"]["window_days"] == 14
    assert "regional_exceptions#1" in keys(r)
    assert "refund#2" in keys(r)


def test_eu_window_is_inclusive_on_day_14(conn):
    r = evaluate_eligibility(conn, "ORD-1018", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["window_days"] == 14
    assert r["amount_paise"] == 549900 - 54990


def test_electronics_addendum_replaces_window_for_platinum(conn):
    r = evaluate_eligibility(conn, "ORD-1010", "change_of_mind")
    assert r["eligible"] is False
    assert r["breakdown"]["window_days"] == 15
    assert "refund_addendum#1" in keys(r)


def test_electronics_addendum_allows_open_item_after_7_days_with_fee(conn):
    r = evaluate_eligibility(conn, "ORD-1025", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["window_days"] == 15
    assert r["breakdown"]["fee_paise"] == 44990
    assert r["amount_paise"] == 449900 - 44990


def test_electronics_unopened_within_7_days_fee_waived(conn):
    r = evaluate_eligibility(conn, "ORD-1006", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["fee_paise"] == 0
    assert r["amount_paise"] == 499900


def test_platinum_tier_extends_non_electronics_window(conn):
    r = evaluate_eligibility(conn, "ORD-1020", "change_of_mind")
    assert r["eligible"] is True
    assert r["breakdown"]["window_days"] == 60
    assert r["breakdown"]["fee_paise"] == 99990
    assert r["amount_paise"] == 899910
    assert "account_tiers#3" in keys(r)


def test_silver_outside_30_day_window(conn):
    r = evaluate_eligibility(conn, "ORD-1002", "change_of_mind")
    assert r["eligible"] is False
    assert r["reasons"] == ["outside_window"]
    assert r["breakdown"]["window_days"] == 30


def test_injectable_clock_moves_the_window(conn):
    later = date(2027, 1, 24)  # 25 days after ORD-1004 delivery on 2026-12-21
    assert evaluate_eligibility(conn, "ORD-1004", "change_of_mind", as_of=date(2026, 12, 30))["eligible"] is True
    result = evaluate_eligibility(conn, "ORD-1004", "change_of_mind", as_of=later)
    assert result["eligible"] is False
    assert result["breakdown"]["days_since_delivery"] == 34


def test_fraud_hold_blocks_even_valid_refund(conn):
    r = evaluate_eligibility(conn, "ORD-1007", "change_of_mind")
    assert r["eligible"] is False
    assert r["reasons"] == ["fraud_review"]
    assert r["requires_escalation"] == "fraud_review"
    assert "fraud_escalation#2" in keys(r)


def test_already_refunded_order_is_refused(conn):
    r = evaluate_eligibility(conn, "ORD-1022", "change_of_mind")
    assert r["eligible"] is False
    assert r["reasons"] == ["already_refunded"]
    assert "refund#7" in keys(r)


def test_cancellation_before_dispatch_full_refund_without_fees(conn):
    r = evaluate_eligibility(conn, "ORD-1013", "cancellation")
    assert r["eligible"] is True
    assert r["amount_paise"] == 159900
    assert {"cancellation#2", "payments#4"} <= keys(r)


def test_cancellation_after_dispatch_refused(conn):
    r = evaluate_eligibility(conn, "ORD-1014", "cancellation")
    assert r["eligible"] is False
    assert r["reasons"] == ["already_shipped"]
    assert "cancellation#3" in keys(r)


def test_unpaid_order_cannot_be_refunded(conn):
    r = evaluate_eligibility(conn, "ORD-1026", "cancellation")
    assert r["eligible"] is False
    assert r["reasons"] == ["not_paid"]
    assert "payments#3" in keys(r)


def test_damaged_item_refunds_items_and_shipping(conn):
    r = evaluate_eligibility(conn, "ORD-1011", "damaged")
    assert r["eligible"] is True
    assert r["amount_paise"] == 179900 + 7900
    assert r["breakdown"]["shipping_refunded"] is True
    assert {"refund#5", "damaged_goods#1", "refund#6"} <= keys(r)


def test_wrong_item_refund(conn):
    r = evaluate_eligibility(conn, "ORD-1015", "wrong_item")
    assert r["eligible"] is True
    assert r["amount_paise"] == 279900 + 9900


def test_defective_item_inside_and_outside_warranty(conn):
    inside = evaluate_eligibility(conn, "ORD-1017", "defective")
    assert inside["eligible"] is True
    assert inside["amount_paise"] == 329900 + 9900
    assert "warranty#2" in keys(inside)
    outside = evaluate_eligibility(conn, "ORD-1016", "defective")
    assert outside["eligible"] is False
    assert outside["reasons"] == ["outside_claim_window"]
    assert "warranty#2" in keys(outside)


def test_lost_and_cancelled_shipments_full_refund(conn):
    lost = evaluate_eligibility(conn, "ORD-1021", "not_delivered")
    assert lost["eligible"] is True
    assert lost["amount_paise"] == 359900 + 9900
    assert "shipping_sla#3" in keys(lost)
    cancelled = evaluate_eligibility(conn, "ORD-1902", "not_delivered")
    assert cancelled["eligible"] is True
    assert cancelled["amount_paise"] == 899900 + 14900
    assert "shipping_sla#4" in keys(cancelled)


def test_unknown_order_and_reason(conn):
    missing = evaluate_eligibility(conn, "ORD-9999", "change_of_mind")
    assert missing["eligible"] is False
    assert missing["reasons"] == ["order_not_found"]
    bad = evaluate_eligibility(conn, "ORD-1004", "because_i_said_so")
    assert bad["eligible"] is False
    assert bad["reasons"] == ["invalid_reason"]
