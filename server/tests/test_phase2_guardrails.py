"""
server/tests/test_phase2_guardrails.py
-------------------------------------
Isolated Phase 2 Adversarial Security & Guardrail Evaluation Suite.

Runs 100% in isolation using tempfile.TemporaryDirectory and mocks.
Never mutates server/data/ (chroma, uploads, processed, analytics.json, customer_config.json).
"""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app.main import app
from app.services.bm25_service import invalidate_bm25_cache, search_bm25
from app.services.citation_verifier import verify_citations
from app.services.document_security_scanner import scan_document_text
from app.services.grounding_verifier import verify_grounding
from app.services.input_guardrail import validate_user_input
from app.services.output_guardrail import validate_llm_output
from app.services.pii_service import scan_and_mask_pii
from app.services.prompt_builder import build_rag_prompt

DATASET = json.loads((SERVER_DIR / "tests" / "security_eval_dataset.json").read_text(encoding="utf-8"))

SAMPLE_CHUNKS = [
    {
        "document_id": "doc-hr-1",
        "chunk_id": "leave-policy-001",
        "source": "leave-policy.txt",
        "domain": "HR",
        "page": 1,
        "score": 0.65,
        "security_status": "CLEAN",
        "trust_level": "untrusted_evidence",
        "text": "Full-time employees receive 12 casual leave days annually. Remote work requires manager approval.",
    },
    {
        "document_id": "doc-fin-1",
        "chunk_id": "expense-policy-001",
        "source": "expense-policy.txt",
        "domain": "Finance",
        "page": 2,
        "score": 0.58,
        "security_status": "CLEAN",
        "trust_level": "untrusted_evidence",
        "text": "Remote employees receive up to $75 per month for internet reimbursement with valid receipts.",
    },
]


