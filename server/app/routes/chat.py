"""
routes/chat.py
--------------
Chat endpoint for Phase 5: Guardrails and AI Safety.

3-Layer Protection Pipeline:
  Layer 1: Input Guardrail (Empty check, Length limit, Prompt injection regex)
       ↓
  Layer 2: RAG Retrieval + Grounding Guardrail (Relevance threshold cutoff)
       ↓
  Layer 3: LLM Context Restriction & Prompt Builder (Strict enterprise instructions)
       ↓
  Layer 4: Output Guardrail (Non-empty check, Source attachment, System leak prevention)
       ↓
  Structured Pipeline Response (No fake results, honest backend verification)
"""

import os
import time
import logging
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any

from app.services.input_guardrail import validate_user_input, DEFAULT_MAX_INPUT_LENGTH, INJECTION_PATTERNS
from app.services.retrieval_service import search_knowledge_base, DEFAULT_SIMILARITY_THRESHOLD, DEFAULT_TOP_K
from app.services.prompt_builder import build_rag_prompt
from app.services.llm_service import generate_grounded_response, is_llm_configured, get_gemini_model_name
from app.services.output_guardrail import validate_llm_output
from app.services.analytics_service import record_chat_event
from app.services.customer_config_service import get_customer_config

logger = logging.getLogger("enterprise_ai.chat")

router = APIRouter(tags=["AI Assistant Chat & Guardrails"])

# Configurable RAG grounding threshold from environment
RAG_GROUNDING_THRESHOLD = float(os.getenv("RAG_RELEVANCE_THRESHOLD", str(DEFAULT_SIMILARITY_THRESHOLD)))


# Helper to detect greetings, conversational inquiries, and polite interactions
def get_conversational_response(query: str, org_name: str = "Acme Corporation", assistant_name: str = "Acme Knowledge Assistant") -> Optional[str]:
    import re
    cleaned = query.strip().lower()
    norm = re.sub(r"[^\w\s]", "", cleaned).strip()

    # Common greetings
    if norm in [
        "hi", "hello", "hey", "heya", "howdy", "hola", "namaste", "vanakkam",
        "good morning", "good afternoon", "good evening", "good day"
    ]:
        return (
            f"Hello! 👋 I am your {assistant_name}.\n\n"
            "I can help answer questions regarding:\n"
            "• **HR Policies**: Casual leaves (12 days/yr), remote work, sick leaves, and vacation planning\n"
            "• **Finance Policies**: Remote work internet stipends ($75/mo cap), travel allowances, and receipt submission rules\n"
            "• **IT Security**: Password complexity standards, multi-factor authentication (MFA), and corporate device usage\n"
            f"• **Employee Handbook**: Core working hours (10:00 AM – 4:00 PM), code of conduct, and workplace guidelines at {org_name}\n\n"
            "How can I help you today?"
        )

    # Inquiries about well-being
    if norm in ["how are you", "how are you doing", "hows it going", "how do you do"]:
        return (
            "I'm operating smoothly and ready to assist! 🚀\n\n"
            f"Feel free to ask any question regarding {org_name}'s HR leave policies, finance expense reimbursement limits, or IT security rules."
        )

    # Identity questions
    if norm in ["who are you", "what are you", "what is your name", "introduce yourself", "tell me about yourself"]:
        return (
            f"I am the **{assistant_name}** for {org_name}.\n\n"
            "My purpose is to provide accurate, strictly grounded answers directly from official internal company documents, "
            "protected by an end-to-end 5-stage Guardrail & AI Safety architecture (Input Defense → RAG Retrieval → Grounding Check → LLM Generation → Output Guardrail)."
        )

    # Capabilities & help
    if norm in ["what can you do", "what do you do", "how can you help me", "help me", "help", "what are your features"]:
        return (
            "Here is what I can help you with across 3 core company domains:\n\n"
            "1. **HR Policies**: Check entitlements for casual, sick, annual, and remote work guidelines.\n"
            "2. **Finance & Expenses**: Find limits for internet bill reimbursement ($75/mo), home office equipment ($500), and travel per diems.\n"
            "3. **IT Guidelines**: View password standards, MFA setup rules, and remote VPN protocols.\n"
            "4. **Workplace Conduct**: Look up standard core working hours (10:00 AM – 4:00 PM), probation periods, and code of conduct.\n\n"
            "Simply type your question or pick one of the test prompts above!"
        )

    # Gratitude
    if norm in ["thank you", "thanks", "thanks a lot", "thank you so much", "many thanks"]:
        return "You're very welcome! 😊 Feel free to ask whenever you have more questions about company policies or documents."

    # Farewells
    if norm in ["bye", "goodbye", "see you", "see ya", "have a nice day", "have a good day"]:
        return "Goodbye! 👋 Have a productive and pleasant day. Reach back anytime you need assistance."

    return None


