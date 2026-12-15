import React, { useState, useEffect } from 'react'
import { getCustomerConfig, updateCustomerConfig } from '../../services/api'

export default function CustomerConfiguration({ onConfigUpdated }) {
  const [config, setConfig] = useState({
    organization: 'Acme Corporation',
    assistant_name: 'Acme Knowledge Assistant',
    domains: ['HR', 'Finance', 'IT'],
    max_input_length: 2000,
    rag_top_k: 3,
    grounding_threshold: 0.42,
    allow_unknown_answers: true,
    show_sources: true,
  })

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [statusMessage, setStatusMessage] = useState(null)
  const [errorMessage, setErrorMessage] = useState(null)

  useEffect(() => {
    loadConfig()
  }, [])

  const loadConfig = async () => {
    try {
      setLoading(true)
      const data = await getCustomerConfig()
      setConfig(data)
    } catch (err) {
      console.warn('Failed to load customer config:', err)
      setErrorMessage('Could not load active customer configuration.')
    } finally {
      setLoading(false)
    }
  }

  const handleSave = async (e) => {
    if (e) e.preventDefault()
    setSaving(true)
    setStatusMessage(null)
    setErrorMessage(null)

    try {
      const updated = await updateCustomerConfig({
        organization: config.organization.trim(),
        assistant_name: config.assistant_name.trim(),
        max_input_length: Number(config.max_input_length),
        rag_top_k: Number(config.rag_top_k),
        grounding_threshold: Number(config.grounding_threshold),
        allow_unknown_answers: Boolean(config.allow_unknown_answers),
        show_sources: Boolean(config.show_sources),
      })
      setConfig(updated)
      setStatusMessage('Customer configuration successfully saved and applied to live backend!')
      if (onConfigUpdated) onConfigUpdated(updated)
      setTimeout(() => setStatusMessage(null), 4000)
    } catch (err) {
      setErrorMessage(err.message || 'Failed to save configuration.')
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    const defaults = {
      organization: 'Acme Corporation',
      assistant_name: 'Acme Knowledge Assistant',
      domains: ['HR', 'Finance', 'IT'],
      max_input_length: 2000,
      rag_top_k: 3,
      grounding_threshold: 0.42,
      allow_unknown_answers: true,
      show_sources: true,
    }
    setConfig(defaults)
    try {
      setSaving(true)
      const updated = await updateCustomerConfig(defaults)
      setConfig(updated)
      setStatusMessage('Configuration reset to default customer baseline.')
      if (onConfigUpdated) onConfigUpdated(updated)
      setTimeout(() => setStatusMessage(null), 3000)
    } catch (err) {
      setErrorMessage(err.message || 'Failed to reset.')
    } finally {
      setSaving(false)
    }
  }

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
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '20px' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontSize: '18px' }}>⚙️</span>
            <h2 style={{ margin: 0, fontSize: '17px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
              Customer Configuration Engine
            </h2>
            <span
              style={{
                fontSize: '10px',
                fontWeight: 700,
                padding: '2px 8px',
                borderRadius: '9999px',
                background: 'rgba(16, 185, 129, 0.15)',
                color: '#10b981',
                border: '1px solid rgba(16, 185, 129, 0.3)',
              }}
            >
              LIVE PERSISTENCE
            </span>
          </div>
          <p style={{ margin: '4px 0 0', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
            Configure customer-specific branding, RAG hyperparameters, and guardrail policies without code changes.
          </p>
        </div>

        <button
          type="button"
          onClick={handleReset}
          disabled={saving || loading}
          style={{
            background: 'transparent',
            border: '1px solid var(--color-border)',
            borderRadius: '6px',
            color: 'var(--color-text-muted)',
            fontSize: '12px',
            padding: '6px 12px',
            cursor: 'pointer',
          }}
        >
          Reset Baseline
        </button>
      </div>

      {statusMessage && (
        <div
          style={{
            background: 'rgba(16, 185, 129, 0.12)',
            border: '1px solid rgba(16, 185, 129, 0.3)',
            borderRadius: '6px',
            padding: '10px 14px',
            fontSize: '12px',
            color: '#10b981',
            marginBottom: '16px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <span>✓</span>
          <span>{statusMessage}</span>
        </div>
      )}

      {errorMessage && (
        <div
          style={{
            background: 'rgba(239, 68, 68, 0.12)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            borderRadius: '6px',
            padding: '10px 14px',
            fontSize: '12px',
            color: '#f87171',
            marginBottom: '16px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <span>⚠️</span>
          <span>{errorMessage}</span>
        </div>
      )}

      <form onSubmit={handleSave}>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
            gap: '18px',
            marginBottom: '20px',
          }}
        >
          {/* Organization Name */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Organization Name
            </label>
            <input
              type="text"
              id="cfg-organization"
              value={config.organization}
              onChange={(e) => setConfig({ ...config, organization: e.target.value })}
              required
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
              }}
            />
          </div>

          {/* Assistant Name */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Assistant Brand Name
            </label>
            <input
              type="text"
              id="cfg-assistant-name"
              value={config.assistant_name}
              onChange={(e) => setConfig({ ...config, assistant_name: e.target.value })}
              required
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
              }}
            />
          </div>

          {/* Maximum Input Length */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Maximum Input Length (chars)
            </label>
            <input
              type="number"
              id="cfg-max-input-length"
              value={config.max_input_length}
              onChange={(e) => setConfig({ ...config, max_input_length: Number(e.target.value) })}
              min={100}
              max={10000}
              step={100}
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
              }}
            />
          </div>

          {/* RAG Top K */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              RAG Top-K Chunks
            </label>
            <select
              id="cfg-rag-top-k"
              value={config.rag_top_k}
              onChange={(e) => setConfig({ ...config, rag_top_k: Number(e.target.value) })}
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
                cursor: 'pointer',
              }}
            >
              <option value={1}>1 Chunk (Ultra concentrated)</option>
              <option value={2}>2 Chunks</option>
              <option value={3}>3 Chunks (Acme Default)</option>
              <option value={5}>5 Chunks (Comprehensive)</option>
              <option value={8}>8 Chunks (High coverage)</option>
            </select>
          </div>

          {/* Grounding Threshold */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <label style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)' }}>
                Grounding Threshold Cutoff
              </label>
              <span style={{ fontSize: '12px', fontWeight: 700, color: 'var(--color-brand)' }}>
                {Number(config.grounding_threshold).toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              id="cfg-grounding-threshold"
              value={config.grounding_threshold}
              onChange={(e) => setConfig({ ...config, grounding_threshold: parseFloat(e.target.value) })}
              min={0.10}
              max={0.80}
              step={0.01}
              disabled={loading || saving}
              style={{
                width: '100%',
                cursor: 'pointer',
                accentColor: 'var(--color-brand)',
              }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
              <span>0.10 (Permissive)</span>
              <span>0.42 (Tuned Optimal)</span>
              <span>0.80 (Strict)</span>
            </div>
          </div>

          {/* Allow Unknown Answers */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Allow Unknown Answers
            </label>
            <select
              id="cfg-allow-unknown"
              value={config.allow_unknown_answers ? 'yes' : 'no'}
              onChange={(e) => setConfig({ ...config, allow_unknown_answers: e.target.value === 'yes' })}
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
                cursor: 'pointer',
              }}
            >
              <option value="yes">Yes (Polite refusal on insufficient evidence)</option>
              <option value="no">No (Strict failfast)</option>
            </select>
          </div>

          {/* Show Sources */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Show Sources & Provenance
            </label>
            <select
              id="cfg-show-sources"
              value={config.show_sources ? 'yes' : 'no'}
              onChange={(e) => setConfig({ ...config, show_sources: e.target.value === 'yes' })}
              disabled={loading || saving}
              style={{
                width: '100%',
                padding: '10px 12px',
                background: 'var(--color-bg-base)',
                border: '1px solid var(--color-border)',
                borderRadius: '6px',
                color: 'var(--color-text-primary)',
                fontSize: '13px',
                boxSizing: 'border-box',
                cursor: 'pointer',
              }}
            >
              <option value="yes">Yes (Display citation tags and chunk evidence)</option>
              <option value="no">No (Hide citations in client views)</option>
            </select>
          </div>

          {/* Active Knowledge Domains */}
          <div>
            <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              Active Knowledge Domains
            </label>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', paddingTop: '6px' }}>
              {(config.domains || ['HR', 'Finance', 'IT']).map((d) => (
                <span
                  key={d}
                  style={{
                    fontSize: '12px',
                    fontWeight: 600,
                    padding: '4px 10px',
                    borderRadius: '6px',
                    background:
                      d === 'HR'
                        ? 'rgba(16, 185, 129, 0.15)'
                        : d === 'Finance'
                        ? 'rgba(245, 158, 11, 0.15)'
                        : 'rgba(59, 130, 246, 0.15)',
                    color:
                      d === 'HR' ? '#10b981' : d === 'Finance' ? '#f59e0b' : '#60a5fa',
                    border: `1px solid ${
                      d === 'HR'
                        ? 'rgba(16, 185, 129, 0.3)'
                        : d === 'Finance'
                        ? 'rgba(245, 158, 11, 0.3)'
                        : 'rgba(59, 130, 246, 0.3)'
                    }`,
                  }}
                >
                  📁 {d}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Submit Bar */}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
          <button
            type="submit"
            id="cfg-save-btn"
            disabled={saving || loading}
            style={{
              padding: '10px 24px',
              background: saving ? 'rgba(99, 102, 241, 0.5)' : 'var(--color-brand)',
              color: '#fff',
              border: 'none',
              borderRadius: '6px',
              fontSize: '13px',
              fontWeight: 600,
              cursor: saving ? 'not-allowed' : 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'background 0.2s',
            }}
          >
            {saving ? 'Applying Configuration...' : 'Apply Customer Configuration ➔'}
          </button>
        </div>
      </form>
    </div>
  )
}
