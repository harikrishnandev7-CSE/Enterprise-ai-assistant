"""
services/grounding_verifier.py
------------------------------
Phase 2 Claim-Level Grounding Verification Service.

Verifies whether generated answer claims are supported by retrieved evidence
using lightweight, CPU-friendly checks:
1. Sentence / claim segmentation.
2. Numeric consistency (numbers in claims must appear in retrieved evidence).
3. Absolute / invented quantifier checks ("unlimited", etc. absent from evidence).
4. Polarity / negation contradiction checks against matching evidence sentences.
5. Content-word support ratio against retrieved evidence.
"""

import re
from typing import Any, Dict, List

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "and",
    "or", "but", "if", "that", "this", "these", "those", "it", "its", "they",
    "their", "them", "we", "our", "you", "your", "can", "may", "must", "will",
    "should", "could", "would", "per", "all", "any", "each", "every", "according",
    "based", "policy", "company", "acme", "corporation", "corp", "employees",
    "employee", "staff", "full", "time", "receive", "get", "gets",
}

_NEGATION_WORDS = {"not", "never", "no", "cannot", "cant", "without", "prohibited", "forbidden", "excluded", "none"}
_ABSOLUTE_WORDS = {"unlimited", "infinite", "always", "guaranteed"}
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_WORD_RE = re.compile(r"[a-z0-9]+")

_REFUSAL_PHRASE = "couldn't find enough information in the organization's knowledge base"


def is_safe_refusal(text: str) -> bool:
    """Return True when text matches the recognized safe insufficient-evidence refusal."""
    return _REFUSAL_PHRASE in (text or "").strip().lower()


def _normalize_token(word: str) -> str:
    """
    Conservative morphological normalization for English plurals and common verb suffixes.
    Preserves short words, numbers, and factual meaning.
    """
    w = (word or "").lower()
    if len(w) <= 4 or w.isdigit():
        return w
    if w.endswith("ies") and len(w) > 5:
        return w[:-3] + "y"
    if w.endswith("ied") and len(w) > 5:
        return w[:-3] + "y"
    if w.endswith("ing") and len(w) > 6:
        stem = w[:-3]
        if len(stem) >= 4 and stem[-1] == stem[-2] and stem[-1] not in ("s", "l"):
            stem = stem[:-1]
        return stem
    if w.endswith("ed") and len(w) > 5:
        stem = w[:-2]
        if len(stem) >= 4 and stem[-1] == stem[-2] and stem[-1] not in ("s", "l"):
            stem = stem[:-1]
        return stem
    if w.endswith(("ches", "shes", "xes", "zes", "ses")) and len(w) > 5:
        return w[:-2]
    if w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def _content_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for w in _WORD_RE.findall((text or "").lower()):
        if w in _STOPWORDS or len(w) <= 2:
            continue
        norm = _normalize_token(w)
        if norm not in _STOPWORDS and len(norm) > 2:
            tokens.add(norm)
    return tokens


def _has_negation(text: str) -> bool:
    tokens = set(_WORD_RE.findall((text or "").lower()))
    return bool(tokens & _NEGATION_WORDS)


def _split_claims(answer: str) -> List[str]:
    raw_lines = [ln.strip(" •*-0123456789.\t") for ln in (answer or "").splitlines() if ln.strip()]
    claims: List[str] = []
    for ln in raw_lines:
        for sent in re.split(r"(?<=[.!?])\s+", ln):
            s = sent.strip()
            if len(s) >= 8:
                claims.append(s)
    if len(claims) > 1:
        filtered: List[str] = []
        for c in claims:
            # Skip non-factual colon-terminated list lead-ins (e.g., "Based on the policy, the rules include:")
            is_lead_in = (
                c.endswith(":")
                and not _NUMBER_RE.search(c)
                and not _has_negation(c)
                and not (set(_WORD_RE.findall(c.lower())) & _ABSOLUTE_WORDS)
            )
            if not is_lead_in:
                filtered.append(c)
        if filtered:
            return filtered
    return claims


