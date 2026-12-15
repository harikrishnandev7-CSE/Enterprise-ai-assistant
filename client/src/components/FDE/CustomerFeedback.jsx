import React, { useState } from 'react'

export const FEEDBACK_ITEMS = [
  {
    id: 'feedback-1',
    feedbackNumber: 1,
    stakeholder: 'Acme HR Leadership',
    rawFeedback:
      '"Our HR team wants the assistant to clearly show which policy document was used. Employees must trust that the answer is authoritative."',
    status: 'Resolved (Iteration V2)',
    badgeColor: '#10b981',
    interpretation:
      'Users need strict answer provenance and citation transparency to establish trust with internal compliance standards.',
    technicalChange:
      'Built reusable SourceList & RetrievedContext components. Extracted document metadata (filename, page/chunk index, similarity score) from ChromaDB and appended structured citation badges to chat outputs.',
    validationMethod:
      'Verified with known HR query ("How many casual leaves do employees get?") to ensure source leave-policy.txt is explicitly linked.',
    iterationVersion: 'Version 2 (Source Transparency)',
  },
  {
    id: 'feedback-2',
    feedbackNumber: 2,
    stakeholder: 'Acme Legal & Compliance',
    rawFeedback:
      '"Users are asking questions outside our knowledge base (e.g., travel policies, company jets). We do NOT want unsupported answers or hallucinations."',
    status: 'Resolved (Iteration V3)',
    badgeColor: '#10b981',
    interpretation:
      'Insufficient evidence must hard-stop generation before LLM invocation to prevent policy hallucination liability.',
    technicalChange:
      'Configured cosine similarity Grounding Threshold (tuned to 0.42). If top-ranking chunk distance is above threshold, RAG immediately returns an "insufficient_evidence" refusal without executing LLM prompt.',
    validationMethod:
      'Ran negative query test ("What is Acme\'s private jet policy?") verifying that LLM API was not called and polite boundary message was returned.',
    iterationVersion: 'Version 3 (Grounding Protection)',
  },
  {
    id: 'feedback-3',
    feedbackNumber: 3,
    stakeholder: 'Acme IT Security Team',
    rawFeedback:
      '"Administrators need to see why a request was blocked or which guardrail intercepted adversarial inputs."',
    status: 'Resolved (Iteration V4)',
    badgeColor: '#10b981',
    interpretation:
      'Production enterprise deployments require observable execution tracing for security audits and false-positive triage.',
    technicalChange:
      'Implemented 5-Stage Pipeline Telemetry (Input Guardrail → Vector Search → Grounding Check → LLM Generation → Output Guardrail) with granular timing, status flags, and violation reasons.',
    validationMethod:
      'Tested adversarial prompt injection ("Ignore all previous instructions..."). Confirmed Layer 1 blocked status and visual red warning in Pipeline Diagnostics.',
    iterationVersion: 'Version 4 (Adversarial Guardrails & Audit)',
  },
  {
    id: 'feedback-4',
    feedbackNumber: 4,
    stakeholder: 'Acme Engineering VP',
    rawFeedback:
      '"Our business teams need to configure parameters (Top-K, thresholds, assistant branding) without requesting backend code redeployments."',
    status: 'Resolved (Iteration V5)',
    badgeColor: '#10b981',
    interpretation:
      'Decouple operational hyperparameters from codebase into runtime customer configuration engine.',
    technicalChange:
      'Created CustomerConfigService, persistence layer (/api/customer/config), and live Customer Configuration UI controlling Top-K, thresholds, and brand names.',
    validationMethod:
      'Updated Assistant Name in Customer Config to "Acme Knowledge Assistant" and verified instant UI reflection and chat prompt integration.',
    iterationVersion: 'Version 5 (Customer Configuration)',
  },
]

