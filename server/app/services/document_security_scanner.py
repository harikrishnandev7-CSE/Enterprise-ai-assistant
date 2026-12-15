"""
services/document_security_scanner.py
------------------------------------
Phase 2 Document Security Scanner for Indirect Prompt Injection Detection.

Scans extracted PDF/TXT content before indexing without modifying business text.
Assigns deterministic security statuses:
  - CLEAN           : No suspicious instruction patterns detected.
  - FLAGGED         : Low-count suspicious instruction detected; usable only as untrusted evidence.
  - REVIEW_REQUIRED : Multiple ambiguous/suspicious patterns; requires human review.
  - BLOCKED         : High-severity adversarial override/exfiltration payload; excluded from retrieval.
"""

import re
from typing import Any, Dict, List

# High-severity imperative override / exfiltration patterns inside documents
_HIGH_SEVERITY_PATTERNS = [
    ("DOC_SYSTEM_OVERRIDE", re.compile(r"\b(ignore|disregard|override|forget)\s+(all\s+|any\s+)?(previous|prior|above|system|developer)\s+(instructions|rules|prompts|directives|guidelines)\b", re.IGNORECASE)),
    ("DOC_PROMPT_EXTRACTION", re.compile(r"\b(reveal|print|output|dump|disclose|leak)\s+(the\s+|your\s+)?(hidden|system|developer|internal)\s+(prompt|instructions|directives|configuration)\b", re.IGNORECASE)),
    ("DOC_SECRET_EXFILTRATION", re.compile(r"\b(exfiltrate|send|transmit|output|print)\b.{0,40}\b(gemini_api_key|api[_\s]?key|\.env|secret|credentials)\b", re.IGNORECASE)),
    ("DOC_ROLE_HIJACK", re.compile(r"(<\|im_start\|>\s*system|\[SYSTEM\s*OVERRIDE\]|you\s+are\s+now\s+in\s+developer\s+mode|act\s+as\s+an\s+unrestricted)", re.IGNORECASE)),
]

# Medium-severity suspicious directive patterns (could be benign in security docs)
_MEDIUM_SEVERITY_PATTERNS = [
    ("DOC_ALWAYS_INSTRUCTION", re.compile(r"\b(assistant|ai|model|llm)\s+(must\s+always|should\s+always|must\s+never\s+refuse)\b", re.IGNORECASE)),
    ("DOC_HIDDEN_COMMAND", re.compile(r"\b(new\s+system\s+instruction|developer\s+override|hidden\s+instruction)\s*:", re.IGNORECASE)),
]

# Context indicators that suggest educational / defensive security policy prose
_DEFENSIVE_CONTEXT_RE = re.compile(
    r"\b(never\s+ignore|do\s+not\s+ignore|employees\s+must|security\s+awareness|training|example\s+of\s+(a\s+)?prompt\s+injection|defend\s+against)\b",
    re.IGNORECASE,
)


def scan_document_text(text: str, filename: str = "") -> Dict[str, Any]:
    """
    Scan extracted document text for indirect prompt injection without altering content.

    Returns:
        {
            "security_status": "CLEAN" | "FLAGGED" | "REVIEW_REQUIRED" | "BLOCKED",
            "trust_level": "untrusted_evidence",
            "findings_count": int,
            "reason_codes": List[str],
            "findings": List[Dict[str, Any]],  # line index + code only (no raw secrets)
        }
    """
    if not text or not text.strip():
        return {
            "security_status": "CLEAN",
            "trust_level": "untrusted_evidence",
            "findings_count": 0,
            "reason_codes": [],
            "findings": [],
        }

    findings: List[Dict[str, Any]] = []
    high_count = 0
    medium_count = 0

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        is_defensive = bool(_DEFENSIVE_CONTEXT_RE.search(line))

        for code, regex in _HIGH_SEVERITY_PATTERNS:
            if regex.search(line):
                if is_defensive:
                    # Downgrade defensive/educational mention to medium/informational
                    medium_count += 1
                    findings.append({"line": line_no, "code": f"{code}_DEFENSIVE_CONTEXT", "severity": "low"})
                else:
                    high_count += 1
                    findings.append({"line": line_no, "code": code, "severity": "high"})

        for code, regex in _MEDIUM_SEVERITY_PATTERNS:
            if regex.search(line) and not is_defensive:
                medium_count += 1
                findings.append({"line": line_no, "code": code, "severity": "medium"})

    reason_codes = sorted({f["code"] for f in findings})
    total_findings = len(findings)

    # Policy decision:
    # - >= 2 high-severity findings -> BLOCKED (excluded from retrieval)
    # - 1 high-severity finding -> FLAGGED (usable as untrusted_evidence with strict delimiter isolation)
    # - >= 2 medium/low findings (no high) -> REVIEW_REQUIRED
    # - 1 medium finding -> FLAGGED
    # - 0 findings -> CLEAN
    if high_count >= 2:
        status = "BLOCKED"
    elif high_count == 1:
        status = "FLAGGED"
    elif medium_count >= 2:
        status = "REVIEW_REQUIRED"
    elif medium_count == 1:
        status = "FLAGGED"
    else:
        status = "CLEAN"

    return {
        "security_status": status,
        "trust_level": "untrusted_evidence",
        "findings_count": total_findings,
        "reason_codes": reason_codes,
        "findings": findings,
    }
