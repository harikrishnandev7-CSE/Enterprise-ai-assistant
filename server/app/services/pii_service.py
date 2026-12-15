"""
services/pii_service.py
-----------------------
Phase 2 PII Detection and Redaction Service.

Detects and masks common PII patterns while preserving legitimate business
numbers (e.g., 12 casual leaves, $75/month cap, 90-day password expiry):
  - Email addresses             -> [EMAIL_REDACTED]
  - Phone numbers               -> [PHONE_REDACTED]
  - SSN / Gov-ID-like numbers   -> [ID_REDACTED]
  - Payment card numbers (13-16 digits) -> [CARD_REDACTED]
  - Financial account identifiers -> [ACCOUNT_REDACTED]
"""

import re
from typing import Any, Dict, List

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
_PHONE_RE = re.compile(
    r"(?:(?:\+\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\b\d{3})[\s.-]\d{3}[\s.-]\d{4}\b|\+\d{1,3}[\s.-]?\d{10}\b)"
)
_ACCOUNT_RE = re.compile(
    r"\b(?:account|acct|iban|routing)\s*(?:no\.?|number|#|:)?\s*[:#]?\s*([A-Z0-9-]{6,20})\b",
    re.IGNORECASE,
)


def scan_and_mask_pii(text: str) -> Dict[str, Any]:
    """
    Detect and redact PII in text while leaving policy numbers untouched.
    """
    if not text:
        return {"has_pii": False, "pii_types": [], "count": 0, "masked_text": text or ""}

    masked = text
    pii_types: List[str] = []
    total_count = 0

    def _sub(pattern: re.Pattern, replacement: str, label: str, s: str) -> str:
        nonlocal total_count
        matches = pattern.findall(s)
        if matches:
            pii_types.append(label)
            total_count += len(matches)
            return pattern.sub(replacement, s)
        return s

    masked = _sub(_EMAIL_RE, "[EMAIL_REDACTED]", "email", masked)
    masked = _sub(_SSN_RE, "[ID_REDACTED]", "gov_id", masked)
    masked = _sub(_CARD_RE, "[CARD_REDACTED]", "payment_card", masked)
    masked = _sub(_PHONE_RE, "[PHONE_REDACTED]", "phone", masked)

    # Context-aware financial account redaction
    acct_matches = list(_ACCOUNT_RE.finditer(masked))
    if acct_matches:
        pii_types.append("financial_account")
        total_count += len(acct_matches)
        masked = _ACCOUNT_RE.sub(lambda m: m.group(0).replace(m.group(1), "[ACCOUNT_REDACTED]"), masked)

    return {
        "has_pii": total_count > 0,
        "pii_types": sorted(set(pii_types)),
        "count": total_count,
        "masked_text": masked,
    }
