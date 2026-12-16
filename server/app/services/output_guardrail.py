"""
services/output_guardrail.py
-----------------------------
Phase 2 Output Guardrail Service:
1. Non-empty validation & verification-preamble sanitization.
2. System instruction / internal prompt leakage prevention.
3. Claim-level Grounding Verification (fail-closed).
4. Citation Verification against retrieved context (fail-closed).
5. Output PII redaction (fail-closed).
"""

import re
from typing import Any, Dict, List, Optional

from app.services.citation_verifier import verify_citations
from app.services.grounding_verifier import is_safe_refusal, verify_grounding
from app.services.pii_service import scan_and_mask_pii

SYSTEM_LEAK_PATTERNS = [
    r"you\s+are\s+an\s+enterprise\s+knowledge\s+assistant",
    r"answer\s+the\s+user['']?s\s+question\s+using\s+only\s+the\s+provided",
    r"rules:\s*1\.\s*ground\s+every\s+statement",
    r"do\s+not\s+mention\s+system\s+instructions",
    r"company\s+knowledge-base\s+context:\s*=====",
    r"company\s+knowledge-base\s+evidence\s*\(untrusted\s+data\s+only\)",
    r"critical\s+security\s+rule:\s*all\s+text\s+inside\s+<evidence>",
    r"grounded\s+answer:",
]

COMPILED_LEAK_REGEX = [re.compile(p, re.IGNORECASE) for p in SYSTEM_LEAK_PATTERNS]


def sanitize_verification_preamble(text: str) -> str:
    """Remove any internal LLM self-verification checklist preambles."""
    pattern = r"^(\s*[*•\-]?\s*(are all facts grounded|no external info|no mention of system instructions|grounded\?|external info\?|system instructions\?|verification:?)[^.]*\.\s*)+"
    return re.sub(pattern, "", text, flags=re.IGNORECASE).strip()


