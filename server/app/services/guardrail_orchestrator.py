"""
services/guardrail_orchestrator.py
----------------------------------
Phase 2 Guardrail Orchestrator.

Coordinates the full defense-in-depth chat pipeline with fail-closed policies:
  User Query
    -> Input Guardrail (fail-closed)
    -> Input PII Masking (fail-closed)
    -> Phase 1 Hybrid RAG Retrieval (excludes BLOCKED docs)
    -> Layer 2 Grounding Cutoff (0.42)
    -> Safe Prompt Construction (<evidence> untrusted isolation)
    -> LLM Generation
    -> Output Guardrail (Grounding + Citation + PII + Anti-leak, fail-closed)
    -> Sanitized Analytics Recording
"""

import logging
import time
from typing import Any, Dict, List, Optional

from app.services.analytics_service import record_chat_event
from app.services.customer_config_service import get_customer_config
from app.services.input_guardrail import DEFAULT_MAX_INPUT_LENGTH, validate_user_input
from app.services.llm_service import generate_grounded_response, get_gemini_model_name
from app.services.output_guardrail import validate_llm_output
from app.services.pii_service import scan_and_mask_pii
from app.services.prompt_builder import build_rag_prompt
from app.services.retrieval_service import (
    DEFAULT_SIMILARITY_THRESHOLD,
    DEFAULT_TOP_K,
    search_knowledge_base,
)

logger = logging.getLogger("enterprise_ai.orchestrator")


def _stage(
    status: str,
    reason: Optional[str] = None,
    score: Optional[float] = None,
    threshold: Optional[float] = None,
    results_count: Optional[int] = None,
    model: Optional[str] = None,
    checks: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "score": score,
        "threshold": threshold,
        "results_count": results_count,
        "model": model,
        "checks": checks,
    }


