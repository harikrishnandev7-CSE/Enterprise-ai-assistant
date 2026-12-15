/**
 * GuardrailsView.jsx
 * ------------------
 * Phase 5 Guardrails and AI Safety Control Center.
 *
 * Provides:
 *  1. Live 3-Layer Defense Overview (Input -> RAG Grounding -> Output)
 *  2. Real-time active configuration inspector (fetched from backend /chat/status)
 *  3. Interactive Guardrail Test Bench & Simulator for demo scenarios
 *  4. Architecture & FDE Enterprise Safety Matrix
 */

import { useState, useEffect } from 'react'
import { getChatStatus } from '../../api/chatApi'

function GuardrailsView() {
  const [config, setConfig] = useState(null)
  const [loadingConfig, setLoadingConfig] = useState(true)


  return (
    <div
      style={{
        flex: 1,
        overflowY: 'auto',
        padding: '28px 36px',
        display: 'flex',
        flexDirection: 'column',
        gap: 24,
        background: 'var(--color-bg-base)',
      }}
    >
      {/* ── Page Header ── */}
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
          <h1
            style={{
              fontSize: 22,
              fontWeight: 700,
              color: 'var(--color-text-primary)',
              letterSpacing: '-0.02em',
              margin: 0,
            }}
          >
            Guardrails & AI Safety Control Center
          </h1>
          <span
            style={{
              fontSize: 10,
              fontWeight: 700,
              color: '#10b981',
              background: 'rgba(16, 185, 129, 0.15)',
              padding: '3px 8px',
              borderRadius: 4,
              border: '1px solid rgba(16, 185, 129, 0.3)',
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
            }}
          >
            Phase 5 Active
          </span>
        </div>
        <p style={{ fontSize: 13, color: 'var(--color-text-muted)', margin: 0, lineHeight: 1.5 }}>
          Multi-layer deterministic protection perimeter surrounding the RAG retrieval and Gemini LLM pipeline.
        </p>
      </div>

      {/* ── 3-Layer Defense Architecture Banner ── */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, 1fr)',
          gap: 16,
        }}
      >
        {/* Layer 1 */}
        <div
          style={{
            background: 'var(--color-bg-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: '#38bdf8', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              Layer 1
            </span>
            <span style={{ fontSize: 10, color: '#10b981', fontWeight: 600 }}>Active</span>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)' }}>
            Input Guardrail
          </div>
          <p style={{ fontSize: 12, color: 'var(--color-text-secondary)', margin: 0, lineHeight: 1.5 }}>
            Validates emptiness, enforces max character limit (2000 chars), and catches prompt injection attacks before RAG or LLM execution.
          </p>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)', background: 'var(--color-bg-elevated)', padding: '6px 10px', borderRadius: 4 }}>
            ⚡ Execution: Pre-retrieval (0 LLM cost)
          </div>
        </div>

        {/* Layer 2 */}
        <div
          style={{
            background: 'var(--color-bg-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: '#818cf8', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              Layer 2
            </span>
            <span style={{ fontSize: 10, color: '#10b981', fontWeight: 600 }}>Active</span>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)' }}>
            RAG Grounding Guardrail
          </div>
          <p style={{ fontSize: 12, color: 'var(--color-text-secondary)', margin: 0, lineHeight: 1.5 }}>
            Inspects vector retrieval relevance scores. If best score &lt; threshold, blocks LLM call and returns safe out-of-domain refusal.
          </p>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)', background: 'var(--color-bg-elevated)', padding: '6px 10px', borderRadius: 4 }}>
            🎯 Threshold: {config?.rag_grounding_guardrail?.relevance_threshold ?? '0.35'} cosine similarity
          </div>
        </div>

        {/* Layer 3 */}
        <div
          style={{
            background: 'var(--color-bg-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
            padding: '16px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 11, fontWeight: 700, color: '#a78bfa', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              Layer 3
            </span>
            <span style={{ fontSize: 10, color: '#10b981', fontWeight: 600 }}>Active</span>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)' }}>
            Output Guardrail
          </div>
          <p style={{ fontSize: 12, color: 'var(--color-text-secondary)', margin: 0, lineHeight: 1.5 }}>
            Verifies non-empty completion, verifies source evidence attachment, and prevents accidental leakage of internal system instructions.
          </p>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)', background: 'var(--color-bg-elevated)', padding: '6px 10px', borderRadius: 4 }}>
            🛡️ Checks: Non-empty, Sources &gt; 0, Anti-leak
          </div>
        </div>
      </div>

      {/* ── Active Configuration & Live Status ── */}
      <div
        style={{
          background: 'var(--color-bg-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 8,
          padding: '16px 20px',
        }}
      >
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: 12, display: 'flex', alignItems: 'center', gap: 8 }}>
          <span>⚙️ Live Backend Guardrail Configuration</span>
          {loadingConfig && <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Fetching...</span>}
        </div>

        {config ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12 }}>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Max Input Length</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)', marginTop: 2 }}>
                {config.input_guardrail?.max_length} chars
              </div>
            </div>

            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Injection Patterns</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#38bdf8', marginTop: 2 }}>
                {config.input_guardrail?.injection_patterns_count} Regex Rules
              </div>
            </div>

            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>RAG Relevance Threshold</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#818cf8', marginTop: 2 }}>
                {config.rag_grounding_guardrail?.relevance_threshold}
              </div>
            </div>

            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Output Leakage Checks</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#a78bfa', marginTop: 2 }}>
                {config.output_guardrail?.system_disclosure_patterns_count} Patterns
              </div>
            </div>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
            Connecting to FastAPI backend at http://localhost:8000/chat/status...
          </div>
        )}
      </div>

      {/* ── FDE Engineering Insights Card ── */}
      <div
        style={{
          background: 'var(--color-bg-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 8,
          padding: '18px 22px',
          display: 'flex',
          flexDirection: 'column',
          gap: 10,
        }}
      >
        <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)' }}>
          💡 Forward Deployed Engineering (FDE) Safety Note
        </div>
        <div style={{ fontSize: 12, color: 'var(--color-text-secondary)', lineHeight: 1.6 }}>
          <strong>Customer Requirement:</strong> <em>"Ensure our enterprise AI assistant only answers from approved company documents and never executes hostile instructions."</em>
          <br />
          <strong>Engineering Architecture:</strong> We implement a deterministic 3-tier perimeter. Low-confidence retrievals (below cosine threshold) are halted immediately before invoking Google Gemini, preventing hallucinated answers and eliminating token spend on unanswerable queries. Keyword and regex filters catch common jailbreak syntax in &lt;1ms without expensive secondary model calls.
        </div>
      </div>
    </div>
  )
}

export default GuardrailsView
