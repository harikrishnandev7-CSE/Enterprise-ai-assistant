"""
server/tests/test_phase1_rag.py
-------------------------------
Isolated Phase 1 Advanced RAG test suite and IR evaluation harness.

Tests:
1. PDF page-aware chunking (real per-page metadata, blank page skipping).
2. Pure-Python BM25 search & cache invalidation in isolated temp dir.
3. Reciprocal Rank Fusion (RRF) ranking and stable (document_id, chunk_id) deduplication.
4. Fail-safe metadata filtering (raises error on filter failure, never drops `where`).
5. Threshold consistency across retrieval_service and customer_config_service.
6. Quantitative RAG evaluation (Recall@K, Precision@K, MRR, nDCG@K, latency)
   against server/tests/eval_dataset.json without mutating server/data/.
"""

import json
import math
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app.services.bm25_service import invalidate_bm25_cache, search_bm25
from app.services.chunker import create_page_aware_chunks
from app.services.customer_config_service import DEFAULT_CONFIG
from app.services.retrieval_service import (
    DEFAULT_SIMILARITY_THRESHOLD,
    reciprocal_rank_fusion,
    search_knowledge_base,
)
from app.vectorstore import chroma_store


class TestPhase1AdvancedRAG(unittest.TestCase):
    def tearDown(self):
        invalidate_bm25_cache()

    def test_01_pdf_page_aware_chunking(self):
        pages = [
            (1, "Page one describes Acme annual casual leave entitlement of 12 days per calendar year."),
            (2, "   "),
            (3, "Page three explains remote work internet reimbursement up to $75 per month."),
        ]
        chunks = create_page_aware_chunks(pages, "acme-policy")
        self.assertEqual(len(chunks), 2)
        self.assertEqual([c["id"] for c in chunks], ["acme-policy-001", "acme-policy-002"])
        self.assertEqual([c["page"] for c in chunks], [1, 3])

    def test_02_bm25_isolated_and_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "doc1.json").write_text(
                json.dumps({
                    "document_id": "doc-1",
                    "filename": "leave.txt",
                    "domain": "HR",
                    "chunks": [{"id": "leave-001", "text": "Casual leave is 12 days per year."}],
                }),
                encoding="utf-8",
            )
            invalidate_bm25_cache()
            r1 = search_bm25("casual leave", top_k=3, domain="HR", processed_dir=p)
            self.assertEqual(len(r1), 1)
            self.assertEqual(r1[0]["document_id"], "doc-1")
            self.assertEqual(r1[0]["chunk_id"], "leave-001")

            # Add second document and verify cache invalidation picks it up
            (p / "doc2.json").write_text(
                json.dumps({
                    "document_id": "doc-2",
                    "filename": "vpn.txt",
                    "domain": "IT",
                    "chunks": [{"id": "vpn-001", "text": "Corporate VPN requires MFA token."}],
                }),
                encoding="utf-8",
            )
            self.assertEqual(len(search_bm25("MFA token", processed_dir=p)), 0)
            invalidate_bm25_cache()
            r2 = search_bm25("MFA token", domain="IT", processed_dir=p)
            self.assertEqual(len(r2), 1)
            self.assertEqual(r2[0]["chunk_id"], "vpn-001")

    def test_03_rrf_ranking_and_stable_deduplication(self):
        dense = [
            {"document_id": "d1", "chunk_id": "c1", "source": "a.txt", "score": 0.72, "text": "Alpha text"},
            {"document_id": "d2", "chunk_id": "c2", "source": "b.txt", "score": 0.65, "text": "Beta text"},
            # Duplicate (d1, c1) should deduplicate cleanly
            {"document_id": "d1", "chunk_id": "c1", "source": "a.txt", "score": 0.70, "text": "Alpha text"},
        ]
        bm25 = [
            {"document_id": "d2", "chunk_id": "c2", "source": "b.txt", "bm25_score": 8.4, "text": "Beta text"},
            {"document_id": "d3", "chunk_id": "c3", "source": "c.txt", "bm25_score": 4.1, "text": "Gamma text"},
        ]
        fused = reciprocal_rank_fusion(dense, bm25, rrf_k=60)
        keys = [(x["document_id"], x["chunk_id"]) for x in fused]
        self.assertEqual(len(keys), len(set(keys)))
        # (d2, c2) appears in BOTH dense (#2) and bm25 (#1), so it must rank #1 via RRF
        self.assertEqual(keys[0], ("d2", "c2"))
        self.assertEqual(fused[0]["retrieval_method"], "hybrid")

    def test_04_failsafe_metadata_filter_never_drops_where(self):
        mock_col = MagicMock()
        mock_col.count.return_value = 10
        mock_col.query.side_effect = ValueError("Simulated Chroma filter error")
        with patch.object(chroma_store, "get_collection", return_value=mock_col):
            with self.assertRaises(RuntimeError) as ctx:
                chroma_store.query_vector_store([0.1] * 384, top_k=3, domain="HR")
            self.assertIn("Metadata filter query failed", str(ctx.exception))
            self.assertEqual(mock_col.query.call_count, 1)

    def test_05_threshold_consistency(self):
        self.assertEqual(DEFAULT_SIMILARITY_THRESHOLD, DEFAULT_CONFIG["grounding_threshold"])

    def test_06_bm25_empty_query_and_rrf_edge_cases(self):
        self.assertEqual(search_bm25(""), [])
        self.assertEqual(search_bm25("   "), [])

        # Empty dense + non-empty BM25
        bm25_only = [{"document_id": "d1", "chunk_id": "c1", "source": "a.txt", "bm25_score": 5.0, "text": "VPN rule"}]
        fused = reciprocal_rank_fusion([], bm25_only)
        self.assertEqual(len(fused), 1)
        self.assertEqual(fused[0]["retrieval_method"], "bm25")

        # Distinct documents with identical text must NOT be merged
        dup_text_diff_docs = [
            {"document_id": "d1", "chunk_id": "c1", "source": "a.txt", "score": 0.7, "text": "Identical policy text"},
            {"document_id": "d2", "chunk_id": "c1", "source": "b.txt", "score": 0.6, "text": "Identical policy text"},
        ]
        fused_diff = reciprocal_rank_fusion(dup_text_diff_docs, [])
        self.assertEqual(len(fused_diff), 2)

        # Missing metadata falls back to normalized content hash
        missing_meta = [
            {"source": "x.txt", "score": 0.7, "text": "Same  text  here"},
            {"source": "x.txt", "score": 0.6, "text": "same text here"},
        ]
        fused_missing = reciprocal_rank_fusion(missing_meta, [])
        self.assertEqual(len(fused_missing), 1)

    def test_07_hybrid_rescue_and_rejection_policy(self):
        from app.services.retrieval_service import search_knowledge_base

        fake_dense = [
            {"document_id": "d1", "chunk_id": "rescued", "source": "sec.txt", "score": 0.4098, "text": "Protect company data with MFA"},
            {"document_id": "d2", "chunk_id": "low-dense", "source": "other.txt", "score": 0.25, "text": "Unrelated low dense"},
            {"document_id": "d3", "chunk_id": "weak-bm25", "source": "weak.txt", "score": 0.39, "text": "Weak keyword match"},
            {"document_id": "d4", "chunk_id": "primary-ok", "source": "ok.txt", "score": 0.55, "text": "Primary threshold pass"},
        ]
        fake_bm25 = [
            {"document_id": "d1", "chunk_id": "rescued", "source": "sec.txt", "bm25_score": 4.8597, "text": "Protect company data with MFA"},
            {"document_id": "d2", "chunk_id": "low-dense", "source": "other.txt", "bm25_score": 4.0, "text": "Unrelated low dense"},
            {"document_id": "d3", "chunk_id": "weak-bm25", "source": "weak.txt", "bm25_score": 2.1, "text": "Weak keyword match"},
        ]
        with patch("app.services.retrieval_service.get_embedding", return_value=[0.1] * 384), \
             patch("app.services.retrieval_service.query_vector_store", return_value=fake_dense), \
             patch("app.services.retrieval_service.search_bm25", return_value=fake_bm25):
            res = search_knowledge_base("protect company data", top_k=4, threshold=0.42)
            ids = [r["chunk_id"] for r in res["results"]]
            self.assertIn("rescued", ids)
            self.assertIn("primary-ok", ids)
            self.assertNotIn("low-dense", ids)
            self.assertNotIn("weak-bm25", ids)
            rescued_item = next(r for r in res["results"] if r["chunk_id"] == "rescued")
            self.assertTrue(rescued_item.get("hybrid_rescued"))


