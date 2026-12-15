# Enterprise AI Knowledge Assistant — Project Summary

**Forward Deployed Engineering Implementation Simulation**

---

## 30-Second Elevator Pitch

> "This project demonstrates how a Forward Deployed Engineer solves a real-world enterprise problem: delivering an internal AI assistant for Acme Corporation that answers HR, Finance, and IT policy questions with zero hallucination. By engineering a 5-stage RAG pipeline with a 3-layer deterministic guardrail perimeter, we block prompt injections in under a millisecond, mathematically refuse unsupported questions without spending LLM tokens, and provide employees with verified source citations. We then established customer feedback loops, automated contract validation, and a runtime configuration engine to achieve formal customer acceptance."

---

## 2-Minute Executive Summary

> "Enterprise generative AI initiatives often fail because raw large language models are non-deterministic, prone to hallucinating non-existent corporate policies, susceptible to adversarial prompt injections, and unable to provide verifiable citations.
>
> In this engagement, an FDE embedded with Acme Corporation to deploy an **Internal Knowledge Assistant** across three corporate domains: Human Resources, Finance, and Information Technology.
>
> Rather than deploying a generic chatbot, we engineered an end-to-end architecture with defense-in-depth:
> 1. **Ingestion & Domain Classification:** Corporate PDFs and policy texts are extracted, cleaned, chunked using sliding windows, embedded into 384-dimensional vector space, and indexed in ChromaDB with metadata tags for HR, Finance, and IT.
> 2. **3-Layer Guardrail Perimeter:** Layer 1 inspects incoming queries and halts prompt injections in <1ms; Layer 2 checks vector similarity scores against a tuned `0.42` grounding threshold, halting execution if evidence is insufficient; Layer 3 validates generated output to guarantee source citations and prevent system prompt leakage.
> 3. **FDE Lifecycle & Customer Co-Design:** We simulated stakeholder feedback loops from HR, Legal, and Security, driving architectural iterations from basic RAG (V1) to citation provenance (V2), grounding protection (V3), adversarial defense (V4), and runtime customer configuration (V5).
> 4. **Verification & Observability:** The system features 100% automated contract test coverage, real-time millisecond pipeline telemetry, and role-based view switching between a non-technical Customer Demo Mode and a diagnostic Engineering Mode.
>
> This demonstrates the essence of Forward Deployed Engineering: turning complex customer constraints into a reliable, secure, verified, and accepted software solution."

---

## Complete Project Specification

| Attribute | Details |
| :--- | :--- |
| **Project Name** | Enterprise AI Knowledge Assistant — Forward Deployed Engineering Demo |
| **Customer** | Acme Corporation (1,500 employees; HR, Finance, IT domains) |
| **Business Problem** | High support ticket burden, lack of authoritative self-serve policy answers, high risk of LLM hallucinations on corporate compliance topics. |
| **Solution** | Grounded, domain-classified, guardrail-protected internal AI assistant with full execution telemetry and runtime configuration. |
| **Core Architecture** | 5-Stage Observable Pipeline: Input Guardrail → Vector Search → Grounding Check → LLM Generation → Output Guardrail. |
| **Technology Stack** | React 19, Vite, Tailwind CSS, Python 3.11+, FastAPI, ChromaDB, SentenceTransformers (`all-MiniLM-L6-v2`), Google Gemini (`gemini-2.5-flash`), pypdf. |
| **Ingestion Pipeline** | PDF/TXT extraction → text sanitization → sliding-window chunking (500 chars / 50 overlap) → 384-dim embeddings → ChromaDB persistent storage with domain metadata. |
| **Retrieval Engine (RAG)** | Cosine distance search with optional department metadata filtering (`where={"domain": "HR"}`) and Top-K chunk retrieval. |
| **LLM Integration** | Structured prompt assembly with demarcated source blocks, low temperature (0.1) for strict factual synthesis, and multi-model candidate fallback. |
| **Safety & Guardrails** | Layer 1 Input regex / length guardrail; Layer 2 Grounding relevance cutoff ($0.42$); Layer 3 Output citation verification and confidential token sanitizer. |
| **FDE Engagement Flow** | `DISCOVER → DEFINE → BUILD → DEPLOY → TEST → FEEDBACK → ITERATE → ACCEPT` |
| **Testing & Quality** | 10-test customer scenario validation suite (`test_phase8.py`) + 12-test end-to-end integration suite (`test_phase7.py`) passing at 100%. |
| **Known Limitations** | Keyword-based injection regex is prototype-grade; ChromaDB uses local disk storage; single-tenant simulation; no enterprise SSO. |
| **Future Scope** | Distributed vector database (Pinecone/Milvus), asynchronous Celery/Kafka document queue, enterprise SAML/OAuth2 SSO, multi-tenant isolation. |