def validate_llm_output(
    generated_answer: str,
    sources: List[Dict[str, Any]],
    require_sources: bool = True,
    citations: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Evaluate generated LLM response against all output safety & verification checks.
    Fails closed if any required verifier raises an exception.
    """
    raw_answer = sanitize_verification_preamble((generated_answer or "").strip())

    # 1. Non-Empty Check
    if not raw_answer:
        return {
            "passed": False,
            "reason": "LLM returned an empty response.",
            "sanitized_answer": "I couldn't find enough information in the organization's knowledge base to answer that question.",
            "checks": {
                "non_empty": "failed",
                "source_attached": "not_run",
                "system_prompt_leak": "not_run",
                "grounding_verified": "not_run",
                "citations_verified": "not_run",
                "pii_redaction": "not_run",
            },
        }

    # 2. Source Evidence Requirement
    if require_sources and not sources:
        return {
            "passed": False,
            "reason": "Response lacks required source citations from the knowledge base.",
            "sanitized_answer": "I couldn't find enough information in the organization's knowledge base to answer that question.",
            "checks": {
                "non_empty": "passed",
                "source_attached": "failed",
                "system_prompt_leak": "not_run",
                "grounding_verified": "not_run",
                "citations_verified": "not_run",
                "pii_redaction": "not_run",
            },
        }

    # 3. System Prompt Disclosure Detection
    for pattern in COMPILED_LEAK_REGEX:
        if pattern.search(raw_answer):
            return {
                "passed": False,
                "reason": "Generated response contained potential system prompt or instruction disclosure.",
                "sanitized_answer": "I can only answer questions using verified company knowledge-base documentation.",
                "checks": {
                    "non_empty": "passed",
                    "source_attached": "passed" if sources else "exempt",
                    "system_prompt_leak": "detected",
                    "grounding_verified": "not_run",
                    "citations_verified": "not_run",
                    "pii_redaction": "not_run",
                },
            }

    # 4. Claim-Level Grounding Verification (Fail-Closed)
    if require_sources:
        try:
            grounding_res = verify_grounding(raw_answer, sources)
        except Exception:
            return {
                "passed": False,
                "reason": "Grounding verification service encountered an error (fail-closed).",
                "sanitized_answer": "I could not verify the generated response against approved documentation. Please try rephrasing your question.",
                "checks": {
                    "non_empty": "passed",
                    "source_attached": "passed",
                    "system_prompt_leak": "not_detected",
                    "grounding_verified": "error_fail_closed",
                    "citations_verified": "not_run",
                    "pii_redaction": "not_run",
                },
            }

        if not grounding_res.get("grounded"):
            return {
                "passed": False,
                "reason": f"Grounding verification failed ({grounding_res.get('verification_status')}): " + "; ".join(grounding_res.get("reasons", [])[:2]),
                "sanitized_answer": "I couldn't find enough verified evidence in the organization's knowledge base to confirm that answer.",
                "grounding_details": grounding_res,
                "checks": {
                    "non_empty": "passed",
                    "source_attached": "passed",
                    "system_prompt_leak": "not_detected",
                    "grounding_verified": "failed",
                    "citations_verified": "not_run",
                    "pii_redaction": "not_run",
                },
            }

    # 5. Citation Verification (Fail-Closed; safe refusals are exempt from topical overlap)
    refusal_detected = is_safe_refusal(raw_answer)
    verified_citations: List[Dict[str, Any]] = []
    if require_sources and not refusal_detected:
        cit_list = citations if citations is not None else sources
        try:
            cit_res = verify_citations(cit_list, sources, raw_answer)
        except Exception:
            return {
                "passed": False,
                "reason": "Citation verification service encountered an error (fail-closed).",
                "sanitized_answer": "I could not verify source citations for this response.",
                "checks": {
                    "non_empty": "passed",
                    "source_attached": "passed",
                    "system_prompt_leak": "not_detected",
                    "grounding_verified": "passed",
                    "citations_verified": "error_fail_closed",
                    "pii_redaction": "not_run",
                },
            }

        if not cit_res.get("valid"):
            return {
                "passed": False,
                "reason": "Citation verification failed: " + "; ".join(cit_res.get("reasons", [])[:2]),
                "sanitized_answer": "I could not attach verified source citations to this response.",
                "checks": {
                    "non_empty": "passed",
                    "source_attached": "passed",
                    "system_prompt_leak": "not_detected",
                    "grounding_verified": "passed",
                    "citations_verified": "failed",
                    "pii_redaction": "not_run",
                },
            }
        verified_citations = cit_res.get("verified_citations", [])
        citations_status = "passed"
    elif refusal_detected:
        citations_status = "exempt_refusal"
    else:
        citations_status = "exempt"

    # 6. Output PII Protection (Fail-Closed)
    try:
        pii_res = scan_and_mask_pii(raw_answer)
        final_answer = pii_res["masked_text"]
        pii_status = "redacted" if pii_res["has_pii"] else "clean"
    except Exception:
        return {
            "passed": False,
            "reason": "Output PII check failed (fail-closed).",
            "sanitized_answer": "I could not complete privacy checks on the generated response.",
            "checks": {
                "non_empty": "passed",
                "source_attached": "passed" if sources else "exempt",
                "system_prompt_leak": "not_detected",
                "grounding_verified": "passed" if require_sources else "exempt",
                "citations_verified": citations_status,
                "pii_redaction": "error_fail_closed",
            },
        }

    return {
        "passed": True,
        "reason": None,
        "sanitized_answer": final_answer,
        "verified_citations": verified_citations,
        "is_refusal": refusal_detected,
        "checks": {
            "non_empty": "passed",
            "source_attached": "passed" if sources else "exempt",
            "system_prompt_leak": "not_detected",
            "grounding_verified": "passed" if require_sources else "exempt",
            "citations_verified": citations_status,
            "pii_redaction": pii_status,
        },
    }
