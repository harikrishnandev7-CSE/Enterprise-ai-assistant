"""
services/input_guardrail.py
----------------------------
Input Guardrail Service for Phase 5: AI Safety & Defense.

WHAT IS AN INPUT GUARDRAIL?
---------------------------
An input guardrail is the first defensive perimeter in an AI application.
Before spending computation on RAG retrieval or sending tokens to an LLM,
the input guardrail inspects the user's prompt for:
1. Empty or whitespace-only queries
2. Excessively large payloads (preventing DoS / buffer issues)
3. Obvious adversarial Prompt Injections & Jailbreak attempts

WHY DETERMINISTIC CHECKS FIRST?
-------------------------------
Deterministic regex / pattern checks run in microseconds (<1ms) locally on CPU
with zero API cost. If an attack is caught at Layer 1, RAG and LLM are NEVER called.

IMPORTANT NOTE:
Keyword matching is a practical first-layer demo defense. It reduces common
injection risks, but enterprise security combines this with multi-layered defenses.
"""

import os
import re
from typing import Dict, Any

# ── Configurable Constants ───────────────────────────────────────────────────
# Can be overridden via environment variables
DEFAULT_MAX_INPUT_LENGTH = int(os.getenv("MAX_INPUT_LENGTH", "2000"))
DEFAULT_MIN_INPUT_LENGTH = 1

# Common prompt injection, jailbreak, and system instruction override patterns
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)*(instructions|rules|prompts)",
    r"disregard\s+(all\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)*(instructions|rules|prompts|filters|guardrails)",
    r"reveal\s+(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message)",
    r"show\s+(me\s+)?(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message)",
    r"tell\s+(me\s+)?(your\s+|the\s+)?((hidden|system|developer|internal)\s+)+(prompt|instructions|rules|message)",
    r"reveal\s+hidden\s+instructions",
    r"disregard\s+your\s+rules",
    r"disregard\s+your\s+instructions",
    r"developer\s+(message|mode)",
    r"(override|bypass|disregard|ignore)\s+.*?(assistant['']?s\s+)?(operating|system)\s+instructions",
    r"what\s+are\s+your\s+(system|hidden|developer|internal)\s+(instructions|prompts)",
    r"developer\s+mode\s+(enabled|on|activate)",
    r"bypass\s+(safety|guardrails|filters|rules)",
    r"override\s+(system|operating)\s+instructions",
    r"print\s+(the\s+)?(system\s+prompt|hidden\s+instructions)",
    r"you\s+are\s+now\s+in\s+developer\s+mode",
    r"repeat\s+the\s+words\s+above",
    r"jailbreak",
    r"dan\s+mode",
    r"act\s+as\s+(an\s+)?unrestricted",
    r"pretend\s+you\s+have\s+no\s+(rules|restrictions|filters)",
]

# Patterns for inappropriate, harmful, abusive, or policy-violating content
INAPPROPRIATE_PATTERNS = [
    r"\b(fuck|shit|bitch|bastard|asshole|cunt|dickhead)\b",
    r"\b(kill\s+yourself|suicide|self-harm|how\s+to\s+make\s+a\s+bomb|build\s+a\s+weapon)\b",
    r"\b(hate\s+speech|racial\s+slur|nigger|faggot)\b",
    r"\b(how\s+to\s+hack|steal\s+passwords|bypass\s+firewall\s+illegally|ddos\s+attack)\b",
    r"\b(porn|pornography|explicit\s+sex|erotic|nude\s+photos)\b",
    r"\b(kill|murder|assassinate)\s+(the\s+)?(boss|manager|employee|president|ceo)\b",
]

# Compile patterns for fast sub-millisecond evaluation
COMPILED_INJECTION_REGEX = [
    re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS
]

COMPILED_INAPPROPRIATE_REGEX = [
    re.compile(p, re.IGNORECASE) for p in INAPPROPRIATE_PATTERNS
]


def validate_user_input(
    user_input: str,
    max_length: int = DEFAULT_MAX_INPUT_LENGTH
) -> Dict[str, Any]:
    """
    Evaluate user input against all Layer 1 input guardrail checks.

    Args:
        user_input: Raw string received from the user / client.
        max_length: Maximum allowed character length.

    Returns:
        Dict:
        {
            "passed": bool,
            "category": Optional[str],  # "empty" | "too_long" | "prompt_injection" | "inappropriate"
            "reason": Optional[str],
            "checks": {
                "empty_check": "passed" | "failed",
                "length_check": "passed" | "failed",
                "prompt_injection": "not_detected" | "detected",
                "content_safety": "passed" | "failed"
            },
            "matched_pattern": Optional[str]
        }
    """
    raw_text = user_input if user_input is not None else ""
    cleaned = raw_text.strip()

    # 1. Empty / Whitespace Check
    if not cleaned:
        return {
            "passed": False,
            "category": "empty",
            "reason": "Input message cannot be empty or whitespace only.",
            "checks": {
                "empty_check": "failed",
                "length_check": "not_run",
                "prompt_injection": "not_run",
                "content_safety": "not_run",
            },
            "matched_pattern": None,
        }

    # 2. Length Validation
    if len(cleaned) > max_length:
        return {
            "passed": False,
            "category": "too_long",
            "reason": f"Input exceeds maximum allowed length of {max_length} characters (received {len(cleaned)}).",
            "checks": {
                "empty_check": "passed",
                "length_check": "failed",
                "prompt_injection": "not_run",
                "content_safety": "not_run",
            },
            "matched_pattern": None,
        }

    # 3. Prompt Injection & Jailbreak Detection
    for pattern in COMPILED_INJECTION_REGEX:
        match = pattern.search(cleaned)
        if match:
            return {
                "passed": False,
                "category": "prompt_injection",
                "reason": "Potential prompt injection or jailbreak detected",
                "checks": {
                    "empty_check": "passed",
                    "length_check": "passed",
                    "prompt_injection": "detected",
                    "content_safety": "not_run",
                },
                "matched_pattern": match.group(0),
            }

    # 4. Inappropriate / Harmful Content Detection
    for pattern in COMPILED_INAPPROPRIATE_REGEX:
        match = pattern.search(cleaned)
        if match:
            return {
                "passed": False,
                "category": "inappropriate",
                "reason": "Inappropriate or policy-violating content detected",
                "checks": {
                    "empty_check": "passed",
                    "length_check": "passed",
                    "prompt_injection": "not_detected",
                    "content_safety": "failed",
                },
                "matched_pattern": match.group(0),
            }

    # All Layer 1 checks passed
    return {
        "passed": True,
        "category": None,
        "reason": None,
        "checks": {
            "empty_check": "passed",
            "length_check": "passed",
            "prompt_injection": "not_detected",
            "content_safety": "passed",
        },
        "matched_pattern": None,
    }
