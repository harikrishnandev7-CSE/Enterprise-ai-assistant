"""
services/citation_verifier.py
-----------------------------
Phase 2 Source Citation Verification Service.

Validates that every returned citation:
1. Exists in the exact retrieved_chunks supplied to the LLM (by chunk_id & document_id).
2. Preserves accurate source filename and page number (never fabricated).
3. Has minimal topical relevance to the generated answer (when answer is non-empty).
"""

import re
from typing import Any, Dict, List

_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "have", "has", "not", "can", "per"}


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall((text or "").lower()) if w not in _STOPWORDS}


def verify_citations(
    citations: List[Dict[str, Any]],
    retrieved_chunks: List[Dict[str, Any]],
    answer: str = "",
) -> Dict[str, Any]:
    """
    Validate citations against the exact retrieved context chunks.
    """
    if not citations:
        return {
            "valid": False,
            "verified_citations": [],
            "invalid_citations": [],
            "reasons": ["No citations provided for a grounded response."],
        }

    if not retrieved_chunks:
        return {
            "valid": False,
            "verified_citations": [],
            "invalid_citations": list(citations),
            "reasons": ["Citations cannot be verified because retrieved context is empty."],
        }

    # Index retrieved chunks by chunk_id
    chunk_lookup: Dict[str, Dict[str, Any]] = {}
    for ch in retrieved_chunks:
        cid = str(ch.get("chunk_id", "")).strip()
        if cid:
            chunk_lookup[cid] = ch

    answer_tokens = _tokens(answer)
    verified: List[Dict[str, Any]] = []
    unused: List[Dict[str, Any]] = []
    invalid: List[Dict[str, Any]] = []
    reasons: List[str] = []

    for cit in citations:
        cid = str(cit.get("chunk_id", "")).strip()
        if not cid or cid not in chunk_lookup:
            invalid.append(cit)
            reasons.append(f"Fabricated or unretrieved chunk_id '{cid}'.")
            continue

        matched = chunk_lookup[cid]

        # Validate document_id if supplied on citation
        cit_doc_id = cit.get("document_id")
        ret_doc_id = matched.get("document_id")
        if cit_doc_id and ret_doc_id and str(cit_doc_id) != str(ret_doc_id):
            invalid.append(cit)
            reasons.append(f"document_id mismatch for chunk '{cid}'.")
            continue

        # Validate source filename
        cit_src = cit.get("source")
        ret_src = matched.get("source")
        if cit_src and ret_src and str(cit_src) != str(ret_src):
            invalid.append(cit)
            reasons.append(f"Source filename mismatch for chunk '{cid}'.")
            continue

        # Validate page number if supplied (must match retrieved chunk's page)
        cit_page = cit.get("page")
        ret_page = matched.get("page")
        if cit_page is not None and cit_page != ret_page:
            invalid.append(cit)
            reasons.append(f"Page number mismatch for chunk '{cid}' (cited={cit_page}, actual={ret_page}).")
            continue

        # Topical relevance check when answer text is provided
        if answer_tokens:
            chunk_tokens = _tokens(matched.get("text", ""))
            if chunk_tokens and not (answer_tokens & chunk_tokens):
                unused.append(cit)
                reasons.append(f"Citation '{cid}' has no topical overlap with the generated answer.")
                continue

        verified.append(cit)

    return {
        "valid": len(invalid) == 0 and len(verified) > 0,
        "verified_citations": verified,
        "unused_citations": unused,
        "invalid_citations": invalid,
        "reasons": reasons,
    }