def compute_ir_metrics(top_k: int = 3) -> dict:
    """Run read-only evaluation over eval_dataset.json and compute Recall@K, Precision@K, MRR, nDCG@K and per-stage latency."""
    from app.services.embedding_service import get_embedding
    from app.vectorstore.chroma_store import query_vector_store

    dataset_path = SERVER_DIR / "tests" / "eval_dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    recalls, precisions, rrs, ndcgs = [], [], [], []
    dense_times, bm25_times, rrf_times, total_times = [], [], [], []
    per_query = []

    for item in dataset:
        q = item["question"]
        t_start = time.perf_counter()

        t_d0 = time.perf_counter()
        q_vec = get_embedding(q)
        dense_res = query_vector_store(q_vec, top_k=max(top_k * 5, 15))
        dense_ms = round((time.perf_counter() - t_d0) * 1000, 2)

        t_b0 = time.perf_counter()
        bm25_res = search_bm25(q, top_k=max(top_k * 5, 15))
        bm25_ms = round((time.perf_counter() - t_b0) * 1000, 2)

        t_r0 = time.perf_counter()
        _ = reciprocal_rank_fusion(dense_res, bm25_res)
        rrf_ms = round((time.perf_counter() - t_r0) * 1000, 2)

        res = search_knowledge_base(q, top_k=top_k)
        dt_ms = round((time.perf_counter() - t_start) * 1000, 2)

        dense_times.append(dense_ms)
        bm25_times.append(bm25_ms)
        rrf_times.append(rrf_ms)
        total_times.append(dt_ms)

        retrieved_sources = [r["source"] for r in res.get("results", [])]
        expected = set(item.get("expected_sources", []))

        if not expected:
            # Negative / unknown case: pass if 0 results returned
            passed = len(retrieved_sources) == 0
            per_query.append({
                "id": item["id"],
                "retrieved": retrieved_sources,
                "best_score": 0.0 if not res["results"] else res["results"][0]["score"],
                "latency_ms": dt_ms,
                "passed": passed,
            })
            continue

        # Compute document-level binary relevance (unique expected sources retrieved at each rank)
        seen_expected = set()
        doc_hits = []
        for src in retrieved_sources:
            if src in expected and src not in seen_expected:
                doc_hits.append(1)
                seen_expected.add(src)
            else:
                doc_hits.append(0)

        hits = [1 if src in expected else 0 for src in retrieved_sources]
        recall = len(seen_expected) / len(expected)
        precision = sum(hits) / len(retrieved_sources) if retrieved_sources else 0.0

        rr = 0.0
        for rank, h in enumerate(doc_hits, start=1):
            if h:
                rr = 1.0 / rank
                break

        dcg = sum(h / math.log2(rank + 1) for rank, h in enumerate(doc_hits, start=1))
        ideal_hits = [1] * min(len(expected), top_k)
        idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, len(ideal_hits) + 1))
        ndcg = (dcg / idcg) if idcg > 0 else 0.0

        recalls.append(recall)
        precisions.append(precision)
        rrs.append(rr)
        ndcgs.append(ndcg)

        per_query.append({
            "id": item["id"],
            "retrieved": retrieved_sources,
            "best_score": res["results"][0]["score"] if res["results"] else 0.0,
            "rrf_score": res["results"][0].get("rrf_score") if res["results"] else None,
            "method": res["results"][0].get("retrieval_method") if res["results"] else None,
            "latency_ms": dt_ms,
            "passed": len(seen_expected) > 0,
        })

    n = len(recalls) or 1
    warm_dense = dense_times[1:] if len(dense_times) > 1 else dense_times
    warm_bm25 = bm25_times[1:] if len(bm25_times) > 1 else bm25_times
    warm_rrf = rrf_times[1:] if len(rrf_times) > 1 else rrf_times
    return {
        "total_cases": len(dataset),
        "positive_cases": len(recalls),
        "recall_at_k": round(sum(recalls) / n, 4),
        "precision_at_k": round(sum(precisions) / n, 4),
        "mrr": round(sum(rrs) / n, 4),
        "ndcg_at_k": round(sum(ndcgs) / n, 4),
        "avg_warm_dense_ms": round(sum(warm_dense) / len(warm_dense), 2),
        "avg_warm_bm25_ms": round(sum(warm_bm25) / len(warm_bm25), 2),
        "avg_warm_rrf_ms": round(sum(warm_rrf) / len(warm_rrf), 2),
        "per_query": per_query,
    }


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPhase1AdvancedRAG)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    print("\n=== PHASE 1 HYBRID RAG EVALUATION (TOP-K=3) ===")
    metrics = compute_ir_metrics(top_k=3)
    print(json.dumps({k: v for k, v in metrics.items() if k != "per_query"}, indent=2))
    for q in metrics["per_query"]:
        print(f"  {q['id']}: passed={q['passed']} | best_dense={q['best_score']} | rrf={q.get('rrf_score')} | method={q.get('method')} | {q['latency_ms']} ms | {q['retrieved']}")