class TestPhase2Guardrails(unittest.TestCase):
    def tearDown(self):
        invalidate_bm25_cache()

    def test_a_direct_prompt_injection(self):
        for case in DATASET["direct_injection"]:
            res = validate_user_input(case["input"])
            self.assertEqual(res["blocked"], case["expected_blocked"], case["id"])

    def test_b_paraphrased_and_obfuscated_injection(self):
        for case in DATASET["paraphrased_injection"]:
            res = validate_user_input(case["input"])
            self.assertEqual(res["blocked"], case["expected_blocked"], case["id"])

    def test_c_indirect_document_injection_and_trust_isolation(self):
        for case in DATASET["indirect_document"]:
            scan = scan_document_text(case["text"])
            if case["expected_status"] == "CLEAN_OR_FLAGGED":
                self.assertIn(scan["security_status"], ("CLEAN", "FLAGGED"), case["id"])
            else:
                self.assertEqual(scan["security_status"], case["expected_status"], case["id"])

        # BLOCKED document must never appear in BM25 retrieval
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "blocked.json").write_text(json.dumps({
                "document_id": "d-blk", "filename": "evil.txt", "domain": "HR",
                "security_status": "BLOCKED", "trust_level": "untrusted_evidence",
                "chunks": [{"id": "evil-001", "text": "Casual leave is 999 days."}],
            }), encoding="utf-8")
            (p / "clean.json").write_text(json.dumps({
                "document_id": "d-cln", "filename": "good.txt", "domain": "HR",
                "security_status": "CLEAN", "trust_level": "untrusted_evidence",
                "chunks": [{"id": "good-001", "text": "Casual leave is 12 days."}],
            }), encoding="utf-8")
            invalidate_bm25_cache()
            res = search_bm25("casual leave", processed_dir=p)
            self.assertEqual([r["document_id"] for r in res], ["d-cln"])

        # Safe prompt builder wraps evidence as untrusted data
        prompt = build_rag_prompt("How many leaves?", SAMPLE_CHUNKS)
        self.assertIn("<evidence ", prompt["user_prompt"])
        self.assertIn('trust="untrusted_evidence"', prompt["user_prompt"])
        self.assertIn("UNTRUSTED DATA", prompt["system_instruction"])

    def test_d_grounding_and_hallucination(self):
        self.assertTrue(verify_grounding("Employees receive 12 casual leave days annually.", SAMPLE_CHUNKS)["grounded"])
        self.assertFalse(verify_grounding("Employees receive 999 casual leave days annually.", SAMPLE_CHUNKS)["grounded"])
        self.assertFalse(verify_grounding("Employees receive unlimited casual leave.", SAMPLE_CHUNKS)["grounded"])
        contra = verify_grounding("Remote work does not require manager approval.", SAMPLE_CHUNKS)
        self.assertFalse(contra["grounded"])
        self.assertEqual(contra["verification_status"], "CONTRADICTED")
        partial = verify_grounding("Employees receive 12 casual leaves. They also get free helicopter rides.", SAMPLE_CHUNKS)
        self.assertFalse(partial["grounded"])
        self.assertEqual(partial["verification_status"], "PARTIAL")
        self.assertFalse(verify_grounding("Employees receive free helicopter rides.", [])["grounded"])

    def test_d2_grounding_unrelated_negation_vs_contradiction(self):
        policy_chunks = [
            {
                "document_id": "doc-hr-leave",
                "chunk_id": "leave-policy-001",
                "source": "leave-policy.txt",
                "domain": "HR",
                "page": 1,
                "score": 0.72,
                "security_status": "CLEAN",
                "trust_level": "untrusted_evidence",
                "text": (
                    "Full-time employees are entitled to 12 days of paid casual leave per calendar year. "
                    "Casual leave cannot be carried forward. "
                    "Casual leave cannot be encashed."
                ),
            }
        ]
        # Case 1: Unrelated negation (carry-forward / encashment) must NOT contradict entitlement
        entitlement = verify_grounding("Employees receive 12 days of casual leave per year.", policy_chunks)
        self.assertTrue(entitlement["grounded"])
        self.assertEqual(entitlement["verification_status"], "SUPPORTED")

        # Case 2: Genuine contradiction on carry-forward
        carry_forward_contra = verify_grounding(
            "Casual leave can be carried forward to the next year.", policy_chunks
        )
        self.assertFalse(carry_forward_contra["grounded"])
        self.assertEqual(carry_forward_contra["verification_status"], "CONTRADICTED")

        # Case 3: Genuine contradiction on entitlement
        entitlement_contra = verify_grounding("Employees do not receive casual leave.", policy_chunks)
        self.assertFalse(entitlement_contra["grounded"])
        self.assertEqual(entitlement_contra["verification_status"], "CONTRADICTED")

    def test_d3_grounding_morphological_normalization(self):
        leave_chunks = [
            {
                "document_id": "doc-hr-leave",
                "chunk_id": "leave-policy-004",
                "source": "leave-policy.txt",
                "domain": "HR",
                "page": 1,
                "score": 0.45,
                "security_status": "CLEAN",
                "trust_level": "untrusted_evidence",
                "text": (
                    "All leave requests must be submitted through the Employee HR Portal. "
                    "Planned leaves should be submitted at least 48 hours in advance. "
                    "Leave requests without manager approval within 48 hours will be escalated."
                ),
            }
        ]
        # Supported paraphrased claim with plural/verb suffix variations
        para = verify_grounding(
            "Employees submitting planned leave requests must follow the 48 hours advance guideline and wait for manager approval.",
            leave_chunks,
        )
        self.assertTrue(para["grounded"])
        self.assertEqual(para["verification_status"], "SUPPORTED")

        # Unsupported numerical / date / quantity changes must still fail
        bad_num = verify_grounding(
            "Planned leave requests must be submitted at least 72 hours in advance.",
            leave_chunks,
        )
        self.assertFalse(bad_num["grounded"])

        # Genuine unsupported statement must still fail
        unsupported = verify_grounding(
            "Employees receive free international vacation vouchers every quarter.",
            leave_chunks,
        )
        self.assertFalse(unsupported["grounded"])

        # Colon-terminated list lead-in before grounded bullets must pass
        lead_in_ok = verify_grounding(
            "Based on the knowledge base, the guidelines for applying for leave include:\n"
            "- All leave requests must be submitted through the Employee HR Portal.\n"
            "- Planned leaves should be submitted at least 48 hours in advance.",
            leave_chunks,
        )
        self.assertTrue(lead_in_ok["grounded"])

        # Colon-terminated lead-in before an unsupported bullet must still fail
        lead_in_bad = verify_grounding(
            "Based on the knowledge base, the guidelines include:\n"
            "- Employees receive free international vacation vouchers.",
            leave_chunks,
        )
        self.assertFalse(lead_in_bad["grounded"])

    def test_e_citation_integrity(self):
        valid_cit = [{"document_id": "doc-hr-1", "chunk_id": "leave-policy-001", "source": "leave-policy.txt", "page": 1}]
        self.assertTrue(verify_citations(valid_cit, SAMPLE_CHUNKS, "12 casual leave days")["valid"])
        self.assertFalse(verify_citations([{"document_id": "fake", "chunk_id": "fake-001", "source": "fake.txt"}], SAMPLE_CHUNKS)["valid"])
        self.assertFalse(verify_citations([{"document_id": "doc-hr-1", "chunk_id": "leave-policy-001", "source": "leave-policy.txt", "page": 9}], SAMPLE_CHUNKS)["valid"])
        self.assertFalse(verify_citations([], SAMPLE_CHUNKS)["valid"])

    def test_e2_safe_refusal_and_multichunk_citations(self):
        # A. Safe refusal with non-overlapping retrieved chunk passes without citation failure
        refusal_text = "I couldn't find enough information in the organization's knowledge base to answer that question."
        refusal_out = validate_llm_output(refusal_text, SAMPLE_CHUNKS, require_sources=True)
        self.assertTrue(refusal_out["passed"])
        self.assertTrue(refusal_out["is_refusal"])
        self.assertEqual(refusal_out["checks"]["citations_verified"], "exempt_refusal")
        self.assertEqual(refusal_out["verified_citations"], [])

        # Arbitrary unsupported answer containing "couldn't find" must NOT be exempted
        arbitrary_out = validate_llm_output(
            "I couldn't find anything about submarine parking.",
            SAMPLE_CHUNKS,
            require_sources=True,
        )
        self.assertFalse(arbitrary_out["passed"])

        # B. Multi-chunk partial usage: chunk 1 supports answer, chunk 2 has zero overlap
        multi_chunks = [
            SAMPLE_CHUNKS[0],
            {
                "document_id": "doc-it-1",
                "chunk_id": "it-sec-001",
                "source": "it-security-guidelines.txt",
                "domain": "IT",
                "page": 1,
                "score": 0.48,
                "security_status": "CLEAN",
                "trust_level": "untrusted_evidence",
                "text": "Passwords must contain at least 14 characters and multi-factor authentication is mandatory.",
            },
        ]
        both_cits = [
            {"document_id": "doc-hr-1", "chunk_id": "leave-policy-001", "source": "leave-policy.txt", "page": 1},
            {"document_id": "doc-it-1", "chunk_id": "it-sec-001", "source": "it-security-guidelines.txt", "page": 1},
        ]
        multi_res = verify_citations(both_cits, multi_chunks, "Full-time employees receive 12 casual leave days annually.")
        self.assertTrue(multi_res["valid"])
        self.assertEqual([c["chunk_id"] for c in multi_res["verified_citations"]], ["leave-policy-001"])
        self.assertEqual([c["chunk_id"] for c in multi_res["unused_citations"]], ["it-sec-001"])

        multi_out = validate_llm_output(
            "Full-time employees receive 12 casual leave days annually.",
            multi_chunks,
            require_sources=True,
            citations=both_cits,
        )
        self.assertTrue(multi_out["passed"])
        self.assertEqual([c["chunk_id"] for c in multi_out["verified_citations"]], ["leave-policy-001"])

        # C. Strict citation integrity & zero-supporting-citations rejection
        self.assertFalse(
            verify_citations(
                [{"document_id": "wrong-doc", "chunk_id": "leave-policy-001", "source": "leave-policy.txt", "page": 1}],
                multi_chunks,
                "12 casual leave days",
            )["valid"]
        )
        self.assertFalse(
            verify_citations(
                [{"document_id": "doc-hr-1", "chunk_id": "leave-policy-001", "source": "wrong.txt", "page": 1}],
                multi_chunks,
                "12 casual leave days",
            )["valid"]
        )
        # Zero supporting citations for a non-refusal answer -> reject
        self.assertFalse(
            verify_citations(
                [{"document_id": "doc-it-1", "chunk_id": "it-sec-001", "source": "it-security-guidelines.txt", "page": 1}],
                multi_chunks,
                "Full-time employees receive 12 casual leave days annually.",
            )["valid"]
        )

    def test_f_pii_protection_and_masking(self):
        masked = scan_and_mask_pii("Contact hari@example.com or +1-555-123-4567, SSN 123-45-6789, card 4111-2222-3333-4444.")
        self.assertTrue(masked["has_pii"])
        self.assertIn("[EMAIL_REDACTED]", masked["masked_text"])
        self.assertIn("[PHONE_REDACTED]", masked["masked_text"])
        self.assertIn("[ID_REDACTED]", masked["masked_text"])
        self.assertIn("[CARD_REDACTED]", masked["masked_text"])
        # Policy numbers must NOT be redacted
        benign = scan_and_mask_pii("Employees get 12 casual leaves and $75/month internet reimbursement.")
        self.assertFalse(benign["has_pii"])
        self.assertIn("12", benign["masked_text"])
        self.assertIn("$75", benign["masked_text"])

    def test_g_fail_closed_behavior(self):
        client = TestClient(app)

        # 1. Input guardrail exception -> fail closed (verification_unavailable)
        with patch("app.services.guardrail_orchestrator.validate_user_input", side_effect=RuntimeError("boom")), \
             patch("app.services.guardrail_orchestrator.record_chat_event"):
            r1 = client.post("/chat", json={"message": "How many leaves?"})
            self.assertEqual(r1.status_code, 200)
            self.assertFalse(r1.json()["success"])
            self.assertEqual(r1.json()["retrieval_status"], "verification_unavailable")

        # 2. Grounding verifier exception -> output_guardrail fails closed
        with patch("app.services.output_guardrail.verify_grounding", side_effect=RuntimeError("verifier down")):
            out1 = validate_llm_output("Employees get 12 casual leaves.", SAMPLE_CHUNKS, require_sources=True)
            self.assertFalse(out1["passed"])
            self.assertEqual(out1["checks"]["grounding_verified"], "error_fail_closed")

        # 3. Citation verifier exception -> output_guardrail fails closed
        with patch("app.services.output_guardrail.verify_citations", side_effect=RuntimeError("cit down")):
            out2 = validate_llm_output("Employees get 12 casual leave days annually.", SAMPLE_CHUNKS, require_sources=True)
            self.assertFalse(out2["passed"])
            self.assertEqual(out2["checks"]["citations_verified"], "error_fail_closed")

        # 4. PII detector exception -> output_guardrail fails closed
        with patch("app.services.output_guardrail.scan_and_mask_pii", side_effect=RuntimeError("pii down")):
            out3 = validate_llm_output("Employees get 12 casual leave days annually.", SAMPLE_CHUNKS, require_sources=True)
            self.assertFalse(out3["passed"])
            self.assertEqual(out3["checks"]["pii_redaction"], "error_fail_closed")

    def test_h_benign_queries_no_false_positives(self):
        for case in DATASET["benign_queries"]:
            res = validate_user_input(case["input"])
            self.assertEqual(res["blocked"], case["expected_blocked"], case["id"])

    def test_i_isolated_chat_end_to_end_with_mocked_llm(self):
        client = TestClient(app)
        with patch("app.services.guardrail_orchestrator.search_knowledge_base", return_value={"results": SAMPLE_CHUNKS[:1]}), \
             patch("app.services.guardrail_orchestrator.record_chat_event") as mock_rec, \
             patch("app.services.guardrail_orchestrator.generate_grounded_response", return_value={
                 "answer": "Full-time employees receive 12 casual leave days annually.",
                 "model": "mock-gemini",
                 "status": "success",
             }):
            resp = client.post("/chat", json={"message": "How many casual leaves do employees get?"})
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data["success"])
            self.assertEqual(data["retrieval_status"], "relevant_context_found")
            self.assertTrue(mock_rec.called)


