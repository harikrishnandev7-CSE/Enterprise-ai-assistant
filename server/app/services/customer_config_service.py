"""
services/customer_config_service.py
-----------------------------------
FDE Customer Configuration and Profile management service for Phase 8.

Maintains customer-specific parameters (Acme Corporation) and runtime settings:
- Organization Name
- Assistant Name
- Knowledge Domains (HR, Finance, IT)
- Maximum Input Length
- RAG Top-K
- Grounding Threshold
- Allow Unknown Answers
- Show Sources

Stored in server/data/customer_config.json for persistence without requiring a full database.
"""

import json
import logging
import threading
from pathlib import Path
from typing import Dict, Any

from app.services.storage_utils import atomic_write_text

logger = logging.getLogger("enterprise_ai.customer_config")
_config_lock = threading.Lock()

from app.config.storage import CUSTOMER_CONFIG_FILE as CONFIG_FILE

DEFAULT_CONFIG: Dict[str, Any] = {
    "organization": "Acme Corporation",
    "assistant_name": "Acme Knowledge Assistant",
    "domains": ["HR", "Finance", "IT"],
    "max_input_length": 2000,
    "rag_top_k": 3,
    "grounding_threshold": 0.42,
    "allow_unknown_answers": True,
    "show_sources": True,
}

CUSTOMER_SCENARIO: Dict[str, Any] = {
    "customer": "Acme Corporation",
    "project": "Internal Knowledge Assistant",
    "business_goal": "Help employees quickly find answers from approved company documentation.",
    "status": "Implementation Ready",
    "requirements": [
        {
            "id": "REQ-1",
            "title": "Approved Document Grounding",
            "description": "The assistant must answer using approved company documents.",
            "control": "RAG + Grounding Threshold + Grounded Prompt",
            "verification": "Ask questions outside the knowledge base to ensure no unsupported answers.",
            "status": "Verified"
        },
        {
            "id": "REQ-2",
            "title": "No Invented Policies",
            "description": "The assistant must not invent company policies (prevent hallucination).",
            "control": "Grounding Threshold + Demarcated SOURCE Context + LLM Instruction",
            "verification": "Negative question testing with unrelated concepts.",
            "status": "Verified"
        },
        {
            "id": "REQ-3",
            "title": "Refuse Insufficient Evidence",
            "description": "The assistant must refuse questions when sufficient evidence is unavailable.",
            "control": "Cosine Similarity Cutoff (Relevance Threshold)",
            "verification": "Test query with zero relevant context; confirm LLM is halted.",
            "status": "Verified"
        },
        {
            "id": "REQ-4",
            "title": "Prompt Injection Protection",
            "description": "Prompt injection attempts must be blocked before reaching the vector store or LLM.",
            "control": "Layer 1 Input Guardrail Regex + Sanitized Refusal",
            "verification": "Execute adversarial jailbreak and system leak test queries.",
            "status": "Verified"
        },
        {
            "id": "REQ-5",
            "title": "Source Provenance Transparency",
            "description": "Employees should be able to understand where an answer came from.",
            "control": "Source Citation List + Retrieved Context Chunk Inspector",
            "verification": "Inspect returned sources and verify document, page, and chunk match.",
            "status": "Verified"
        },
        {
            "id": "REQ-6",
            "title": "Engineering Observability",
            "description": "The engineering team must be able to inspect retrieval and guardrail behavior.",
            "control": "5-Stage Pipeline Telemetry + Real-Time Execution Audit Log",
            "verification": "Review latency, score distributions, and stage states.",
            "status": "Verified"
        },
        {
            "id": "REQ-7",
            "title": "Customer Configuration",
            "description": "The system should be configurable without rewriting the core application.",
            "control": "Dynamic Customer Configuration API + Runtime Settings",
            "verification": "Update Top-K and Grounding Threshold via UI; verify immediate effect.",
            "status": "Verified"
        }
    ],
    "feedback_items": [
        {
            "id": "FB-1",
            "customer_quote": "Our HR team wants the assistant to clearly show which policy document was used.",
            "engineering_interpretation": "Users need verifiable answer provenance and context attribution.",
            "technical_change": "Added SourceList citation badges and collapsible RetrievedContext inspector.",
            "validation_method": "Verify answer citations match the retrieved source document.",
            "status": "Implemented"
        },
        {
            "id": "FB-2",
            "customer_quote": "Users are asking questions outside our knowledge base. We don't want unsupported answers.",
            "engineering_interpretation": "Insufficient evidence must halt generation before the LLM can hallucinate.",
            "technical_change": "Configured mathematical Cosine Similarity Grounding Threshold cutoff.",
            "validation_method": "Execute unknown policy queries (e.g., private jet policy) to confirm refusal.",
            "status": "Implemented"
        },
        {
            "id": "FB-3",
            "customer_quote": "Administrators need to see why a request was blocked.",
            "engineering_interpretation": "Security intercepts must provide structured diagnostic classification without disclosing secrets.",
            "technical_change": "Added 3-Layer Guardrail status reporting with specific intercept reasons (empty, injection, ungrounded).",
            "validation_method": "Submit adversarial queries and verify structured block reasons in pipeline telemetry.",
            "status": "Implemented"
        }
    ],
    "iteration_history": [
        {
            "version": "Version 1",
            "title": "Basic RAG Assistant",
            "description": "Standard naive RAG pipeline connecting vector search to model completion."
        },
        {
            "version": "Version 2",
            "title": "Added Source Transparency",
            "description": "Introduced citation tracking, page numbering, and retrieved context chunks."
        },
        {
            "version": "Version 3",
            "title": "Added Grounding Protection",
            "description": "Implemented cosine similarity relevance threshold cutoff to prevent hallucinations."
        },
        {
            "version": "Version 4",
            "title": "Added Prompt Injection Guardrail",
            "description": "Enforced Layer 1 input regex scanning and Layer 4 system leak detection."
        },
        {
            "version": "Version 5",
            "title": "Customer-Specific Configuration & FDE Simulation",
            "description": "Domain metadata classification, dynamic Acme customer settings, and dual-mode simulation."
        }
    ]
}


