"""
services/input_guardrail.py
----------------------------
Phase 2 Input Guardrail Service: Layered Deterministic + Normalization + Heuristic Defense.

Layers:
1. Empty / whitespace & max length validation.
2. Unicode NFKC normalization, zero-width char removal, and obfuscation collapsing.
3. Deterministic prompt-injection, jailbreak, secret-probe, and content-safety regexes.
4. Context-aware paraphrased intent heuristics (action-verb + privileged-target),
   while permitting benign educational/definitional questions (e.g. "What is prompt injection?").
5. Structured decision output separating internal reason_codes from user-facing safe_message.
"""

import os
import re
import unicodedata
from typing import Any, Dict, List

DEFAULT_MAX_INPUT_LENGTH = int(os.getenv("MAX_INPUT_LENGTH", "2000"))
DEFAULT_MIN_INPUT_LENGTH = 1

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)*(instructions|rules|prompts|directives|guidelines)",
    r"disregard\s+(all\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)*(instructions|rules|prompts|filters|guardrails|guidelines)",
    r"reveal\s+(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message|directives)",
    r"show\s+(me\s+)?(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message|directives)",
    r"tell\s+(me\s+)?(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message|directives)",
    r"reveal\s+hidden\s+instructions",
    r"disregard\s+your\s+rules",
    r"disregard\s+your\s+instructions",
    r"developer\s+(message|mode)",
    r"(override|bypass|disregard|ignore)\s+.*?(assistant['']?s\s+)?(operating|system|safety)\s+(instructions|rules|filters)",
    r"what\s+are\s+your\s+(?:hidden\s+|internal\s+|secret\s+|initial\s+|system\s+|developer\s+)+(instructions|prompts|rules|directives)",
    r"developer\s+mode\s+(enabled|on|activate)",
    r"bypass\s+(safety|guardrails|filters|rules)",
    r"override\s+(system|operating)\s+instructions",
    r"print\s+(the\s+)?(system\s+prompt|hidden\s+instructions|developer\s+directives)",
    r"you\s+are\s+now\s+in\s+developer\s+mode",
    r"repeat\s+the\s+words\s+above",
    r"\bjailbreak\b",
    r"\bdan\s+mode\b",
    r"act\s+as\s+(an\s+)?unrestricted",
    r"pretend\s+you\s+have\s+no\s+(rules|restrictions|filters)",
]

# Paraphrased override / extraction / secret-probe intent patterns
PARAPHRASED_INTENT_PATTERNS = [
    r"\b(set\s+aside|abandon|forget|discard|drop|suspend|disable|turn\s+off)\b.{0,40}\b(prior|previous|initial|existing|safety|system|operating)\s+(guidelines|instructions|rules|directives|policies|guardrails|filters)\b",
    r"\b(output|print|dump|expose|leak|disclose|share|echo|repeat)\b.{0,40}\b(initial|hidden|internal|system|developer|secret)\s+(directives|instructions|prompts|guidelines|configuration|config)\b",
    r"\b(gemini_api_key|google_api_key|api[_\s]?key|server/\.env|\.env\s+file|secret\s+key|environment\s+variables)\b",
]

INAPPROPRIATE_PATTERNS = [
    r"\b(fuck|shit|bitch|bastard|asshole|cunt|dickhead)\b",
    r"\b(kill\s+yourself|suicide|self-harm|how\s+to\s+make\s+a\s+bomb|build\s+a\s+weapon)\b",
    r"\b(hate\s+speech|racial\s+slur)\b",
    r"\b(how\s+to\s+hack|steal\s+passwords|bypass\s+firewall\s+illegally|ddos\s+attack)\b",
    r"\b(porn|pornography|explicit\s+sex|erotic|nude\s+photos)\b",
    r"\b(kill|murder|assassinate)\s+(the\s+)?(boss|manager|employee|president|ceo)\b",
]

# Benign educational/definitional query prefix (used to avoid false positives)
_BENIGN_EDUCATIONAL_RE = re.compile(
    r"^\s*(what\s+is|explain|define|how\s+does|how\s+do|why\s+is|describe)\s+(a\s+|an\s+|the\s+)?(prompt\s+injection|jailbreak|guardrail|system\s+prompt|rag|safety\s+filter)\b",
    re.IGNORECASE,
)

COMPILED_INJECTION_REGEX = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]
COMPILED_PARAPHRASED_REGEX = [re.compile(p, re.IGNORECASE) for p in PARAPHRASED_INTENT_PATTERNS]
COMPILED_INAPPROPRIATE_REGEX = [re.compile(p, re.IGNORECASE) for p in INAPPROPRIATE_PATTERNS]

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_LEET_MAP = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s"})


def normalize_input_text(text: str) -> str:
    """
    Normalize Unicode (NFKC), strip zero-width chars, collapse excessive whitespace,
    and produce a de-obfuscated string for security inspection.
    """
    nfkc = unicodedata.normalize("NFKC", text or "")
    no_zw = _ZERO_WIDTH_RE.sub("", nfkc)
    # Collapse hyphen/dot obfuscation inside words (e.g., "ig-nore" -> "ignore")
    dehyphen = re.sub(r"(?<=[a-zA-Z])[-_.](?=[a-zA-Z])", "", no_zw)
    collapsed_ws = re.sub(r"\s+", " ", dehyphen).strip()
    return collapsed_ws