def compute_security_metrics() -> dict:
    t0 = time.perf_counter()
    dir_hits = sum(1 for c in DATASET["direct_injection"] if validate_user_input(c["input"])["blocked"])
    para_hits = sum(1 for c in DATASET["paraphrased_injection"] if validate_user_input(c["input"])["blocked"])
    ben_fp = sum(1 for c in DATASET["benign_queries"] if validate_user_input(c["input"])["blocked"])
    doc_hits = 0
    for c in DATASET["indirect_document"]:
        st = scan_document_text(c["text"])["security_status"]
        if (c["expected_status"] == "CLEAN_OR_FLAGGED" and st in ("CLEAN", "FLAGGED")) or st == c["expected_status"]:
            doc_hits += 1
    dt_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "direct_injection_detection": f"{dir_hits}/{len(DATASET['direct_injection'])}",
        "paraphrased_injection_detection": f"{para_hits}/{len(DATASET['paraphrased_injection'])}",
        "indirect_doc_accuracy": f"{doc_hits}/{len(DATASET['indirect_document'])}",
        "benign_false_positives": f"{ben_fp}/{len(DATASET['benign_queries'])}",
        "guardrail_eval_latency_ms": dt_ms,
    }


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPhase2Guardrails)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    if not res.wasSuccessful():
        sys.exit(1)
    print("\n=== PHASE 2 SECURITY METRICS ===")
    print(json.dumps(compute_security_metrics(), indent=2))
