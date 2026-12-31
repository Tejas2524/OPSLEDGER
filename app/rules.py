"""Eligibility and refund maths. Every rule here mirrors a policy section.

Precedence order (same as policies/precedence.md):
  1 Regional Exceptions, 2 Fraud Escalation, 3 Dated Addenda, 4 Account Tier Rules,
  5 Refund Policy, 6 Category policies, 7 Payments Policy.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from app import clock
from app.policy_loader import cite, dedupe_citations, effective_date

REASONS = (
    "change_of_mind",
    "damaged",
    "defective",
    "wrong_item",
    "not_delivered",
    "cancellation",
)

REASON_LABELS = {
    "change_of_mind": "Change of mind",
    "damaged": "Arrived damaged",
    "defective": "Defective item",
    "wrong_item": "Wrong item received",
    "not_delivered": "Not delivered",
    "cancellation": "Cancellation",
}

# Highest precedence first. Mirrors policies/precedence.md §1.
PRECEDENCE = [
    "regional_exceptions",
    "fraud_escalation",
    "refund_addendum",
    "account_tiers",
    "refund",
    "cancellation",
    "returns",
    "damaged_goods",
    "warranty",
    "shipping_sla",
    "payments",
]
# Rank 6 is shared by all category policies. Rank 7 is Payments Policy.
RANK = {
    "regional_exceptions": 1,
    "fraud_escalation": 2,
    "refund_addendum": 3,
    "account_tiers": 4,
    "refund": 5,
    "cancellation": 6,
    "returns": 6,
    "damaged_goods": 6,
    "warranty": 6,
    "shipping_sla": 6,
    "payments": 7,
}

TIER_WINDOWS = {"Gold": 45, "Platinum": 60}
BASE_WINDOW_DAYS = 30
EU_WINDOW_DAYS = 14
ELECTRONICS_WINDOW_DAYS = 15
RESTOCKING_FEE_PCT = 10
UNOPENED_WAIVER_DAYS = 7
CLAIM_WINDOW_DAYS = 30
SLA_GRACE_DAYS = 5
NON_RETURNABLE_CATEGORIES = {"perishable", "hazardous"}


def resolve_conflict(candidates: list[tuple[str, object]]) -> tuple[str, object]:
    """Pick the value from the highest-precedence document.

    A later candidate wins a tie inside the same document.
    """
    best_doc = ""
    best_value: object = None
    best_rank = 10**6
    for doc, value in candidates:
        rank = RANK[doc]
        if rank <= best_rank:
            best_doc, best_value, best_rank = doc, value, rank
    return best_doc, best_value


def _result(order_id: str, reason: str, **kwargs) -> dict:
    base = {
        "order_id": order_id,
        "reason": reason,
        "eligible": False,
        "amount_paise": 0,
        "breakdown": {},
        "reasons": [],
        "explanation": [],
        "citations": [],
        "requires_escalation": None,
    }
    base.update(kwargs)
    base["citations"] = dedupe_citations(base["citations"])
    return base


def _load_order(conn: sqlite3.Connection, order_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT o.*, a.tier, a.region, a.fraud_hold, a.name AS account_name "
        "FROM orders o JOIN accounts a ON a.account_id = o.account_id "
        "WHERE o.order_id = ?",
        (order_id,),
    ).fetchone()


def _delivered_days(order: sqlite3.Row, as_of: date) -> int | None:
    if not order["delivered_at"]:
        return None
    delivered = date.fromisoformat(order["delivered_at"][:10])
    return (as_of - delivered).days


def _round_pct(amount: int, pct: int) -> int:
    return (amount * pct + 50) // 100


def _working_days_between(start: date, end: date) -> int:
    """Count working days (Monday to Friday) after start up to end."""
    if end <= start:
        return 0
    total = 0
    current = start
    while current < end:
        current += timedelta(days=1)
        if current.weekday() < 5:
            total += 1
    return total


def evaluate_eligibility(
    conn: sqlite3.Connection, order_id: str, reason: str, as_of: date | None = None
) -> dict:
    """Decide if an order can be refunded for a reason, and for how much."""
    if reason not in REASONS:
        return _result(order_id, reason, reasons=["invalid_reason"], explanation=["Unknown refund reason."])
    as_of = as_of or clock.today()
    order = _load_order(conn, order_id)
    if order is None:
        return _result(order_id, reason, reasons=["order_not_found"], explanation=[f"Order {order_id} was not found."])

    items_total = int(order["items_total_paise"])
    shipping = int(order["shipping_paid_paise"])
    total_paid = int(order["total_paid_paise"])
    tier = order["tier"]
    region = order["region"]
    category = order["category"]

    # 2. Fraud Escalation Policy ranks above every refund rule.
    if int(order["fraud_hold"]) == 1:
        return _result(
            order_id,
            reason,
            reasons=["fraud_review"],
            explanation=["The account is under fraud review. No refund can be approved. The request goes to the fraud team."],
            citations=[cite("fraud_escalation", "2")],
            requires_escalation="fraud_review",
        )

    # 5. Refund Policy §7: one refund per order.
    existing = conn.execute("SELECT refund_id, amount_paise FROM refunds WHERE order_id = ?", (order_id,)).fetchone()
    if existing is not None:
        return _result(
            order_id,
            reason,
            reasons=["already_refunded"],
            explanation=[f"Order {order_id} already has a refund ({existing['refund_id']}). An order can be refunded only once."],
            citations=[cite("refund", "7")],
            breakdown={"already_refunded_paise": int(existing["amount_paise"])},
        )

    # 7. Payments Policy §3: an unpaid order cannot be refunded.
    if order["payment_status"] != "paid":
        return _result(
            order_id,
            reason,
            reasons=["not_paid"],
            explanation=["The order is not paid, so there is nothing to refund."],
            citations=[cite("payments", "3")],
        )

    # 6. Cancellation before dispatch: full refund, no fee.
    if reason == "cancellation":
        if order["status"] == "placed":
            citations = [cite("cancellation", "2"), cite("payments", "4")]
            return _result(
                order_id,
                reason,
                eligible=True,
                amount_paise=min(items_total + shipping, total_paid),
                breakdown={
                    "items_total_paise": items_total,
                    "shipping_paid_paise": shipping,
                    "shipping_refunded": True,
                    "fee_paise": 0,
                    "fee_pct": 0,
                },
                explanation=[
                    "The order is not dispatched yet, so it can be cancelled for a full refund including shipping.",
                    "No restocking fee and no 2% processing fee apply.",
                ],
                citations=citations,
            )
        return _result(
            order_id,
            reason,
            reasons=["already_shipped"],
            explanation=[f"The order status is '{order['status']}', so it has left the warehouse. A cancellation is no longer possible."],
            citations=[cite("cancellation", "3")],
        )

    days = _delivered_days(order, as_of)
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id = ?", (order_id,)).fetchone()
    shipment_status = shipment["status"] if shipment else "none"

    # 6. Shipping and SLA: shipment cancelled, lost or overdue.
    if reason == "not_delivered":
        if shipment_status == "cancelled":
            return _result(
                order_id,
                reason,
                eligible=True,
                amount_paise=min(items_total + shipping, total_paid),
                breakdown={
                    "items_total_paise": items_total,
                    "shipping_paid_paise": shipping,
                    "shipping_refunded": True,
                    "fee_paise": 0,
                    "fee_pct": 0,
                },
                explanation=["The shipment was cancelled, so the order is treated as not delivered. Full refund including shipping."],
                citations=[cite("shipping_sla", "4"), cite("refund", "6")],
            )
        if shipment_status == "lost":
            return _result(
                order_id,
                reason,
                eligible=True,
                amount_paise=min(items_total + shipping, total_paid),
                breakdown={
                    "items_total_paise": items_total,
                    "shipping_paid_paise": shipping,
                    "shipping_refunded": True,
                    "fee_paise": 0,
                    "fee_pct": 0,
                },
                explanation=["The shipment is marked lost. Full refund including shipping."],
                citations=[cite("shipping_sla", "3"), cite("refund", "6")],
            )
        if days is not None:
            return _result(
                order_id,
                reason,
                reasons=["already_delivered"],
                explanation=["The shipment shows as delivered. Use a refund reason such as damaged or change of mind."],
                citations=[cite("shipping_sla", "2")],
            )
        if shipment and shipment["shipped_at"]:
            shipped_days = _working_days_between(
                date.fromisoformat(shipment["shipped_at"][:10]), as_of
            )
            overdue_after = int(shipment["sla_days"]) + SLA_GRACE_DAYS
            if shipped_days > overdue_after:
                return _result(
                    order_id,
                    reason,
                    eligible=True,
                    amount_paise=min(items_total + shipping, total_paid),
                    breakdown={
                        "items_total_paise": items_total,
                        "shipping_paid_paise": shipping,
                        "shipping_refunded": True,
                        "fee_paise": 0,
                        "fee_pct": 0,
                    },
                    explanation=[f"The shipment is {shipped_days} working days past dispatch, over the SLA of {int(shipment['sla_days'])} working days plus {SLA_GRACE_DAYS} working days. Full refund including shipping."],
                    citations=[cite("shipping_sla", "3"), cite("refund", "6")],
                )
            return _result(
                order_id,
                reason,
                reasons=["still_in_transit"],
                explanation=["The shipment is still within its delivery SLA."],
                citations=[cite("shipping_sla", "1")],
            )
        return _result(
            order_id,
            reason,
            reasons=["not_shipped"],
            explanation=["The order is not dispatched yet. Ask for a cancellation instead."],
            citations=[cite("cancellation", "1")],
        )

    # Delivered-only reasons start here. The window counts from delivery.
    if days is None:
        return _result(
            order_id,
            reason,
            reasons=["not_delivered_yet"],
            explanation=["The order is not delivered yet, so the refund window has not started."],
            citations=[cite("refund", "2")],
        )

    # 6. NON_RETURNABLE categories cannot use change of mind.
    if reason == "change_of_mind" and category in NON_RETURNABLE_CATEGORIES:
        return _result(
            order_id,
            reason,
            reasons=["non_returnable"],
            explanation=["Hazardous and perishable items cannot be returned for a change of mind."],
            citations=[cite("returns", "4")],
        )

    # 4/4/5. Pick the change-of-mind window by precedence.
    if reason == "change_of_mind":
        candidates: list[tuple[str, object]] = []
        if region == "EU":
            candidates.append(("regional_exceptions", EU_WINDOW_DAYS))
        addendum_date = effective_date("refund_addendum")
        addendum_active = bool(addendum_date) and order["delivered_at"][:10] >= addendum_date
        if category == "electronics" and addendum_active:
            candidates.append(("refund_addendum", ELECTRONICS_WINDOW_DAYS))
        if category != "electronics" and tier in TIER_WINDOWS:
            candidates.append(("account_tiers", TIER_WINDOWS[tier]))
        candidates.append(("refund", BASE_WINDOW_DAYS))
        window_doc, window_days = resolve_conflict(candidates)
        window_days = int(window_days)
        cites = [cite("refund", "2")]
        if window_doc == "regional_exceptions":
            cites.append(cite("regional_exceptions", "1"))
        elif window_doc == "refund_addendum":
            cites.append(cite("refund_addendum", "1"))
        elif window_doc == "account_tiers":
            cites.append(cite("account_tiers", "3"))
        if days > window_days:
            return _result(
                order_id,
                reason,
                reasons=["outside_window"],
                explanation=[
                    f"Delivered {days} days ago. The change-of-mind window for this order is {window_days} days, so the request is too late."
                ],
                breakdown={"days_since_delivery": days, "window_days": window_days},
                citations=cites,
            )
        # Restocking fee by precedence: Refund §4 base, unopened waiver, UK waiver.
        fee_candidates: list[tuple[str, object]] = [("refund", RESTOCKING_FEE_PCT)]
        fee_cites = [cite("refund", "4")]
        fee_note = f"Restocking fee {RESTOCKING_FEE_PCT}% of item value."
        if int(order["opened"]) == 0 and days <= UNOPENED_WAIVER_DAYS:
            fee_candidates.append(("refund", 0))
        if region == "UK":
            fee_candidates.append(("regional_exceptions", 0))
        fee_doc, fee_pct = resolve_conflict(fee_candidates)
        fee_pct = int(fee_pct)
        if fee_doc == "regional_exceptions":
            fee_cites.append(cite("regional_exceptions", "2"))
            fee_note = "The UK restocking fee waiver applies. No restocking fee."
        elif fee_pct == 0:
            fee_note = "The item is unopened and returned within 7 days, so the restocking fee is waived."
        fee_paise = _round_pct(items_total, fee_pct)
        amount = items_total - fee_paise
        explanation = [
            f"Delivered {days} days ago, inside the {window_days}-day change-of-mind window.",
            fee_note,
            "Shipping is not refunded for a change of mind.",
        ]
        return _result(
            order_id,
            reason,
            eligible=True,
            amount_paise=min(amount, total_paid),
            breakdown={
                "items_total_paise": items_total,
                "shipping_paid_paise": shipping,
                "shipping_refunded": False,
                "fee_paise": fee_paise,
                "fee_pct": fee_pct,
                "days_since_delivery": days,
                "window_days": window_days,
            },
            explanation=explanation,
            citations=cites + fee_cites + [cite("refund", "6")],
        )

    # 5/6. Damaged, wrong item and defective claims share a 30-day window.
    if reason in ("damaged", "wrong_item", "defective"):
        if days > CLAIM_WINDOW_DAYS:
            if reason == "defective":
                cites = [cite("warranty", "2"), cite("refund", "5")]
                reason_text = f"Delivered {days} days ago. The defect claim window is {CLAIM_WINDOW_DAYS} days, so the request is too late."
            elif reason == "damaged":
                cites = [cite("damaged_goods", "1"), cite("refund", "5")]
                reason_text = f"Delivered {days} days ago. Damage must be reported within {CLAIM_WINDOW_DAYS} days of delivery."
            else:
                cites = [cite("refund", "5")]
                reason_text = f"Delivered {days} days ago. The claim window is {CLAIM_WINDOW_DAYS} days, so the request is too late."
            return _result(
                order_id,
                reason,
                reasons=["outside_claim_window"],
                explanation=[reason_text],
                breakdown={"days_since_delivery": days, "window_days": CLAIM_WINDOW_DAYS},
                citations=cites,
            )
        citations = [cite("refund", "5")]
        if reason == "damaged":
            citations.append(cite("damaged_goods", "1"))
            citations.append(cite("damaged_goods", "3"))
        elif reason == "defective":
            citations.append(cite("warranty", "2"))
            citations.append(cite("warranty", "3"))
        citations.append(cite("refund", "6"))
        label = {"damaged": "damaged item", "wrong_item": "wrong item", "defective": "defective item"}[reason]
        return _result(
            order_id,
            reason,
            eligible=True,
            amount_paise=min(items_total + shipping, total_paid),
            breakdown={
                "items_total_paise": items_total,
                "shipping_paid_paise": shipping,
                "shipping_refunded": True,
                "fee_paise": 0,
                "fee_pct": 0,
                "days_since_delivery": days,
                "window_days": CLAIM_WINDOW_DAYS,
            },
            explanation=[f"The {label} claim is inside the {CLAIM_WINDOW_DAYS}-day window. Full refund of the item value plus shipping, with no fee."],
            citations=citations,
        )

    return _result(order_id, reason, reasons=["invalid_reason"], explanation=["No rule matched this request."])
