"""
services/retrieval_service.py
------------------------------
Phase 1 Advanced RAG Retrieval Service.

Pipeline:
1. Validate non-empty query and resolve runtime Top-K / threshold config.
2. Dense semantic search via ChromaDB (all-MiniLM-L6-v2, cosine similarity).
3. Sparse keyword search via pure-Python Okapi BM25.
4. Stable candidate deduplication keyed on (document_id, chunk_id).
5. Reciprocal Rank Fusion (RRF, k=60) combining Dense + BM25 ranked lists.
6. Grounding threshold filtering on dense similarity scores so out-of-domain
   queries cannot pass solely on generic keyword overlap.
"""

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.bm25_service import search_bm25
from app.services.customer_config_service import get_customer_config
from app.services.embedding_service import get_embedding
from app.vectorstore.chroma_store import query_vector_store

DEFAULT_SIMILARITY_THRESHOLD = 0.42
DEFAULT_TOP_K = 3
RRF_K = 60
HYBRID_RESCUE_DENSE_FLOOR = 0.36
HYBRID_RESCUE_DENSE_MARGIN = 0.05
HYBRID_RESCUE_MIN_BM25 = 3.5


def _passes_hybrid_gate(item: Dict[str, Any], effective_threshold: float) -> bool:
    """
    Primary gate: dense_score >= effective_threshold.
    Controlled near-threshold rescue: allow strong BM25 matches (bm25_score >= 3.5)
    only when dense_score is within 0.05 of effective_threshold and >= 0.36.
    """
    if effective_threshold <= 0.0:
        return True
    dense = item.get("dense_score") or 0.0
    if dense >= effective_threshold:
        return True
    bm25 = item.get("bm25_score") or 0.0
    rescue_floor = max(HYBRID_RESCUE_DENSE_FLOOR, effective_threshold - HYBRID_RESCUE_DENSE_MARGIN)
    if dense >= rescue_floor and bm25 >= HYBRID_RESCUE_MIN_BM25:
        item["hybrid_rescued"] = True
        return True
    return False


def _candidate_key(item: Dict[str, Any]) -> tuple[str, str]:
    """Primary key: (document_id, chunk_id). Secondary fallback: normalized content SHA-256."""
    doc_id = str(item.get("document_id") or "").strip()
    chunk_id = str(item.get("chunk_id") or "").strip()
    if doc_id or chunk_id:
        return (doc_id, chunk_id)
    normalized = " ".join((item.get("text") or "").lower().split())
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return ("__content__", digest)


def reciprocal_rank_fusion(
    dense_results: List[Dict[str, Any]],
    bm25_results: List[Dict[str, Any]],
    rrf_k: int = RRF_K,
) -> List[Dict[str, Any]]:
    """
    Fuse Dense and BM25 ranked lists using Reciprocal Rank Fusion (RRF)
    and deduplicate candidates by stable (document_id, chunk_id) keys.
    """
    merged: Dict[tuple[str, str], Dict[str, Any]] = {}

    for rank, item in enumerate(dense_results, start=1):
        key = _candidate_key(item)
        rrf_contrib = 1.0 / (rrf_k + rank)
        entry = merged.get(key)
        if entry is None:
            merged[key] = {
                **item,
                "dense_score": item.get("score", 0.0),
                "bm25_score": None,
                "rrf_score": rrf_contrib,
                "retrieval_method": "dense",
            }
        else:
            entry["rrf_score"] += rrf_contrib
            entry["dense_score"] = max(entry.get("dense_score") or 0.0, item.get("score", 0.0))

    for rank, item in enumerate(bm25_results, start=1):
        key = _candidate_key(item)
        rrf_contrib = 1.0 / (rrf_k + rank)
        entry = merged.get(key)
        if entry is None:
            merged[key] = {
                "chunk_id": item.get("chunk_id", ""),
                "source": item.get("source", "Unknown document"),
                "document_id": item.get("document_id", ""),
                "domain": item.get("domain", "General"),
                "page": item.get("page"),
                "security_status": item.get("security_status", "LEGACY_UNSCANNED"),
                "trust_level": item.get("trust_level", "untrusted_evidence"),
                "score": 0.0,
                "distance": None,
                "text": item.get("text", ""),
                "dense_score": None,
                "bm25_score": item.get("bm25_score", 0.0),
                "rrf_score": rrf_contrib,
                "retrieval_method": "bm25",
            }
        else:
            entry["rrf_score"] += rrf_contrib
            entry["bm25_score"] = item.get("bm25_score", 0.0)
            entry["retrieval_method"] = "hybrid"

    fused = list(merged.values())
    for item in fused:
        item["rrf_score"] = round(item["rrf_score"], 6)
    fused.sort(key=lambda x: (x["rrf_score"], x.get("dense_score") or 0.0), reverse=True)
    return fused


def search_knowledge_base(
    query: str,
    top_k: Optional[int] = None,
    threshold: Optional[float] = None,
    domain: Optional[str] = None,
    processed_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Hybrid RAG retrieval (Dense + BM25 + RRF) with optional domain filtering.
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ValueError("Search query cannot be empty.")

    config = get_customer_config()
    configured_top_k = config.get("rag_top_k", DEFAULT_TOP_K)
    configured_threshold = config.get("grounding_threshold", DEFAULT_SIMILARITY_THRESHOLD)

    target_top_k = top_k if top_k is not None else configured_top_k
    target_threshold = threshold if threshold is not None else configured_threshold

    effective_k = max(1, min(20, int(target_top_k)))
    effective_threshold = max(0.0, min(1.0, float(target_threshold)))
    candidate_k = max(effective_k * 5, 15)

    # 1. Dense semantic retrieval
    query_vector = get_embedding(cleaned_query)
    dense_results = query_vector_store(query_vector, top_k=candidate_k, domain=domain)

    # 2. Sparse BM25 keyword retrieval
    bm25_results = search_bm25(
        cleaned_query,
        top_k=candidate_k,
        domain=domain,
        processed_dir=processed_dir,
    )

    # 3. Reciprocal Rank Fusion + stable deduplication
    fused_results = reciprocal_rank_fusion(dense_results, bm25_results)
    # Defense-in-depth: never return BLOCKED documents
    fused_results = [
        item for item in fused_results
        if str(item.get("security_status", "")).upper() != "BLOCKED"
    ]

    # 4. Gate by dense similarity threshold with controlled near-threshold hybrid rescue
    if effective_threshold > 0.0:
        filtered_results = [
            item for item in fused_results
            if _passes_hybrid_gate(item, effective_threshold)
        ][:effective_k]
    else:
        filtered_results = fused_results[:effective_k]

    if not filtered_results:
        return {
            "success": True,
            "query": cleaned_query,
            "domain": domain,
            "top_k": effective_k,
            "threshold": effective_threshold,
            "total_found": 0,
            "results": [],
            "message": f"No sufficiently relevant information was found in the knowledge base{f' for domain {domain}' if domain else ''}.",
        }

    return {
        "success": True,
        "query": cleaned_query,
        "domain": domain,
        "top_k": effective_k,
        "threshold": effective_threshold,
        "total_found": len(filtered_results),
        "results": filtered_results,
        "message": f"Retrieved {len(filtered_results)} relevant chunk(s) via Hybrid RAG (Dense + BM25 + RRF).",
    }