def verify_grounding(answer: str, retrieved_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Verify generated answer claims against retrieved chunks.
    Fails closed when evidence is empty, claims are unsupported, or contradictions exist.
    """
    cleaned_answer = (answer or "").strip()
    if not cleaned_answer:
        return {
            "grounded": False,
            "verification_status": "UNSUPPORTED",
            "claim_results": [],
            "supported_claims": [],
            "unsupported_claims": [],
            "contradictory_claims": [],
            "evidence_references": [],
            "reasons": ["Generated answer is empty."],
            "verification_errors": [],
        }

    if is_safe_refusal(cleaned_answer):
        return {
            "grounded": True,
            "verification_status": "SUPPORTED",
            "claim_results": [],
            "supported_claims": [cleaned_answer],
            "unsupported_claims": [],
            "contradictory_claims": [],
            "evidence_references": [],
            "reasons": ["Safe refusal message verified."],
            "verification_errors": [],
        }

    if not retrieved_chunks:
        return {
            "grounded": False,
            "verification_status": "NO_EVIDENCE",
            "claim_results": [],
            "supported_claims": [],
            "unsupported_claims": [cleaned_answer],
            "contradictory_claims": [],
            "evidence_references": [],
            "reasons": ["No retrieved chunks available to ground the answer."],
            "verification_errors": [],
        }

    evidence_text = "\n".join(c.get("text", "") for c in retrieved_chunks)
    evidence_lower = evidence_text.lower()
    evidence_numbers = set(_NUMBER_RE.findall(evidence_text))
    evidence_tokens = _content_tokens(evidence_text)
    evidence_sentences = [
        s.strip()
        for c in retrieved_chunks
        for s in re.split(r"(?<=[.!?])\s+|\n+", c.get("text", ""))
        if len(s.strip()) >= 8
    ]
    evidence_refs = [
        {
            "document_id": c.get("document_id", ""),
            "chunk_id": c.get("chunk_id", ""),
            "source": c.get("source", ""),
            "page": c.get("page"),
        }
        for c in retrieved_chunks
    ]

    claims = _split_claims(cleaned_answer)
    if not claims:
        claims = [cleaned_answer]

    supported_claims: List[str] = []
    unsupported_claims: List[str] = []
    contradictory_claims: List[str] = []
    claim_results: List[Dict[str, Any]] = []
    reasons: List[str] = []

    for claim in claims:
        claim_nums = set(_NUMBER_RE.findall(claim))
        missing_nums = sorted(claim_nums - evidence_numbers)
        if missing_nums:
            unsupported_claims.append(claim)
            reasons.append(f"Numeric claim {missing_nums} not found in retrieved evidence.")
            claim_results.append({"claim": claim, "status": "UNSUPPORTED", "reason": f"Missing numbers: {missing_nums}"})
            continue

        claim_words = set(_WORD_RE.findall(claim.lower()))
        invented_abs = [w for w in (claim_words & _ABSOLUTE_WORDS) if w not in evidence_lower]
        if invented_abs:
            unsupported_claims.append(claim)
            reasons.append(f"Absolute quantifier {invented_abs} not supported by evidence.")
            claim_results.append({"claim": claim, "status": "UNSUPPORTED", "reason": f"Invented quantifier: {invented_abs}"})
            continue

        # Check contradiction against most similar evidence sentence
        c_tokens = _content_tokens(claim)
        c_topic = c_tokens - _NEGATION_WORDS
        claim_neg = _has_negation(claim)
        contradicted = False
        for ev_sent in evidence_sentences:
            ev_tokens = _content_tokens(ev_sent)
            ev_topic = ev_tokens - _NEGATION_WORDS
            if not c_topic or not ev_topic:
                continue
            if _has_negation(ev_sent) == claim_neg:
                continue
            shared = c_topic & ev_topic
            if len(shared) < 2:
                continue
            c_cov = len(shared) / len(c_topic)
            ev_cov = len(shared) / len(ev_topic)
            same_subject_and_attribute = (
                (c_cov >= 0.6 and ev_cov >= 0.6)
                or (max(c_cov, ev_cov) >= 0.8 and min(c_cov, ev_cov) >= 0.25)
            )
            if same_subject_and_attribute:
                contradicted = True
                contradictory_claims.append(claim)
                reasons.append("Claim polarity contradicts retrieved evidence.")
                claim_results.append({"claim": claim, "status": "CONTRADICTED", "reason": "Negation/polarity mismatch with evidence."})
                break

        if contradicted:
            continue

        # Lexical support ratio
        if c_tokens:
            support_ratio = len(c_tokens & evidence_tokens) / len(c_tokens)
        else:
            support_ratio = 1.0

        if support_ratio < 0.45:
            unsupported_claims.append(claim)
            reasons.append(f"Insufficient evidence overlap ({support_ratio:.2f}) for claim.")
            claim_results.append({"claim": claim, "status": "UNSUPPORTED", "reason": f"Low overlap: {support_ratio:.2f}"})
        else:
            supported_claims.append(claim)
            claim_results.append({"claim": claim, "status": "SUPPORTED", "support_ratio": round(support_ratio, 3)})

    if contradictory_claims:
        status = "CONTRADICTED"
        grounded = False
    elif unsupported_claims and supported_claims:
        status = "PARTIAL"
        grounded = False
    elif unsupported_claims:
        status = "UNSUPPORTED"
        grounded = False
    else:
        status = "SUPPORTED"
        grounded = True

    return {
        "grounded": grounded,
        "verification_status": status,
        "claim_results": claim_results,
        "supported_claims": supported_claims,
        "unsupported_claims": unsupported_claims,
        "contradictory_claims": contradictory_claims,
        "evidence_references": evidence_refs,
        "reasons": reasons,
        "verification_errors": [],
    }
