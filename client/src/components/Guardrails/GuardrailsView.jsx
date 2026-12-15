/**
 * GuardrailsView.jsx
 * ------------------
 * Phase 2 Guardrails & AI Safety Control Center.
 *
 * Fetches real-time configuration and telemetry from:
 *  - GET /chat/status (via getChatStatus)
 *  - GET /analytics   (via getAnalytics)
 */

import { useState, useEffect } from 'react'
import { getChatStatus } from '../../api/chatApi'
import { getAnalytics } from '../../api/systemApi'

function GuardrailsView() {
  const [statusData, setStatusData] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadGuardrailState = async () => {
    try {
      setLoading(true)
      setError(null)
      const [statusRes, analyticsRes] = await Promise.all([
        getChatStatus(),
        getAnalytics(),
      ])
      setStatusData(statusRes)
      setAnalytics(analyticsRes)
    } catch (err) {
      setError(err.message || 'Unable to load guardrail status from backend.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadGuardrailState()
  }, [])

  const guardrails = statusData?.guardrails || {}
  const reqs = analytics?.requests || {}

  const securityControls = [
    {
      name: 'Input Guardrail',
      status: statusData ? 'active' : 'unknown',
      detail: `Unicode normalization, ${guardrails.injection_patterns_count ?? '—'} injection rules, paraphrase heuristics, max ${guardrails.max_input_length ?? '—'} chars.`,
      accent: '#38bdf8',
    },
    {
      name: 'Document Security',
      status: guardrails.document_security_scanner || (statusData ? 'active' : 'unknown'),
      detail: 'Indirect prompt-injection scanner (CLEAN / FLAGGED / REVIEW_REQUIRED / BLOCKED) with untrusted <evidence> isolation.',
      accent: '#818cf8',
    },
    {
      name: 'Grounding Verification',
      status: guardrails.grounding_verifier || (statusData ? 'active' : 'unknown'),
      detail: `Hybrid RAG cutoff (${guardrails.rag_relevance_threshold ?? '—'}) + claim-level numeric, contradiction, and support checks.`,
      accent: '#10b981',
    },
    {
      name: 'Citation Verification',
      status: guardrails.citation_verifier || (statusData ? 'active' : 'unknown'),
      detail: 'Validates chunk_id, document_id, page number, and topical relevance against retrieved context.',
      accent: '#a78bfa',
    },
    {
      name: 'PII Protection',
      status: guardrails.pii_protection || (statusData ? 'active' : 'unknown'),
      detail: 'Detects and redacts emails, phones, gov IDs, cards, and account identifiers in responses and analytics logs.',
      accent: '#f59e0b',
    },
  ]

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
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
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
              Guardrails &amp; AI Safety Control Center
            </h1>
            <span
              style={{
                fontSize: 10,
                fontWeight: 700,
                color: guardrails.fail_closed ? '#10b981' : '#f59e0b',
                background: guardrails.fail_closed ? 'rgba(16, 185, 129, 0.15)' : 'rgba(245, 158, 11, 0.15)',
                padding: '3px 8px',
                borderRadius: 4,
                border: `1px solid ${guardrails.fail_closed ? 'rgba(16, 185, 129, 0.3)' : 'rgba(245, 158, 11, 0.3)'}`,
                textTransform: 'uppercase',
                letterSpacing: '0.05em',
              }}
            >
              {guardrails.fail_closed ? 'Fail-Closed Active' : 'Phase 2 Guardrails'}
            </span>
          </div>
          <p style={{ fontSize: 13, color: 'var(--color-text-muted)', margin: 0, lineHeight: 1.5 }}>
            Defense-in-depth security perimeter across input validation, document trust, claim grounding, citation integrity, and PII protection.
          </p>
        </div>

        <button
          type="button"
          onClick={loadGuardrailState}
          disabled={loading}
          style={{
            background: 'var(--color-bg-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 6,
            padding: '8px 14px',
            color: 'var(--color-text-secondary)',
            fontSize: 12,
            fontWeight: 600,
            cursor: loading ? 'not-allowed' : 'pointer',
          }}
        >
          {loading ? 'Refreshing...' : 'Refresh Status'}
        </button>
      </div>

      {error && (
        <div
          style={{
            padding: '12px 16px',
            background: 'rgba(239, 68, 68, 0.1)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            borderRadius: 8,
            color: '#f87171',
            fontSize: 13,
          }}
        >
          {error}
        </div>
      )}

      {/* ── Defense-in-Depth Control Cards ── */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: 16,
        }}
      >
        {securityControls.map((ctrl) => (
          <div
            key={ctrl.name}
            style={{
              background: 'var(--color-bg-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 8,
              padding: '16px 18px',
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--color-text-primary)' }}>
                {ctrl.name}
              </span>
              <span
                style={{
                  fontSize: 10,
                  fontWeight: 700,
                  textTransform: 'uppercase',
                  color: ctrl.status === 'active' ? '#10b981' : 'var(--color-text-muted)',
                }}
              >
                {ctrl.status}
              </span>
            </div>
            <p style={{ fontSize: 12, color: 'var(--color-text-secondary)', margin: 0, lineHeight: 1.5 }}>
              {ctrl.detail}
            </p>
            <div style={{ height: 2, borderRadius: 2, background: ctrl.accent, opacity: 0.5, marginTop: 'auto' }} />
          </div>
        ))}
      </div>

      {/* ── Live Security Telemetry (From /analytics) ── */}
      <div
        style={{
          background: 'var(--color-bg-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 8,
          padding: '16px 20px',
        }}
      >
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: 12 }}>
          Live Security &amp; Verification Telemetry
        </div>
        {loading && !analytics ? (
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>Loading backend telemetry...</div>
        ) : analytics ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Total Requests</div>
              <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--color-text-primary)', marginTop: 2 }}>{reqs.total_questions ?? 0}</div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Input Blocked</div>
              <div style={{ fontSize: 18, fontWeight: 700, color: '#ef4444', marginTop: 2 }}>{reqs.blocked_input_count ?? 0}</div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Output Blocked</div>
              <div style={{ fontSize: 18, fontWeight: 700, color: '#f97316', marginTop: 2 }}>{reqs.blocked_output_count ?? 0}</div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Insufficient Evidence</div>
              <div style={{ fontSize: 18, fontWeight: 700, color: '#f59e0b', marginTop: 2 }}>{reqs.insufficient_evidence ?? 0}</div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Verifier Failures</div>
              <div style={{ fontSize: 18, fontWeight: 700, color: '#a78bfa', marginTop: 2 }}>{reqs.guardrail_error_count ?? 0}</div>
            </div>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>No telemetry available yet.</div>
        )}
      </div>

      {/* ── Live Configuration (From /chat/status) ── */}
      <div
        style={{
          background: 'var(--color-bg-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 8,
          padding: '16px 20px',
        }}
      >
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: 12 }}>
          Live Backend Guardrail Configuration
        </div>
        {statusData ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Max Input Length</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--color-text-primary)', marginTop: 2 }}>
                {guardrails.max_input_length} chars
              </div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Injection Patterns</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#38bdf8', marginTop: 2 }}>
                {guardrails.injection_patterns_count} Regex Rules
              </div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>RAG Relevance Threshold</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#818cf8', marginTop: 2 }}>
                {guardrails.rag_relevance_threshold}
              </div>
            </div>
            <div style={{ background: 'var(--color-bg-elevated)', padding: '10px 14px', borderRadius: 6 }}>
              <div style={{ fontSize: 10, color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Output Leakage Checks</div>
              <div style={{ fontSize: 14, fontWeight: 600, color: '#a78bfa', marginTop: 2 }}>
                {guardrails.system_disclosure_patterns_count} Patterns
              </div>
            </div>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
            {loading ? 'Connecting to /chat/status...' : 'Backend status unavailable.'}
          </div>
        )}
      </div>
    </div>
  )
}

export default GuardrailsView