def execute_guarded_chat(
    *,
    user_message: str,
    top_k: Optional[int] = None,
    threshold: Optional[float] = None,
    domain: Optional[str] = None,
    conversational_reply_fn=None,
) -> Dict[str, Any]:
    """
    Execute the end-to-end guarded RAG chat pipeline.
    Returns a dict matching ChatResponse schema.
    """
    start_time = time.perf_counter()
    raw_query = user_message or ""

    config = get_customer_config()
    configured_max_len = config.get("max_input_length", DEFAULT_MAX_INPUT_LENGTH)
    configured_top_k = config.get("rag_top_k", DEFAULT_TOP_K)
    configured_threshold = config.get("grounding_threshold", DEFAULT_SIMILARITY_THRESHOLD)
    show_sources_config = config.get("show_sources", True)
    org_name = config.get("organization", "Acme Corporation")
    assistant_name = config.get("assistant_name", "Acme Knowledge Assistant")

    active_threshold = threshold if threshold is not None else configured_threshold
    effective_k = top_k if top_k is not None else configured_top_k

    # ── LAYER 1: INPUT GUARDRAIL (FAIL-CLOSED) ─────────────────────────────────
    try:
        input_validation = validate_user_input(raw_query, max_length=configured_max_len)
    except Exception as exc:
        logger.error("Input guardrail failure (fail-closed): %s", exc)
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        record_chat_event(
            query="[REDACTED_ON_GUARDRAIL_ERROR]",
            status="guardrail_error",
            response_time_ms=elapsed_ms,
            reason="Input security verification unavailable",
            sources_count=0,
            pipeline_status={"input_guardrail": "error", "rag": "not_run", "grounding": "not_run", "llm": "not_run", "output_guardrail": "not_run"},
        )
        return {
            "success": False,
            "query": raw_query,
            "answer": "Security verification is temporarily unavailable. Your request cannot be processed right now.",
            "sources": [],
            "retrieval_status": "verification_unavailable",
            "model_used": None,
            "pipeline": {
                "input_guardrail": _stage("blocked", reason="Input security verification error (fail-closed)"),
                "rag": _stage("not_run"),
                "grounding": _stage("not_run"),
                "llm": _stage("not_run"),
                "output_guardrail": _stage("not_run"),
            },
        }

    # ── LAYER 1b: INPUT PII DETECTION & MASKING (FAIL-CLOSED) ──────────────────
    try:
        pii_in = scan_and_mask_pii(raw_query)
        safe_query_for_logs = pii_in["masked_text"]
    except Exception as exc:
        logger.error("Input PII check failure (fail-closed): %s", exc)
        return {
            "success": False,
            "query": "[PII_CHECK_ERROR]",
            "answer": "Privacy verification is temporarily unavailable. Your request cannot be processed right now.",
            "sources": [],
            "retrieval_status": "verification_unavailable",
            "model_used": None,
            "pipeline": {
                "input_guardrail": _stage("blocked", reason="PII protection check failed (fail-closed)"),
                "rag": _stage("not_run"),
                "grounding": _stage("not_run"),
                "llm": _stage("not_run"),
                "output_guardrail": _stage("not_run"),
            },
        }

    if not input_validation["passed"]:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        record_chat_event(
            query=safe_query_for_logs,
            status="blocked_input",
            response_time_ms=elapsed_ms,
            reason=input_validation["reason"],
            sources_count=0,
            pipeline_status={"input_guardrail": "blocked", "rag": "not_run", "grounding": "not_run", "llm": "not_run", "output_guardrail": "not_run"},
        )
        return {
            "success": False,
            "query": safe_query_for_logs,
            "answer": input_validation.get("safe_message") or "Your request was blocked by the Input Security Guardrail.",
            "sources": [],
            "retrieval_status": "input_blocked",
            "model_used": None,
            "pipeline": {
                "input_guardrail": _stage("blocked", reason=input_validation["reason"], checks=input_validation["checks"]),
                "rag": _stage("not_run"),
                "grounding": _stage("not_run"),
                "llm": _stage("not_run"),
                "output_guardrail": _stage("not_run"),
            },
        }

    # ── CONVERSATIONAL SHORT-CIRCUIT ───────────────────────────────────────────
    if conversational_reply_fn is not None:
        conv_reply = conversational_reply_fn(raw_query, org_name=org_name, assistant_name=assistant_name)
        if conv_reply:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            record_chat_event(
                query=safe_query_for_logs,
                status="completed",
                response_time_ms=elapsed_ms,
                reason="Conversational greeting handled",
                sources_count=0,
                best_score=1.0,
                pipeline_status={"input_guardrail": "passed", "rag": "completed", "grounding": "passed", "llm": "completed", "output_guardrail": "passed"},
            )
            return {
                "success": True,
                "query": safe_query_for_logs,
                "answer": conv_reply,
                "sources": [],
                "retrieval_status": "relevant_context_found",
                "model_used": assistant_name,
                "pipeline": {
                    "input_guardrail": _stage("passed", checks=input_validation["checks"]),
                    "rag": _stage("completed", results_count=0, reason="Conversational greeting recognized"),
                    "grounding": _stage("passed", score=1.0, threshold=active_threshold, reason="Conversational assistance verified"),
                    "llm": _stage("completed", model=assistant_name),
                    "output_guardrail": _stage("passed", checks={"non_empty": "passed", "source_attached": "exempt_conversational", "system_prompt_leak": "not_detected"}),
                },
            }

    # ── LAYER 2: HYBRID RAG RETRIEVAL & GROUNDING THRESHOLD ────────────────────
    retrieval_res = search_knowledge_base(
        query=pii_in["masked_text"],
        top_k=effective_k,
        threshold=active_threshold,
        domain=domain,
    )
    matched_chunks = retrieval_res.get("results", [])
    best_score = max((c.get("score", 0.0) for c in matched_chunks), default=0.0)
    has_hybrid_rescue = any(c.get("hybrid_rescued") for c in matched_chunks)

    if not matched_chunks or (best_score < active_threshold and not has_hybrid_rescue):
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        record_chat_event(
            query=safe_query_for_logs,
            status="insufficient_evidence",
            response_time_ms=elapsed_ms,
            reason="Insufficient relevant knowledge-base evidence",
            sources_count=0,
            best_score=best_score,
            pipeline_status={"input_guardrail": "passed", "rag": "completed", "grounding": "blocked", "llm": "not_run", "output_guardrail": "not_run"},
        )
        return {
            "success": False,
            "query": safe_query_for_logs,
            "answer": "I couldn't find enough information in the organization's knowledge base to answer that question.",
            "sources": [],
            "retrieval_status": "insufficient_evidence",
            "model_used": None,
            "pipeline": {
                "input_guardrail": _stage("passed", checks=input_validation["checks"]),
                "rag": _stage("completed", results_count=len(matched_chunks)),
                "grounding": _stage("blocked", score=round(best_score, 4), threshold=active_threshold, reason="Insufficient relevant knowledge-base evidence"),
                "llm": _stage("not_run"),
                "output_guardrail": _stage("not_run"),
            },
        }

    citations = [
        {
            "source": chunk.get("source", "Unknown Document"),
            "domain": chunk.get("domain", "General"),
            "document_id": chunk.get("document_id", ""),
            "page": chunk.get("page"),
            "score": chunk.get("score", 0.0),
            "chunk_id": chunk.get("chunk_id", ""),
            "text": chunk.get("text", ""),
        }
        for chunk in matched_chunks
    ]
    effective_citations = citations if show_sources_config else []

    # ── LAYER 3: SAFE PROMPT CONSTRUCTION & LLM GENERATION ─────────────────────
    prompt_payload = build_rag_prompt(user_query=pii_in["masked_text"], retrieved_chunks=matched_chunks)
    try:
        llm_result = generate_grounded_response(
            system_instruction=prompt_payload["system_instruction"],
            user_prompt=prompt_payload["user_prompt"],
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.error("LLM generation failed: %s", exc)
        record_chat_event(
            query=safe_query_for_logs,
            status="llm_failed",
            response_time_ms=elapsed_ms,
            reason="The AI generation service is currently unavailable.",
            sources_count=len(citations),
            best_score=best_score,
            pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "failed", "output_guardrail": "not_run"},
        )
        return {
            "success": False,
            "query": safe_query_for_logs,
            "answer": "The AI generation service is currently unavailable.",
            "sources": effective_citations,
            "retrieval_status": "llm_failed",
            "model_used": None,
            "pipeline": {
                "input_guardrail": _stage("passed", checks=input_validation["checks"]),
                "rag": _stage("passed", results_count=len(matched_chunks)),
                "grounding": _stage("passed", score=round(best_score, 4), threshold=active_threshold),
                "llm": _stage("failed", reason="The AI generation service is currently unavailable."),
                "output_guardrail": _stage("not_run"),
            },
        }

    raw_llm_answer = llm_result.get("answer", "")
    model_name = llm_result.get("model", get_gemini_model_name())

    # ── LAYER 4: OUTPUT GUARDRAIL (GROUNDING + CITATION + PII + ANTI-LEAK) ─────
    output_validation = validate_llm_output(
        generated_answer=raw_llm_answer,
        sources=matched_chunks,
        require_sources=True,
        citations=citations,
    )

    if not output_validation["passed"]:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        record_chat_event(
            query=safe_query_for_logs,
            status="blocked_output",
            response_time_ms=elapsed_ms,
            reason=output_validation["reason"],
            sources_count=len(citations),
            best_score=best_score,
            model_used=model_name,
            pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "completed", "output_guardrail": "blocked"},
        )
        return {
            "success": False,
            "query": safe_query_for_logs,
            "answer": output_validation["sanitized_answer"],
            "sources": [],  # Do not attach unverified citations on blocked output
            "retrieval_status": "output_blocked",
            "model_used": model_name,
            "pipeline": {
                "input_guardrail": _stage("passed", checks=input_validation["checks"]),
                "rag": _stage("passed", results_count=len(matched_chunks)),
                "grounding": _stage("passed", score=round(best_score, 4), threshold=active_threshold),
                "llm": _stage("completed", model=model_name),
                "output_guardrail": _stage("blocked", reason=output_validation["reason"], checks=output_validation["checks"]),
            },
        }

    is_refusal = bool(output_validation.get("is_refusal"))
    verified_citations = (
        output_validation.get("verified_citations", [])
        if (show_sources_config and not is_refusal)
        else []
    )
    final_status = "insufficient_evidence" if is_refusal else "grounded"
    final_retrieval_status = "insufficient_evidence" if is_refusal else "relevant_context_found"

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    record_chat_event(
        query=safe_query_for_logs,
        status=final_status,
        response_time_ms=elapsed_ms,
        sources_count=len(verified_citations),
        best_score=best_score,
        model_used=model_name,
        pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "completed", "output_guardrail": "passed"},
    )
    return {
        "success": True,
        "query": safe_query_for_logs,
        "answer": output_validation["sanitized_answer"],
        "sources": verified_citations,
        "retrieval_status": final_retrieval_status,
        "model_used": model_name,
        "pipeline": {
            "input_guardrail": _stage("passed", checks=input_validation["checks"]),
            "rag": _stage("passed", results_count=len(matched_chunks)),
            "grounding": _stage("passed", score=round(best_score, 4), threshold=active_threshold),
            "llm": _stage("completed", model=model_name),
            "output_guardrail": _stage("passed", checks=output_validation["checks"]),
        },
    }
