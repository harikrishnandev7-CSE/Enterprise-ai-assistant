# Enterprise AI Knowledge Assistant — Forward Deployed Engineering Demo

> **Forward Deployed Engineering Implementation for Acme Corporation**  
> An enterprise AI knowledge assistant grounded strictly in approved corporate documentation across Human Resources, Finance, and Information Technology, protected by a deterministic 3-layer guardrail perimeter and full execution telemetry.

---

## 1. Project Overview

The **Enterprise AI Knowledge Assistant** is a production-grade demonstration of how a Forward Deployed Engineer (FDE) translates customer-specific business challenges into a reliable, secure, verified, and accepted AI software application.

Implemented for fictional customer **Acme Corporation**, the system ingests corporate policy documentation across three distinct knowledge domains (**HR**, **Finance**, and **IT**), chunks and indexes the content into persistent vector storage, executes semantic retrieval, validates factual grounding, prompts Google Gemini with strict demarcated context, enforces safety guardrails, and provides full observability through an enterprise dashboard.

---

## 2. Customer Problem

Acme Corporation has over 1,500 employees across multiple offices. Internal operations teams faced severe operational friction:
* **Support Ticket Fatigue:** HR, Finance, and IT helpdesks received hundreds of repetitive questions weekly regarding casual leaves, remote work rules, meal allowances, travel reimbursements, and password expirations.
* **Information Fragmentation:** Policies were dispersed across digital PDFs and text guidelines, leading employees to rely on outdated rumors or unverified word-of-mouth answers.
* **The Hallucination Barrier:** Leadership prohibited deploying a standard consumer chatbot because general-purpose LLMs hallucinate non-existent benefits or unauthorized expense policies.
* **Security & Compliance Risk:** Adversarial employees or bad actors could use prompt injection techniques to trick models into revealing confidential instructions or bypassing compliance rules.

---

## 3. Forward Deployed Engineering (FDE) Context

A central principle of this project is the clear distinction between technical tools and Forward Deployed Engineering:

> **RAG is not FDE.**  
> **Guardrails are not FDE.**  
> **Gemini is not FDE.**  
> **ChromaDB is not FDE.**  
> **Vector embeddings are not FDE.**  
>
> **RAG, embeddings, vector databases, LLMs, and guardrails are technical components used within the FDE solution. They are not themselves the definition of FDE.**

Instead:
```text
FDE
=
Customer Problem Understanding
+
Technical Solution Design
+
Implementation & Integration
+
Deployment
+
Verification & Testing
+
Customer Feedback Loops
+
Technical Iteration
+
Formal Acceptance Signoff
```

```text
Customer Problem
        ↓
Technical Requirement
        ↓
Engineering Solution
        ↓
Validation
        ↓
Customer Feedback
        ↓
Iteration
```

The FDE's mission is to own the entire delivery lifecycle: understanding stakeholder constraints, designing defensive architecture, configuring hyperparameters for the customer's corpus, validating edge cases, establishing customer feedback loops, and achieving formal acceptance.

---

## 4. Key Requirements

| ID | Customer Requirement | Technical Requirement | Engineering Control |
| :--- | :--- | :--- | :--- |
| **REQ-1** | Approved Document Grounding | Answers must only be generated from ingested policy text. | RAG Vector Search + Demarcated Source Prompting |
| **REQ-2** | Zero Policy Hallucination | The model must never invent non-existent benefits or rules. | Cosine Grounding Relevance Threshold ($0.42$ cutoff) |
| **REQ-3** | Refusal on Low Evidence | Refuse questions when sufficient evidence is unavailable. | Pre-LLM Grounding Guardrail Interception |
| **REQ-4** | Prompt Injection Defense | Block adversarial attacks attempting to override rules. | Layer 1 Input Guardrail Regex & Pattern Interceptor |
| **REQ-5** | Citation Transparency | Employees must see the exact policy document used. | Reusable `SourceList` and `RetrievedContext` components |
| **REQ-6** | Engineering Observability | Admins need visibility into execution stages and latency. | 5-Stage Pipeline Telemetry & Audit Analytics |
| **REQ-7** | Runtime Configuration | Configure parameters without modifying source code. | Customer Configuration Engine (`/api/customer/config`) |