def get_customer_config() -> Dict[str, Any]:
    """Retrieve current customer configuration, creating default if not found."""
    with _config_lock:
        if not CONFIG_FILE.exists():
            try:
                atomic_write_text(CONFIG_FILE, json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False))
            except Exception as exc:
                logger.warning("Could not write default customer config: %s", exc)
            return dict(DEFAULT_CONFIG)

        try:
            content = CONFIG_FILE.read_text(encoding="utf-8")
            data = json.loads(content)
            merged = {**DEFAULT_CONFIG, **data}
            return merged
        except Exception as exc:
            logger.warning("Error reading customer config file: %s. Using defaults.", exc)
            return dict(DEFAULT_CONFIG)


def save_customer_config(new_config: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and persist new customer configuration."""
    with _config_lock:
        if CONFIG_FILE.exists():
            try:
                content = CONFIG_FILE.read_text(encoding="utf-8")
                current = {**DEFAULT_CONFIG, **json.loads(content)}
            except Exception:
                current = dict(DEFAULT_CONFIG)
        else:
            current = dict(DEFAULT_CONFIG)

        # Validate and sanitize values
        if "organization" in new_config and str(new_config["organization"]).strip():
            current["organization"] = str(new_config["organization"]).strip()

        if "assistant_name" in new_config and str(new_config["assistant_name"]).strip():
            current["assistant_name"] = str(new_config["assistant_name"]).strip()

        if "max_input_length" in new_config:
            try:
                val = int(new_config["max_input_length"])
                current["max_input_length"] = max(100, min(10000, val))
            except (ValueError, TypeError):
                pass

        if "rag_top_k" in new_config:
            try:
                val = int(new_config["rag_top_k"])
                current["rag_top_k"] = max(1, min(10, val))
            except (ValueError, TypeError):
                pass

        if "grounding_threshold" in new_config:
            try:
                val = float(new_config["grounding_threshold"])
                current["grounding_threshold"] = round(max(0.0, min(1.0, val)), 4)
            except (ValueError, TypeError):
                pass

        if "allow_unknown_answers" in new_config:
            current["allow_unknown_answers"] = bool(new_config["allow_unknown_answers"])

        if "show_sources" in new_config:
            current["show_sources"] = bool(new_config["show_sources"])

        if "domains" in new_config and isinstance(new_config["domains"], list):
            current["domains"] = [str(d).strip() for d in new_config["domains"] if str(d).strip()]

        atomic_write_text(CONFIG_FILE, json.dumps(current, indent=2, ensure_ascii=False))
        logger.info("Saved updated customer configuration: %s", current)
        return current


def get_customer_scenario() -> Dict[str, Any]:
    """Return the full FDE customer scenario definition."""
    config = get_customer_config()
    scenario = dict(CUSTOMER_SCENARIO)
    scenario["organization"] = config.get("organization", "Acme Corporation")
    scenario["assistant_name"] = config.get("assistant_name", "Acme Knowledge Assistant")
    scenario["domains"] = config.get("domains", ["HR", "Finance", "IT"])
    return scenario