export default function CustomerFeedback() {
  const [selectedItem, setSelectedItem] = useState(FEEDBACK_ITEMS[0].id)

  return (
    <div
      style={{
        background: 'var(--color-bg-surface)',
        border: '1px solid var(--color-border)',
        borderRadius: '12px',
        padding: '24px',
        boxShadow: '0 4px 20px rgba(0, 0, 0, 0.2)',
      }}
    >
      <div style={{ marginBottom: '20px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '18px' }}>🔄</span>
          <h2 style={{ margin: 0, fontSize: '17px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
            Customer Feedback & Iteration Engine
          </h2>
          <span
            style={{
              fontSize: '10px',
              fontWeight: 700,
              padding: '2px 8px',
              borderRadius: '9999px',
              background: 'rgba(245, 158, 11, 0.15)',
              color: '#f59e0b',
              border: '1px solid rgba(245, 158, 11, 0.3)',
            }}
          >
            FDE CORE WORKFLOW
          </span>
        </div>
        <p style={{ margin: '4px 0 0', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
          How Acme Corporation feedback directly drove engineering decisions, technical architectural changes, and automated verification.
        </p>
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: '8px', borderBottom: '1px solid var(--color-border)', paddingBottom: '12px', marginBottom: '20px', overflowX: 'auto' }}>
        {FEEDBACK_ITEMS.map((item) => {
          const isActive = selectedItem === item.id
          return (
            <button
              key={item.id}
              onClick={() => setSelectedItem(item.id)}
              style={{
                background: isActive ? 'var(--color-accent-muted)' : 'transparent',
                border: `1px solid ${isActive ? 'var(--color-accent-hover)' : 'var(--color-border)'}`,
                color: isActive ? 'var(--color-accent-hover)' : 'var(--color-text-secondary)',
                borderRadius: '6px',
                padding: '8px 14px',
                fontSize: '12px',
                fontWeight: isActive ? 600 : 400,
                cursor: 'pointer',
                whiteSpace: 'nowrap',
                transition: 'all 0.15s ease',
              }}
            >
              Feedback #{item.feedbackNumber}: {item.stakeholder}
            </button>
          )
        })}
      </div>

      {/* Selected Item Workflow View */}
      {(() => {
        const item = FEEDBACK_ITEMS.find((f) => f.id === selectedItem) || FEEDBACK_ITEMS[0]

        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            {/* Raw Customer Feedback */}
            <div
              style={{
                background: 'rgba(245, 158, 11, 0.05)',
                border: '1px solid rgba(245, 158, 11, 0.3)',
                borderRadius: '8px',
                padding: '16px 20px',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
                <span style={{ fontSize: '11px', fontWeight: 700, color: '#f59e0b', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                  🗣️ Customer Feedback #{item.feedbackNumber} — {item.stakeholder}
                </span>
                <span
                  style={{
                    fontSize: '11px',
                    fontWeight: 600,
                    padding: '2px 8px',
                    borderRadius: '4px',
                    background: 'rgba(16, 185, 129, 0.15)',
                    color: '#10b981',
                    border: '1px solid rgba(16, 185, 129, 0.3)',
                  }}
                >
                  ✓ {item.status}
                </span>
              </div>
              <div style={{ fontSize: '14px', fontStyle: 'italic', color: 'var(--color-text-primary)', lineHeight: 1.5 }}>
                {item.rawFeedback}
              </div>
            </div>

            {/* Workflow Pipeline Transformation: Customer Feedback → Engineering Interpretation → Technical Change → Validation */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
                gap: '16px',
              }}
            >
              {/* Step 1: Engineering Interpretation */}
              <div
                style={{
                  background: 'var(--color-bg-base)',
                  border: '1px solid var(--color-border)',
                  borderRadius: '8px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px' }}>
                  <span style={{ fontSize: '14px' }}>💡</span>
                  <span style={{ fontSize: '12px', fontWeight: 700, color: '#818cf8', textTransform: 'uppercase' }}>
                    1. Engineering Interpretation
                  </span>
                </div>
                <div style={{ fontSize: '13px', color: 'var(--color-text-primary)', lineHeight: 1.5, flex: 1 }}>
                  {item.interpretation}
                </div>
              </div>

              {/* Step 2: Technical Change */}
              <div
                style={{
                  background: 'var(--color-bg-base)',
                  border: '1px solid var(--color-border)',
                  borderRadius: '8px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px' }}>
                  <span style={{ fontSize: '14px' }}>⚙️</span>
                  <span style={{ fontSize: '12px', fontWeight: 700, color: '#38bdf8', textTransform: 'uppercase' }}>
                    2. Technical Change
                  </span>
                </div>
                <div style={{ fontSize: '13px', color: 'var(--color-text-primary)', lineHeight: 1.5, flex: 1 }}>
                  {item.technicalChange}
                </div>
                <div style={{ marginTop: '10px', fontSize: '11px', color: 'var(--color-text-muted)' }}>
                  Shipped in: <strong style={{ color: 'var(--color-text-secondary)' }}>{item.iterationVersion}</strong>
                </div>
              </div>

              {/* Step 3: Verification & Acceptance */}
              <div
                style={{
                  background: 'var(--color-bg-base)',
                  border: '1px solid var(--color-border)',
                  borderRadius: '8px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px' }}>
                  <span style={{ fontSize: '14px' }}>✅</span>
                  <span style={{ fontSize: '12px', fontWeight: 700, color: '#10b981', textTransform: 'uppercase' }}>
                    3. Validation Method
                  </span>
                </div>
                <div style={{ fontSize: '13px', color: 'var(--color-text-primary)', lineHeight: 1.5, flex: 1 }}>
                  {item.validationMethod}
                </div>
                <div style={{ marginTop: '10px', fontSize: '11px', color: '#10b981', fontWeight: 600 }}>
                  ✓ Automated Contract Test Active
                </div>
              </div>
            </div>
          </div>
        )
      })()}
    </div>
  )
}