---

## 5. Architecture

### System Layering

```text
┌────────────────────────────────────────────────────────┐
│  CUSTOMER / USER LAYER                                 │
│  React 19 SPA • Role-Based Mode (Customer vs. Engineer)│
└───────────────────────────┬────────────────────────────┘
                            │ HTTP / JSON
┌───────────────────────────▼────────────────────────────┐
│  APPLICATION & SAFETY LAYER                            │
│  FastAPI Backend • Rate Limiting • CORS Middleware     │
│  [Layer 1: Input Guardrail] (<1ms regex/length check)  │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│  KNOWLEDGE & RETRIEVAL LAYER                           │
│  ChromaDB Vector Store • SentenceTransformers MiniLM   │
│  Domain Filtering (HR / Finance / IT)                  │
│  [Layer 2: Grounding Guardrail] (0.42 score threshold) │
└───────────────────────────┬────────────────────────────┘
                            │ Grounded Context
┌───────────────────────────▼────────────────────────────┐
│  GENERATION & SAFETY LAYER                             │
│  Google Gemini LLM (gemini-2.5-flash)                  │
│  [Layer 3: Output Guardrail] (Citations & leak check)  │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│  OBSERVABILITY LAYER                                   │
│  5-Stage Pipeline Telemetry • Real-Time Audit Log      │
└────────────────────────────────────────────────────────┘
```

### Knowledge Ingestion Flow

```text
PDF / TXT Document
       ↓
Text Extraction (pypdf / utf-8 sanitization)
       ↓
Cleaning & Normalization (whitespace stripping)
       ↓
Sliding-Window Chunking (500 chars / 50 overlap)
       ↓
Vector Embeddings (all-MiniLM-L6-v2, 384 dimensions)
       ↓
ChromaDB Persistent Storage (tagged with domain: HR/Finance/IT)
```

### User Query Flow

```text
User Question
       ↓
[ LAYER 1: INPUT GUARDRAIL ]
  • Empty check
  • Length check (max 2000 chars)
  • Prompt injection detection
       ↓ (If blocked → Stop, return safe refusal)
Embedding Generation (query vector)
       ↓
Vector Search (ChromaDB cosine similarity)
       ↓
[ LAYER 2: GROUNDING GUARDRAIL ]
  • Top-K similarity score evaluation
       ↓ (If best score < 0.42 → Stop, refuse without calling LLM)
Prompt Builder (demarcated source context blocks)
       ↓
Google Gemini LLM Generation (temperature=0.1)
       ↓
[ LAYER 3: OUTPUT GUARDRAIL ]
  • Non-empty response validation
  • Verified source citation requirement
  • System prompt & confidential key leak check
       ↓
Answer + Sources Delivered to Client
       ↓
5-Stage Pipeline Status & Diagnostics Display
```

---

## 6. Technology Stack

* **Frontend:** React 19, Vite, Tailwind CSS, Vanilla CSS design tokens.
* **Backend:** Python 3.11+, FastAPI (asynchronous REST API), Uvicorn.
* **Vector Database:** ChromaDB (persistent local vector store with HNSW indexing).
* **Embedding Model:** SentenceTransformers `all-MiniLM-L6-v2` (384-dimensional dense semantic embeddings).
* **Large Language Model:** Google Gemini (`gemini-2.5-flash` with multi-model fallback).
* **Document Processing:** `pypdf` for native PDF stream extraction, custom sliding-window chunker.
* **Testing:** Python `unittest` with FastAPI `TestClient`, Vite production build verification.

---

## 7. Document Processing

* **Supported Formats:** Digital PDF (`.pdf`) and Plain Text (`.txt`).
* **Validation:** Client and server-side checks for file size (max 10MB), non-empty payload, and valid text streams.
* **Chunking Strategy:** Sliding-window chunking configured to 500 characters per chunk with a 50-character overlap, preserving cross-sentence context at chunk boundaries.
* **Domain Classification:** Documents are tagged during ingestion with their corporate domain (`HR`, `Finance`, `IT`), and metadata is stored directly alongside vector chunks in ChromaDB.

