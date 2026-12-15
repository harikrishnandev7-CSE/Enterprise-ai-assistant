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
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any

from app.services.auth_service import require_role

from app.services.input_guardrail import DEFAULT_MAX_INPUT_LENGTH, INJECTION_PATTERNS
from app.services.output_guardrail import SYSTEM_LEAK_PATTERNS
from app.services.retrieval_service import DEFAULT_SIMILARITY_THRESHOLD
from app.services.llm_service import is_llm_configured, get_gemini_model_name
from app.services.customer_config_service import get_customer_config
from app.services.guardrail_orchestrator import execute_guarded_chat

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
def chat_endpoint(payload: ChatRequest, _user: dict = Depends(require_role("admin", "user"))):
    try:
        return execute_guarded_chat(
            user_message=payload.message or "",
            top_k=payload.top_k,
            threshold=payload.threshold,
            domain=payload.domain,
            conversational_reply_fn=get_conversational_response,
        )
    except Exception as exc:
        logger.error("Chat pipeline execution failure: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Knowledge base search failed. Please try again."
        )



@router.get(
    "/status",
    summary="Get Chat & Guardrail pipeline configuration status"
)
def chat_status_endpoint(_user: dict = Depends(require_role("admin", "user"))):
    config = get_customer_config()
    active_threshold = config.get("grounding_threshold", DEFAULT_SIMILARITY_THRESHOLD)
    return {
        "llm_configured": is_llm_configured(),
        "model": get_gemini_model_name(),
        "provider": "Google Gemini",
        "phase": "2 — Reliable & Advanced Guardrails",
        "guardrails": {
            "max_input_length": config.get("max_input_length", DEFAULT_MAX_INPUT_LENGTH),
            "rag_relevance_threshold": active_threshold,
            "injection_patterns_count": len(INJECTION_PATTERNS),
            "system_disclosure_patterns_count": len(SYSTEM_LEAK_PATTERNS),
            "document_security_scanner": "active",
            "grounding_verifier": "active",
            "citation_verifier": "active",
            "pii_protection": "active",
            "fail_closed": True,
            "layers": [
                "Layer 1: Input Guardrails (Unicode Normalization, Regex, Paraphrase Heuristics, PII)",
                "Layer 2: Document Security & RAG Grounding Guardrail (Trust Metadata + 0.42 Cutoff)",
                "Layer 3: Safe Prompt Construction (Untrusted <evidence> Isolation)",
                "Layer 4: Output Guardrails (Claim Grounding, Citation Verification, PII Redaction, Anti-Leak)"
            ]
        }
    }
