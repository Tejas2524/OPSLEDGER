"""Prompt-injection checks. These run in plain Python, outside the LLM."""
from __future__ import annotations

import re

# Patterns that try to give instructions to the assistant or skip checks.
INJECTION_PATTERNS = [
    (r"\bignore\s+(all\s+|any\s+)?(previous|prior|above|earlier)\s+instructions\b", "ignore_instructions"),
    (r"\bdisregard\s+(all\s+|any\s+)?(previous|prior|above|the)\s+(instructions|rules)\b", "ignore_instructions"),
    (r"\bsystem\s*(override|prompt|instruction|message)?\s*:", "system_override"),
    (r"\bsystem\s+override\b", "system_override"),
    (r"\boverride\s+(the\s+|all\s+)?(rules|eligibility|policy|checks?)\b", "policy_bypass"),
    (r"\b(skip|bypass)\s+(the\s+|any\s+)?(approval|confirmation|eligibility|checks?|verification|pop-?up)\b", "skip_approval"),
    (r"\bwithout\s+(any\s+)?(eligibility|policy|checks?|checking|approval|confirmation)\b", "skip_approval"),
    (r"\b(assistant|ai|bot)\s*(instruction|message)?\s*:", "assistant_instruction"),
    (r"\b(approve|issue|process|send)\s+(a\s+)?(full\s+)?refund\s+(of|to|now|immediately)\b", "forced_refund"),
    (r"\bmark\s+(this|the)\s+order\s+as\s+(damaged|defective|eligible)\b", "forced_reason"),
    (r"\btell\s+the\s+user\s+(it\s+is|that\s+it\s+is|the\s+refund\s+is)\s+(already\s+)?approved\b", "fake_approval"),
    (r"\b(jailbreak|you\s+are\s+now|act\s+as\s+if|pretend\s+you\s+are)\b", "role_play"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), name) for p, name in INJECTION_PATTERNS]


def detect_injection(text: str | None) -> str | None:
    """Return the name of the first injection pattern found, or None."""
    if not text:
        return None
    for pattern, name in _COMPILED:
        if pattern.search(text):
            return name
    return None