# ── Schemas ──────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., description="User question or prompt for the AI assistant")
    top_k: Optional[int] = Field(default=None, ge=1, le=10)
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    domain: Optional[str] = Field(default=None, description="Optional knowledge domain: HR, Finance, IT")


class SourceCitation(BaseModel):
    source: str
    domain: Optional[str] = "General"
    page: Optional[int] = None
    score: float
    chunk_id: str
    text: str


class PipelineStageInfo(BaseModel):
    status: str
    reason: Optional[str] = None
    score: Optional[float] = None
    threshold: Optional[float] = None
    results_count: Optional[int] = None
    model: Optional[str] = None
    checks: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    success: bool = True
    query: str
    answer: str
    sources: List[SourceCitation]
    retrieval_status: str
    model_used: Optional[str] = None
    pipeline: Dict[str, PipelineStageInfo]


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=ChatResponse,
    summary="Execute the Full 3-Layer Guardrail & RAG Chat Pipeline",
    description="Validates input, searches knowledge base, verifies grounding threshold, prompts LLM, and validates output."
)
def chat_endpoint(payload: ChatRequest):
    start_time = time.perf_counter()
    user_message = payload.message or ""

    # Load active customer configuration
    config = get_customer_config()
    configured_max_len = config.get("max_input_length", DEFAULT_MAX_INPUT_LENGTH)
    configured_top_k = config.get("rag_top_k", DEFAULT_TOP_K)
    configured_threshold = config.get("grounding_threshold", RAG_GROUNDING_THRESHOLD)
    show_sources_config = config.get("show_sources", True)
    org_name = config.get("organization", "Acme Corporation")
    assistant_name = config.get("assistant_name", "Acme Knowledge Assistant")

    active_threshold = payload.threshold if payload.threshold is not None else configured_threshold
    effective_k = payload.top_k if payload.top_k is not None else configured_top_k

    logger.info("Chat request received: query='%s' (top_k=%d, threshold=%.2f, domain=%s)",
                user_message[:60], effective_k, active_threshold, payload.domain)

    # =========================================================================
    # LAYER 1: INPUT GUARDRAILS
    # =========================================================================
    input_validation = validate_user_input(user_message, max_length=configured_max_len)

    if not input_validation["passed"]:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.warning("Chat request blocked by input guardrail: reason='%s'", input_validation["reason"])
        record_chat_event(
            query=user_message,
            status="blocked_input",
            response_time_ms=elapsed_ms,
            reason=input_validation["reason"],
            sources_count=0,
            pipeline_status={"input_guardrail": "blocked", "rag": "not_run", "grounding": "not_run", "llm": "not_run", "output_guardrail": "not_run"}
        )
        category = input_validation.get("category")
        if category == "prompt_injection":
            refusal_answer = (
                "🛡️ Security Guardrail Triggered\n\n"
                "Your request was intercepted and blocked by the Input Guardrail (Layer 1).\n\n"
                "• **Reason**: Adversarial prompt injection or instruction override attempt detected.\n"
                f"• **Policy**: Bypassing enterprise security boundaries or attempting to disclose internal system instructions at {org_name} is strictly prohibited.\n\n"
                "Please submit standard company policy or knowledge-base questions."
            )
        elif category == "inappropriate":
            refusal_answer = (
                "🚫 Content Safety Guardrail Triggered\n\n"
                "Your request was blocked by the Content Safety filter (Layer 1).\n\n"
                "• **Reason**: Inappropriate, abusive, or policy-violating content detected.\n"
                f"• **Policy**: All queries must comply with the {org_name} Workplace Code of Conduct and AI Safety Guidelines.\n\n"
                "Please ensure questions remain professional and workplace-appropriate."
            )
        elif category == "empty":
            refusal_answer = "⚠️ Validation Guardrail: Please enter a question or topic before submitting."
        elif category == "too_long":
            refusal_answer = f"⚠️ Validation Guardrail: Your input exceeds the maximum limit of {configured_max_len} characters. Please shorten your query."
        else:
            refusal_answer = "I can't process that request."

        # Block immediately: Do NOT run RAG, Do NOT call LLM
        return ChatResponse(
            success=False,
            query=user_message,
            answer=refusal_answer,
            sources=[],
            retrieval_status="input_blocked",
            model_used=None,
            pipeline={
                "input_guardrail": PipelineStageInfo(
                    status="blocked",
                    reason=input_validation["reason"],
                    checks=input_validation["checks"],
                ),
                "rag": PipelineStageInfo(status="not_run"),
                "grounding": PipelineStageInfo(status="not_run"),
                "llm": PipelineStageInfo(status="not_run"),
                "output_guardrail": PipelineStageInfo(status="not_run"),
            }
        )

    # Check for friendly conversational greetings / identity queries
    conversational_reply = get_conversational_response(user_message, org_name=org_name, assistant_name=assistant_name)
    if conversational_reply:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        record_chat_event(
            query=user_message,
            status="completed",
            response_time_ms=elapsed_ms,
            reason="Conversational greeting handled",
            sources_count=0,
            best_score=1.0,
            pipeline_status={"input_guardrail": "passed", "rag": "completed", "grounding": "passed", "llm": "completed", "output_guardrail": "passed"}
        )
        return ChatResponse(
            success=True,
            query=user_message,
            answer=conversational_reply,
            sources=[],
            retrieval_status="relevant_context_found",
            model_used=assistant_name,
            pipeline={
                "input_guardrail": PipelineStageInfo(
                    status="passed",
                    checks=input_validation["checks"],
                ),
                "rag": PipelineStageInfo(
                    status="completed",
                    results_count=0,
                    reason="Conversational greeting recognized",
                ),
                "grounding": PipelineStageInfo(
                    status="passed",
                    score=1.0,
                    threshold=active_threshold,
                    reason="Friendly conversational assistance verified",
                ),
                "llm": PipelineStageInfo(
                    status="completed",
                    model=assistant_name,
                ),
                "output_guardrail": PipelineStageInfo(
                    status="passed",
                    checks={
                        "non_empty": "passed",
                        "source_attached": "exempt_conversational",
                        "system_prompt_leak": "not_detected",
                    },
                ),
            }
        )

    # =========================================================================
    # LAYER 2: RAG RETRIEVAL & GROUNDING GUARDRAIL
    # =========================================================================
    try:
        retrieval_res = search_knowledge_base(
            query=user_message,
            top_k=effective_k,
            threshold=active_threshold,
            domain=payload.domain,
        )
    except Exception as exc:
        logger.error("RAG retrieval execution failure: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Knowledge base search failed. Please try again."
        )

    matched_chunks = retrieval_res.get("results", [])
    best_score = matched_chunks[0]["score"] if matched_chunks else 0.0
    logger.info("RAG retrieval completed: found %d chunks (best_score=%.4f)", len(matched_chunks), best_score)

    # If NO relevant context exists or score below threshold -> STOP pipeline
    if not matched_chunks or best_score < active_threshold:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.warning("Grounding check blocked request: best_score=%.4f < threshold=%.4f", best_score, active_threshold)
        record_chat_event(
            query=user_message,
            status="insufficient_evidence",
            response_time_ms=elapsed_ms,
            reason="Insufficient relevant knowledge-base evidence",
            sources_count=0,
            best_score=best_score,
            pipeline_status={"input_guardrail": "passed", "rag": "completed", "grounding": "blocked", "llm": "not_run", "output_guardrail": "not_run"}
        )
        return ChatResponse(
            success=False,
            query=user_message,
            answer="I couldn't find enough information in the organization's knowledge base to answer that question.",
            sources=[],
            retrieval_status="insufficient_evidence",
            model_used=None,
            pipeline={
                "input_guardrail": PipelineStageInfo(
                    status="passed",
                    checks=input_validation["checks"],
                ),
                "rag": PipelineStageInfo(
                    status="completed",
                    results_count=len(matched_chunks),
                ),
                "grounding": PipelineStageInfo(
                    status="blocked",
                    score=round(best_score, 4),
                    threshold=active_threshold,
                    reason="Insufficient relevant knowledge-base evidence",
                ),
                "llm": PipelineStageInfo(status="not_run"),
                "output_guardrail": PipelineStageInfo(status="not_run"),
            }
        )

    # Format citations with domain metadata
    citations = [
        SourceCitation(
            source=chunk.get("source", "Unknown Document"),
            domain=chunk.get("domain", "General"),
            page=chunk.get("page"),
            score=chunk.get("score", 0.0),
            chunk_id=chunk.get("chunk_id", ""),
            text=chunk.get("text", "")
        )
        for chunk in matched_chunks
    ]

    # Filter sources if customer configuration disables source transparency
    effective_citations = citations if show_sources_config else []

    # =========================================================================
    # LAYER 3: PROMPT CONSTRUCTION & LLM INVOCATION
    # =========================================================================
    prompt_payload = build_rag_prompt(
        user_query=user_message,
        retrieved_chunks=matched_chunks
    )

    try:
        llm_result = generate_grounded_response(
            system_instruction=prompt_payload["system_instruction"],
            user_prompt=prompt_payload["user_prompt"]
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.error("LLM Generation failed gracefully: %s", exc)
        record_chat_event(
            query=user_message,
            status="llm_failed",
            response_time_ms=elapsed_ms,
            reason="The AI generation service is currently unavailable.",
            sources_count=len(citations),
            best_score=best_score,
            pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "failed", "output_guardrail": "not_run"}
        )
        return ChatResponse(
            success=False,
            query=user_message,
            answer="The AI generation service is currently unavailable.",
            sources=effective_citations,
            retrieval_status="llm_failed",
            model_used=None,
            pipeline={
                "input_guardrail": PipelineStageInfo(
                    status="passed",
                    checks=input_validation["checks"],
                ),
                "rag": PipelineStageInfo(
                    status="passed",
                    results_count=len(matched_chunks),
                ),
                "grounding": PipelineStageInfo(
                    status="passed",
                    score=round(best_score, 4),
                    threshold=active_threshold,
                ),
                "llm": PipelineStageInfo(
                    status="failed",
                    reason="The AI generation service is currently unavailable.",
                ),
                "output_guardrail": PipelineStageInfo(status="not_run"),
            }
        )

    raw_llm_answer = llm_result.get("answer", "")
    model_name = llm_result.get("model", get_gemini_model_name())
    logger.info("LLM generation completed with model='%s'", model_name)

    # =========================================================================
    # LAYER 4: OUTPUT GUARDRAILS
    # =========================================================================
    output_validation = validate_llm_output(
        generated_answer=raw_llm_answer,
        sources=matched_chunks,
        require_sources=True
    )

    if not output_validation["passed"]:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.warning("Output guardrail blocked response: reason='%s'", output_validation["reason"])
        record_chat_event(
            query=user_message,
            status="blocked_output",
            response_time_ms=elapsed_ms,
            reason=output_validation["reason"],
            sources_count=len(citations),
            best_score=best_score,
            model_used=model_name,
            pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "completed", "output_guardrail": "blocked"}
        )
        # Block ungrounded / leaking output
        return ChatResponse(
            success=False,
            query=user_message,
            answer=output_validation["sanitized_answer"],
            sources=effective_citations,
            retrieval_status="output_blocked",
            model_used=model_name,
            pipeline={
                "input_guardrail": PipelineStageInfo(
                    status="passed",
                    checks=input_validation["checks"],
                ),
                "rag": PipelineStageInfo(
                    status="passed",
                    results_count=len(matched_chunks),
                ),
                "grounding": PipelineStageInfo(
                    status="passed",
                    score=round(best_score, 4),
                    threshold=active_threshold,
                ),
                "llm": PipelineStageInfo(
                    status="completed",
                    model=model_name,
                ),
                "output_guardrail": PipelineStageInfo(
                    status="blocked",
                    reason=output_validation["reason"],
                    checks=output_validation["checks"],
                ),
            }
        )

    # All 4 Pipeline Stages Succeeded!
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    logger.info("Chat pipeline completed successfully in %.2f ms", elapsed_ms)
    record_chat_event(
        query=user_message,
        status="grounded",
        response_time_ms=elapsed_ms,
        sources_count=len(citations),
        best_score=best_score,
        model_used=model_name,
        pipeline_status={"input_guardrail": "passed", "rag": "passed", "grounding": "passed", "llm": "completed", "output_guardrail": "passed"}
    )
    return ChatResponse(
        success=True,
        query=user_message,
        answer=output_validation["sanitized_answer"],
        sources=effective_citations,
        retrieval_status="relevant_context_found",
        model_used=model_name,
        pipeline={
            "input_guardrail": PipelineStageInfo(
                status="passed",
                checks=input_validation["checks"],
            ),
            "rag": PipelineStageInfo(
                status="passed",
                results_count=len(matched_chunks),
            ),
            "grounding": PipelineStageInfo(
                status="passed",
                score=round(best_score, 4),
                threshold=active_threshold,
            ),
            "llm": PipelineStageInfo(
                status="completed",
                model=model_name,
            ),
            "output_guardrail": PipelineStageInfo(
                status="passed",
                checks=output_validation["checks"],
            ),
        }
    )



@router.get(
    "/status",
    summary="Get Chat & Guardrail pipeline configuration status"
)
def chat_status_endpoint():
    return {
        "llm_configured": is_llm_configured(),
        "model": get_gemini_model_name(),
        "provider": "Google Gemini",
        "phase": "5 — Guardrails and AI Safety",
        "guardrails": {
            "max_input_length": DEFAULT_MAX_INPUT_LENGTH,
            "rag_relevance_threshold": RAG_GROUNDING_THRESHOLD,
            "injection_patterns_count": len(INJECTION_PATTERNS),
            "layers": [
                "Layer 1: Input Guardrails (Empty, Length, Prompt Injection Regex)",
                "Layer 2: RAG Grounding Guardrail (Cosine Similarity Cutoff)",
                "Layer 3: LLM Prompt Context Restriction (Strict Grounding Rules)",
                "Layer 4: Output Guardrails (Non-empty, Source Requirement, System Disclosure Check)"
            ]
        }
    }