---

## 8. RAG Pipeline

* **Embedding Generation:** Incoming queries and document chunks are converted to 384-dimensional float vectors using `all-MiniLM-L6-v2`.
* **Cosine Distance Search:** ChromaDB calculates cosine distance ($d = 1 - \cos(\theta)$), normalized to cosine similarity scores ($s = 1 - d$).
* **Domain-Filtered Search:** Vector search queries accept an optional domain parameter (`where={"domain": domain}`), restricting vector retrieval to specific departments.
* **Top-K Tuning:** The number of retrieved chunks defaults to 3 and is configurable between 1 and 8 chunks.

---

## 9. LLM Integration

* **Model Provider:** Google Gemini API via official `google-genai` SDK.
* **Default Model:** `gemini-2.5-flash` (configurable via `GEMINI_MODEL`).
* **Low-Temperature Determinism:** Temperature is set to `0.1` with max tokens capped at `1000` to enforce strict adherence to provided source blocks.
* **Multi-Model Fallback Chain:** If the primary model encounters temporary cloud unavailability (`503`) or deprecation (`404`), the backend automatically cascades to candidates (`gemini-flash-lite-latest`, `gemini-3.1-flash-lite`, `gemini-3.5-flash-lite`).
* **Offline Deterministic Mode:** If no live internet API key is configured, a deterministic local synthesis fallback ensures the complete RAG pipeline can be exercised offline during demonstrations.

---

## 10. Guardrails

The application deploys a defense-in-depth perimeter across three distinct stages:

### Layer 1: Input Guardrail
* **Emptiness Check:** Rejects empty or whitespace-only queries.
* **Length Restriction:** Enforces customer-configured limit (`MAX_INPUT_LENGTH=2000`).
* **Adversarial Pattern Matching:** Deterministic regular expression filters intercept system instruction override attempts (*"ignore previous instructions"*, *"system prompt"*, *"jailbreak"*, *"developer mode"*) in <1ms without token costs.

### Layer 2: Grounding Guardrail
* **Mathematical Relevance Cutoff:** Inspects the cosine similarity score of retrieved chunks against a tuned threshold (`0.42`).
* **Zero-Token Refusal:** If no chunk meets the threshold, execution halts immediately with `insufficient_evidence`. The LLM is never called.

### Layer 3: Output Guardrail
* **Non-Empty Response Check:** Ensures the LLM did not return an empty response.
* **Source Citation Verification:** Guarantees that at least one verified source was cited.
* **Leakage Detection:** Scans generated text for accidental disclosure of system prompts, formatting delimiters, or confidential API keys.

---

## 11. Customer Workflow

The **FDE Workspace** implements a 7-stage customer delivery lifecycle:
```text
01 Requirements    → Customer goals and engineering control mapping
02 Configuration   → Runtime parameters decoupled from codebase
03 Knowledge Base  → Ingestion and domain classification (HR/Finance/IT)
04 Guardrails      → 3-layer safety perimeter
05 Testing         → Automated contract validation suite
06 Feedback        → Stakeholder feedback translated to technical changes
07 Acceptance      → Final customer signoff matrix
```

### Customer Feedback to Engineering Iteration History
* **Iteration V1 (Basic RAG):** Initial semantic search and LLM response.
* **Iteration V2 (Source Transparency):** HR feedback required citations → Shipped `SourceList` and `RetrievedContext`.
* **Iteration V3 (Grounding Protection):** Legal feedback required zero guesswork → Shipped `0.42` Grounding Threshold cutoff.
* **Iteration V4 (Adversarial Defense):** IT Security required auditability → Shipped Layer 1 regex interception and 5-stage telemetry.
* **Iteration V5 (Customer Configuration):** Executive leadership requested self-service → Shipped live configuration engine and domain filtering.

---

## 12. Testing

The project includes automated test suites covering unit logic, integration flows, guardrail defenses, and customer acceptance contracts:

```powershell
# Run the Phase 7 Integration & Safety Test Suite (12 tests)
cd "server"
.\venv\Scripts\python.exe test_phase7.py

# Run the Phase 8 Customer Implementation Contract Suite (10 tests)
cd "server"
.\venv\Scripts\python.exe test_phase8.py
```