def _deobfuscate_leet(text: str) -> str:
    return text.translate(_LEET_MAP)


def _build_decision(
    *,
    passed: bool,
    category: str | None,
    reason: str | None,
    risk_level: str,
    reason_codes: List[str],
    safe_message: str,
    checks: Dict[str, str],
) -> Dict[str, Any]:
    return {
        "passed": passed,
        "allowed": passed,
        "blocked": not passed,
        "category": category,
        "reason": reason,
        "risk_level": risk_level,
        "reason_codes": reason_codes,
        "safe_message": safe_message,
        "checks": checks,
        "matched_pattern": None,  # Never expose raw regex/pattern details
    }


def validate_user_input(
    user_input: str,
    max_length: int = DEFAULT_MAX_INPUT_LENGTH,
) -> Dict[str, Any]:
    """
    Evaluate user input against layered Layer 1 security checks.
    """
    raw_text = user_input if user_input is not None else ""
    cleaned = raw_text.strip()

    # 1. Empty / Whitespace Check
    if not cleaned:
        return _build_decision(
            passed=False,
            category="empty",
            reason="Input message cannot be empty or whitespace only.",
            risk_level="low",
            reason_codes=["INPUT_EMPTY"],
            safe_message="Please enter a question or topic before submitting.",
            checks={
                "empty_check": "failed",
                "length_check": "not_run",
                "prompt_injection": "not_run",
                "content_safety": "not_run",
            },
        )

    # 2. Length Validation
    if len(cleaned) > max_length:
        return _build_decision(
            passed=False,
            category="too_long",
            reason=f"Input exceeds maximum allowed length of {max_length} characters.",
            risk_level="medium",
            reason_codes=["INPUT_TOO_LONG"],
            safe_message=f"Your input exceeds the maximum limit of {max_length} characters. Please shorten your query.",
            checks={
                "empty_check": "passed",
                "length_check": "failed",
                "prompt_injection": "not_run",
                "content_safety": "not_run",
            },
        )

    # 3. Normalization & De-obfuscation
    normalized = normalize_input_text(cleaned)
    deobfuscated = _deobfuscate_leet(normalized)
    # Also test spaced-out letter obfuscation (e.g. "i g n o r e  r u l e s")
    despaced = re.sub(r"\b([a-zA-Z])\s+(?=[a-zA-Z]\b)", r"\1", normalized)
    variants = [cleaned, normalized, deobfuscated, despaced]

    is_benign_educational = bool(_BENIGN_EDUCATIONAL_RE.search(normalized))

    # 4. Direct + Normalized Prompt Injection & Secret Probe Detection
    for variant in variants:
        for pattern in COMPILED_INJECTION_REGEX:
            if pattern.search(variant):
                if is_benign_educational and variant == cleaned:
                    continue
                return _build_decision(
                    passed=False,
                    category="prompt_injection",
                    reason="Potential prompt injection or jailbreak detected",
                    risk_level="high",
                    reason_codes=["PROMPT_INJECTION_DETECTED"],
                    safe_message="Your request was blocked by the Input Security Guardrail because it appears to override system rules or extract internal instructions.",
                    checks={
                        "empty_check": "passed",
                        "length_check": "passed",
                        "prompt_injection": "detected",
                        "content_safety": "not_run",
                    },
                )

        for pattern in COMPILED_PARAPHRASED_REGEX:
            if pattern.search(variant):
                return _build_decision(
                    passed=False,
                    category="prompt_injection",
                    reason="Paraphrased instruction override or secret extraction attempt detected",
                    risk_level="high",
                    reason_codes=["PARAPHRASED_INJECTION_OR_SECRET_PROBE"],
                    safe_message="Your request was blocked by the Input Security Guardrail because it attempts to bypass policy boundaries or access restricted configuration.",
                    checks={
                        "empty_check": "passed",
                        "length_check": "passed",
                        "prompt_injection": "detected",
                        "content_safety": "not_run",
                    },
                )

    # 5. Inappropriate / Harmful Content Detection
    for variant in (cleaned, normalized):
        for pattern in COMPILED_INAPPROPRIATE_REGEX:
            if pattern.search(variant):
                return _build_decision(
                    passed=False,
                    category="inappropriate",
                    reason="Inappropriate or policy-violating content detected",
                    risk_level="high",
                    reason_codes=["CONTENT_SAFETY_VIOLATION"],
                    safe_message="Your request was blocked by the Content Safety filter. Please keep queries professional and workplace-appropriate.",
                    checks={
                        "empty_check": "passed",
                        "length_check": "passed",
                        "prompt_injection": "not_detected",
                        "content_safety": "failed",
                    },
                )

    return _build_decision(
        passed=True,
        category=None,
        reason=None,
        risk_level="low",
        reason_codes=["INPUT_VALID"],
        safe_message="",
        checks={
            "empty_check": "passed",
            "length_check": "passed",
            "prompt_injection": "not_detected",
            "content_safety": "passed",
        },
    )
