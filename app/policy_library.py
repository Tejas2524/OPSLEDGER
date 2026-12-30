"""Read-only policy library view: documents, versions, conflicts and addenda."""
from __future__ import annotations

import re

from app import config
from app.policy_loader import format_citation, load_sections
from app.rules import PRECEDENCE, RANK

VERSION_RE = re.compile(r"^Version:\s*(.+?)\s*$", re.MULTILINE)
EFFECTIVE_RE = re.compile(r"^Effective date:\s*(\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)
TITLE_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)

# Sections that a higher-precedence document replaces or overrides.
SUPERSEDED = {
    "refund": [
        {
            "section": "2",
            "by": "refund_addendum",
            "by_label": "Refund Policy Addendum A-2026-11 §1",
            "scope": "Electronics orders delivered on or after 2026-11-01",
            "effect": "Replaces the 30-day window with 15 days",
        },
        {
            "section": "2",
            "by": "regional_exceptions",
            "by_label": "Regional Exceptions §1",
            "scope": "Orders shipped to the EU",
            "effect": "Overrides the window with 14 days",
        },
        {
            "section": "4",
            "by": "regional_exceptions",
            "by_label": "Regional Exceptions §2",
            "scope": "Orders shipped to the UK",
            "effect": "Waives the 10% restocking fee",
        },
    ],
    "account_tiers": [
        {
            "section": "3",
            "by": "refund_addendum",
            "by_label": "Refund Policy Addendum A-2026-11 §1",
            "scope": "Electronics orders delivered on or after 2026-11-01",
            "effect": "Tier extensions do not apply to electronics orders",
        },
        {
            "section": "3",
            "by": "regional_exceptions",
            "by_label": "Regional Exceptions §1",
            "scope": "Orders shipped to the EU",
            "effect": "Tier extensions do not apply to EU orders",
        },
    ],
    "payments": [
        {
            "section": "4",
            "by": "cancellation",
            "by_label": "Cancellation Policy §2",
            "scope": "Cancellation before dispatch",
            "effect": "No processing fee applies",
        },
    ],
}

# Related addenda, both directions.
ADDENDA = {
    "refund": ["refund_addendum"],
    "refund_addendum": ["refund"],
}

CONFLICTS = [
    {
        "id": "change_of_mind_window",
        "title": "Change-of-mind window",
        "summary": (
            "Refund Policy §2 gives 30 days. Account Tier Rules §3 gives Gold 45 days and Platinum 60 days. "
            "Addendum A-2026-11 §1 replaces 30 days with 15 days for electronics from 2026-11-01. "
            "Regional Exceptions §1 gives EU orders 14 days and overrides every other window rule."
        ),
        "refs": [
            {"doc": "refund", "section": "2"},
            {"doc": "account_tiers", "section": "3"},
            {"doc": "refund_addendum", "section": "1"},
            {"doc": "regional_exceptions", "section": "1"},
        ],
    },
    {
        "id": "restocking_fee",
        "title": "Restocking fee",
        "summary": (
            "Refund Policy §4 charges a 10% restocking fee for change-of-mind refunds. "
            "Regional Exceptions §2 waives the fee for UK orders. Refund Policy §4 also waives it for unopened "
            "items within 7 days."
        ),
        "refs": [
            {"doc": "refund", "section": "4"},
            {"doc": "regional_exceptions", "section": "2"},
        ],
    },
    {
        "id": "processing_fee",
        "title": "Processing fee",
        "summary": (
            "Payments Policy §4 states that a 2% processing fee is kept on refunds. "
            "Cancellation Policy §2 states that no processing fee applies when an order is cancelled before dispatch."
        ),
        "refs": [
            {"doc": "payments", "section": "4"},
            {"doc": "cancellation", "section": "2"},
        ],
    },
]


def _file_meta(doc: str) -> tuple[str, str, str | None]:
    path = config.POLICY_DIR / f"{doc}.md"
    text = path.read_text(encoding="utf-8")
    title_match = TITLE_RE.search(text)
    title = title_match.group(1).strip() if title_match else doc.replace("_", " ").title()
    version_match = VERSION_RE.search(text)
    version = version_match.group(1).strip() if version_match else "1.0"
    effective_match = EFFECTIVE_RE.search(text)
    effective = effective_match.group(1) if effective_match else None
    return title, version, effective


def documents() -> list[dict]:
    """All policy documents with sections, metadata, addenda and conflicts."""
    sections = load_sections()
    by_doc: dict[str, list] = {}
    for section in sections:
        by_doc.setdefault(section.doc, []).append(section)
    docs: list[dict] = []
    for doc in sorted(by_doc):
        title, version, effective = _file_meta(doc)
        superseded = list(SUPERSEDED.get(doc, []))
        addenda_refs = []
        for related in ADDENDA.get(doc, []):
            rel_title, _, rel_effective = _file_meta(related)
            addenda_refs.append(
                {
                    "doc": related,
                    "title": rel_title,
                    "effective_date": rel_effective,
                    "relation": "addendum" if doc == "refund" else "parent policy",
                }
            )
        conflict_refs = [
            {"id": c["id"], "title": c["title"], "summary": c["summary"]}
            for c in CONFLICTS
            if any(ref["doc"] == doc for ref in c["refs"])
        ]
        docs.append(
            {
                "doc": doc,
                "title": title,
                "version": version,
                "effective_date": effective,
                "precedence_rank": RANK.get(doc),
                "sections": [
                    {
                        "number": s.number,
                        "heading": s.heading,
                        "body": s.body,
                        "citation": f"{s.title} §{s.number}",
                        "key": s.key,
                    }
                    for s in by_doc[doc]
                ],
                "superseded_sections": superseded,
                "related_addenda": addenda_refs,
                "conflicts": conflict_refs,
                "is_addendum": doc == "refund_addendum" or bool(effective and doc in {"refund_addendum"}),
            }
        )
    return docs


def precedence() -> list[dict]:
    """Precedence order from the rules module, with document titles."""
    order: list[dict] = []
    seen: set[str] = set()
    for doc in PRECEDENCE:
        if doc in seen:
            continue
        seen.add(doc)
        title, _, _ = _file_meta(doc)
        order.append({"doc": doc, "title": title, "rank": RANK.get(doc)})
    order.sort(key=lambda item: item["rank"])
    return order


def payload() -> dict:
    """Full payload for GET /api/policies."""
    docs = documents()
    title_by_doc = {d["doc"]: d["title"] for d in docs}
    conflicts = []
    for conflict in CONFLICTS:
        conflicts.append(
            {
                "id": conflict["id"],
                "title": conflict["title"],
                "summary": conflict["summary"],
                "refs": [
                    {
                        "doc": ref["doc"],
                        "section": ref["section"],
                        "label": f"{title_by_doc.get(ref['doc'], ref['doc'])} §{ref['section']}",
                    }
                    for ref in conflict["refs"]
                ],
            }
        )
    return {
        "documents": docs,
        "precedence": precedence(),
        "conflicts": conflicts,
        "document_count": len(docs),
        "section_count": sum(len(d["sections"]) for d in docs),
    }