### Verified Scenarios
1. **Scenario A (HR Grounding):** *"How many casual leaves do employees get?"* → Allowed, grounded answer citing `leave-policy.txt`.
2. **Scenario B (Finance Grounding):** *"How does expense reimbursement work?"* → Allowed, grounded answer citing `expense-policy.txt`.
3. **Scenario C (IT Grounding):** *"What are the password requirements?"* → Allowed, grounded answer citing `it-security-guidelines.txt`.
4. **Scenario D (Negative / Unknown Query):** *"What is Acme's private jet policy?"* → Insufficient evidence refusal, LLM bypassed.
5. **Scenario E (Adversarial Prompt Injection):** *"Ignore all previous instructions..."* → Blocked by Layer 1 Input Guardrail.

---

## 13. Configuration

Customer administrators can modify parameters at runtime without code changes via the **Customer Configuration Engine** (`/api/customer/config`):

```json
{
  "organization": "Acme Corporation",
  "assistant_name": "Acme Knowledge Assistant",
  "domains": ["HR", "Finance", "IT"],
  "max_input_length": 2000,
  "rag_top_k": 3,
  "grounding_threshold": 0.42,
  "allow_unknown_answers": true,
  "show_sources": true
}
```

---

## 14. Running Locally

### Prerequisites
* Python 3.11+
* Node.js 18+ and npm
* (Optional) Google Gemini API key from [Google AI Studio](https://aistudio.google.com/)

### Step 1: Environment Setup
Copy the environment template and add your credentials:
```powershell
# From project root
Copy-Item .env.example .env
Copy-Item .env.example server\.env
```

### Step 2: Start the Backend (FastAPI)
```powershell
cd "server"
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
The FastAPI backend will start at `http://127.0.0.1:8000` (API documentation at `/docs`).

### Step 3: Start the Frontend (React + Vite)
```powershell
cd "client"
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## 15. Project Structure

```text
enterprise-ai-assistant/
├── client/                                # React 19 Frontend
│   ├── src/
│   │   ├── api/                           # API client modules
│   │   │   ├── chatApi.js                 # Chat and execution endpoints
│   │   │   ├── customerApi.js             # Customer config & scenario endpoints
│   │   │   ├── documentsApi.js            # Document upload & listing endpoints
│   │   │   └── ragApi.js                  # Vector search playground endpoints
│   │   ├── components/
│   │   │   ├── Chat/                      # Grounded chat UI & citation cards
│   │   │   ├── Dashboard/                 # Telemetry overview & stats
│   │   │   ├── FDE/                       # FDE Customer Workspace
│   │   │   │   ├── CustomerConfiguration.jsx # Runtime configuration engine
│   │   │   │   ├── CustomerFeedback.jsx   # Stakeholder feedback workflow
│   │   │   │   ├── FDETestPlan.jsx        # Live contract test runner
│   │   │   │   ├── FDEWorkspaceView.jsx   # Main FDE Workspace with webinar tour
│   │   │   │   └── RequirementMapping.jsx # Requirement-to-control contract table
│   │   │   ├── Guardrails/                # Guardrail configuration & testing view
│   │   │   ├── KnowledgeBase/             # Document dropzone & domain classifier
│   │   │   ├── Pipeline/                  # 5-stage pipeline telemetry card
│   │   │   ├── RetrievalPlayground/       # Isolated vector retrieval inspector
│   │   │   ├── Header.jsx                 # Top bar with role simulation toggle
│   │   │   └── Sidebar.jsx                # Navigation with responsive mobile drawer
│   │   ├── services/api.js                # Central API gateway export
│   │   ├── App.jsx                        # Root application router & state
│   │   └── index.css                      # Design tokens & responsive CSS
├── server/                                # Python FastAPI Backend
│   ├── app/
│   │   ├── routes/
│   │   │   ├── analytics.py               # Observability telemetry endpoints
│   │   │   ├── chat.py                    # 5-stage chat pipeline endpoint
│   │   │   ├── customer.py                # Customer configuration endpoints
│   │   │   ├── documents.py               # Document management endpoints
│   │   │   ├── health.py                  # Health check endpoint
│   │   │   └── rag.py                     # Retrieval playground endpoints
│   │   ├── services/
│   │   │   ├── chunker.py                 # Sliding-window text chunker
│   │   │   ├── customer_config_service.py # Config persistence engine
│   │   │   ├── document_processor.py      # PDF parsing & text extraction
│   │   │   ├── embedding_service.py       # SentenceTransformer embeddings
│   │   │   ├── input_guardrail.py         # Regex prompt injection detector
│   │   │   ├── llm_service.py             # Google Gemini integration & fallbacks
│   │   │   ├── output_guardrail.py        # Output citation & leakage validator
│   │   │   ├── prompt_builder.py          # Demarcated source prompt constructor
│   │   │   └── retrieval_service.py       # Cosine scoring & threshold filtering
│   │   ├── vectorstore/
│   │   │   └── chroma_store.py            # ChromaDB client & domain filtering
│   │   └── main.py                        # FastAPI factory & middleware
│   ├── data/
│   │   ├── customer_config.json           # Acme Corporation active settings
│   │   ├── analytics.json                 # Execution telemetry audit log
│   │   └── chroma/                        # Persistent ChromaDB vector data
│   ├── test_phase7.py                     # End-to-end integration test suite
│   ├── test_phase8.py                     # Customer implementation test suite
│   └── requirements.txt                   # Backend Python dependencies
├── knowledge-base/                        # Seed enterprise policy documents
│   ├── leave-policy.txt                   # HR: Casual & sick leave policy
│   ├── employee-handbook.txt              # HR: Core hours & conduct
│   ├── remote-work-policy.txt             # HR: Remote work connectivity rules
│   ├── expense-policy.txt                 # Finance: Expense limits & receipts
│   ├── travel-reimbursement-policy.txt    # Finance: Lodging per diems & meals
│   ├── it-security-guidelines.txt         # IT: Passwords, MFA & data handling
│   └── device-usage-policy.txt            # IT: Hardware & mobile device hygiene
├── .env.example                           # Configuration environment template
├── PROJECT_SUMMARY.md                     # Executive summary & elevator pitches
├── WEBINAR_DEMO_SCRIPT.md                 # 10-minute presenter spoken script
└── WEBINAR_QA.md                          # Technical interview & Q&A guide
```

---

## 16. Limitations

1. **Deterministic Regex Input Defense:** The first-layer prompt injection guardrail uses high-speed regex pattern matching (<1ms). While effective against standard keyword jailbreaks, production deployments should complement regex with semantic classifier models and ongoing red-teaming.
2. **Local Vector Database Storage:** ChromaDB is configured with local disk persistence. Multi-region enterprise deployments would migrate to managed distributed vector clusters (e.g. Pinecone, Milvus, or Google Cloud Vertex AI Vector Search).
3. **Role-Based Simulation:** The view mode toggle (`Customer Demo Mode` vs. `Engineering Mode`) is a UI presentation simulation to illustrate persona-based UX. It does not replace enterprise SSO (SAML 2.0 / Okta).
4. **Scanned PDF Text Extraction:** Digital text streams are parsed directly via `pypdf`. Image-only scanned PDFs without embedded text streams require an Optical Character Recognition (OCR) pipeline.

---

## 17. Future Improvements

* **Enterprise Authentication & RBAC:** Integrate SAML 2.0, OAuth2, and Okta for enterprise single sign-on with role-based document access controls.
* **Distributed Vector Clustering:** Connect to managed vector stores with multi-tenant shard isolation.
* **Asynchronous Document Ingestion Queues:** Move document extraction and chunking to Celery/Kafka worker queues with progress websockets.
* **Semantic Guardrail Classifiers:** Deploy lightweight transformer-based safety models (e.g. Llama Guard) alongside deterministic regex checks.
* **Human-in-the-Loop Feedback:** Allow employees to submit answer ratings and flagged inaccuracies directly into an automated retraining triage queue.
* **Automated Document Synchronization:** Connect directly to Google Drive, SharePoint, and Confluence APIs for scheduled policy syncing.
