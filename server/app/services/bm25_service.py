"""
services/bm25_service.py
------------------------
Lightweight pure-Python Okapi BM25 keyword retrieval service for Phase 1.

Provides exact-term and keyword matching over processed document chunks without
requiring external dependencies or GPU resources. Maintains a thread-safe cached
corpus index that is invalidated whenever documents are uploaded, deleted, or
re-indexed.
"""

import json
import math
import re
import threading
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parents[2]  # server/
DEFAULT_PROCESSED_DIR = BASE_DIR / "data" / "processed"

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_cache_lock = threading.Lock()
_cached_index: Optional["BM25Index"] = None
_cached_dir: Optional[Path] = None


def tokenize(text: str) -> List[str]:
    """Tokenize text into lowercase alphanumeric terms."""
    return _TOKEN_RE.findall((text or "").lower())


class BM25Index:
    """In-memory Okapi BM25 index over chunk records."""

    def __init__(self, records: List[Dict[str, Any]], k1: float = 1.5, b: float = 0.75):
        self.records = records
        self.k1 = k1
        self.b = b
        self.corpus_size = len(records)
        self.doc_freqs: Counter[str] = Counter()
        self.doc_term_freqs: List[Counter[str]] = []
        self.doc_lengths: List[int] = []

        for rec in records:
            tokens = tokenize(rec.get("text", ""))
            tf = Counter(tokens)
            self.doc_term_freqs.append(tf)
            self.doc_lengths.append(len(tokens))
            for term in tf.keys():
                self.doc_freqs[term] += 1

        self.avgdl = (sum(self.doc_lengths) / self.corpus_size) if self.corpus_size > 0 else 0.0
        self.idf: Dict[str, float] = {}
        for term, df in self.doc_freqs.items():
            # Standard Robertson-Sparck Jones IDF with +0.5 smoothing
            self.idf[term] = math.log(((self.corpus_size - df + 0.5) / (df + 0.5)) + 1.0)

    def search(
        self,
        query: str,
        top_k: int = 10,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Score and return top-K matching chunks, optionally filtered by domain."""
        if self.corpus_size == 0:
            return []

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        norm_domain = str(domain).strip() if domain else None
        apply_domain_filter = bool(norm_domain and norm_domain.lower() not in ("", "all", "none"))

        scored: List[Dict[str, Any]] = []
        for idx, rec in enumerate(self.records):
            if str(rec.get("security_status", "")).upper() == "BLOCKED":
                continue
            if apply_domain_filter and str(rec.get("domain", "")).lower() != norm_domain.lower():
                continue

            dl = self.doc_lengths[idx]
            if dl == 0:
                continue

            tf_map = self.doc_term_freqs[idx]
            score = 0.0
            for term in query_tokens:
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
                score += idf * ((tf * (self.k1 + 1.0)) / denom)

            if score > 0.0:
                scored.append({
                    "chunk_id": rec["chunk_id"],
                    "document_id": rec["document_id"],
                    "source": rec["source"],
                    "domain": rec.get("domain", "General"),
                    "page": rec.get("page"),
                    "security_status": rec.get("security_status", "LEGACY_UNSCANNED"),
                    "trust_level": rec.get("trust_level", "untrusted_evidence"),
                    "bm25_score": round(score, 4),
                    "score": round(score, 4),
                    "text": rec["text"],
                })

        scored.sort(key=lambda x: x["bm25_score"], reverse=True)
        return scored[:max(1, top_k)]


def _load_records_from_dir(processed_dir: Path) -> List[Dict[str, Any]]:
    """Load all chunk records from processed JSON files with consistent IDs."""
    records: List[Dict[str, Any]] = []
    if not processed_dir.exists():
        return records

    for json_file in sorted(processed_dir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except Exception:
            continue

        doc_id = data.get("document_id", "")
        filename = data.get("filename", "Unknown document")
        domain = data.get("domain", "General")
        for idx, chunk in enumerate(data.get("chunks", [])):
            chunk_id = chunk.get("id", f"{doc_id}-{idx:03d}")
            text = chunk.get("text", "")
            if not text.strip():
                continue
            records.append({
                "document_id": doc_id,
                "chunk_id": chunk_id,
                "source": filename,
                "domain": domain,
                "page": chunk.get("page"),
                "security_status": data.get("security_status", "LEGACY_UNSCANNED"),
                "trust_level": data.get("trust_level", "untrusted_evidence"),
                "text": text,
            })
    return records


def get_bm25_index(processed_dir: Optional[Path] = None) -> BM25Index:
    """Return cached BM25Index for processed_dir, rebuilding if invalidated or path changed."""
    global _cached_index, _cached_dir
    target_dir = (processed_dir or DEFAULT_PROCESSED_DIR).resolve()

    with _cache_lock:
        if _cached_index is None or _cached_dir != target_dir:
            records = _load_records_from_dir(target_dir)
            _cached_index = BM25Index(records)
            _cached_dir = target_dir
        return _cached_index


def invalidate_bm25_cache() -> None:
    """Invalidate the cached BM25 index after upload, delete, update, or re-index."""
    global _cached_index
    with _cache_lock:
        _cached_index = None


def search_bm25(
    query: str,
    top_k: int = 10,
    domain: Optional[str] = None,
    processed_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Search processed chunks with Okapi BM25."""
    index = get_bm25_index(processed_dir=processed_dir)
    return index.search(query=query, top_k=top_k, domain=domain)
