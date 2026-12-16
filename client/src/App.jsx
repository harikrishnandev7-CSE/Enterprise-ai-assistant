/**
 * App.jsx
 * -------
 * The root component of the React application.
 *
 * Phase 6 updates:
 *  - DashboardView (Overview / Operational Telemetry)
 *  - Grounded AI Assistant with visible 5-stage pipeline
 *  - Knowledge Base with visual processing lifecycle
 *  - Retrieval Playground for isolated vector search tests
 *  - Guardrails & Safety Control Center
 *  - Real-time Analytics & Execution Audit Log
 */

import { useState, useEffect } from 'react'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import DashboardView from './components/Dashboard/DashboardView'
import ChatView from './components/Chat/ChatView'
import KnowledgeBaseView from './components/KnowledgeBase/KnowledgeBaseView'
import RetrievalPlayground from './components/RetrievalPlayground/RetrievalPlayground'
import GuardrailsView from './components/Guardrails/GuardrailsView'
import AnalyticsView from './components/Analytics/AnalyticsView'
import useBackendStatus from './hooks/useBackendStatus'
import { getCustomerConfig } from './services/api'
import { getAuthStatus, getCurrentUser, loginUser } from './api/authApi'
import { getAuthToken } from './api/api'

// Map each nav item to a human-readable page title shown in Header
const PAGE_TITLES = {
  overview:    'System Overview & Dashboard',
  assistant:   'AI Assistant',
  knowledge:   'Knowledge Base',
  retrieval:   'Retrieval Playground',
  guardrails:  'Guardrails & Safety Control Center',
  analytics:   'Observability & Analytics',
}

function App() {
  // Default to the overview/dashboard
  const [activeNav, setActiveNav] = useState('overview')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [authRequired, setAuthRequired] = useState(false)
  const [currentUser, setCurrentUser] = useState(null)
  const [loginUsername, setLoginUsername] = useState('')
  const [loginPassword, setLoginPassword] = useState('')
  const [loginError, setLoginError] = useState(null)
  const [loginLoading, setLoginLoading] = useState(false)
  const [customerConfig, setCustomerConfig] = useState({
    organization: 'Enterprise AI',
    assistant_name: 'Enterprise AI Knowledge Assistant',
    domains: ['HR', 'Finance', 'IT'],
    grounding_threshold: 0.42,
  })

  const normalizeBrandConfig = (cfg) => {
    if (!cfg) return cfg
    const isPlaceholderOrg = !cfg.organization || /acme/i.test(cfg.organization)
    const isPlaceholderAssistant = !cfg.assistant_name || /acme/i.test(cfg.assistant_name)
    return {
      ...cfg,
      organization: isPlaceholderOrg ? 'Enterprise AI' : cfg.organization,
      assistant_name: isPlaceholderAssistant ? 'Enterprise AI Knowledge Assistant' : cfg.assistant_name,
    }
  }

  // Check if FastAPI backend is reachable
  const connectionStatus = useBackendStatus()

  // Check auth status & load customer config
  useEffect(() => {
    const onUnauthorized = () => {
      setCurrentUser(null)
      setAuthRequired(true)
    }
    window.addEventListener('auth:unauthorized', onUnauthorized)

    async function initApp() {
      try {
        const authStatus = await getAuthStatus()
        if (authStatus?.auth_enabled) {
          if (getAuthToken()) {
            const me = await getCurrentUser()
            setCurrentUser(me?.user || null)
            setAuthRequired(false)
          } else {
            setAuthRequired(true)
          }
        }
      } catch {
        // Ignore if backend unavailable
      }
      try {
        const cfg = await getCustomerConfig()
        setCustomerConfig(normalizeBrandConfig(cfg))
      } catch (err) {
        console.warn('Could not load customer config:', err)
      }
    }
    initApp()
    return () => window.removeEventListener('auth:unauthorized', onUnauthorized)
  }, [])

  const handleLoginSubmit = async (e) => {
    e.preventDefault()
    setLoginLoading(true)
    setLoginError(null)
    try {
      const res = await loginUser(loginUsername, loginPassword)
      setCurrentUser(res?.user || null)
      setAuthRequired(false)
      setLoginPassword('')
      const cfg = await getCustomerConfig().catch(() => null)
      if (cfg) setCustomerConfig(normalizeBrandConfig(cfg))
    } catch (err) {
      setLoginError(err.message || 'Invalid credentials.')
    } finally {
      setLoginLoading(false)
    }
  }

  if (authRequired && !currentUser) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100vh', background: 'var(--color-bg-base)', padding: 20 }}>
        <form
          onSubmit={handleLoginSubmit}
          style={{
            width: '100%',
            maxWidth: 380,
            background: 'var(--color-bg-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 12,
            padding: 28,
            display: 'flex',
            flexDirection: 'column',
            gap: 14,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 32,
                height: 32,
                borderRadius: 8,
                background: 'var(--color-brand)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z" fill="#ffffff" />
              </svg>
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: 17, fontWeight: 600, color: 'var(--color-text-primary)', lineHeight: 1.2 }}>
                Enterprise AI
              </h2>
              <div style={{ fontSize: 11, color: 'var(--color-text-secondary)', letterSpacing: '0.03em' }}>
                Knowledge Assistant
              </div>
            </div>
          </div>
          <p style={{ margin: 0, fontSize: 12, color: 'var(--color-text-secondary)' }}>
            Sign in with your authorized workspace account.
          </p>
          {loginError && (
            <div style={{ padding: '8px 12px', borderRadius: 6, background: 'rgba(239,68,68,0.1)', color: '#f87171', fontSize: 12 }}>
              {loginError}
            </div>
          )}
          <input
            type="text"
            placeholder="Username"
            value={loginUsername}
            onChange={(e) => setLoginUsername(e.target.value)}
            required
            style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid var(--color-border)', background: 'var(--color-bg-base)', color: 'var(--color-text-primary)', fontSize: 13 }}
          />
          <input
            type="password"
            placeholder="Password"
            value={loginPassword}
            onChange={(e) => setLoginPassword(e.target.value)}
            required
            style={{ padding: '9px 12px', borderRadius: 6, border: '1px solid var(--color-border)', background: 'var(--color-bg-base)', color: 'var(--color-text-primary)', fontSize: 13 }}
          />
          <button
            type="submit"
            disabled={loginLoading}
            style={{ padding: '10px 14px', borderRadius: 6, border: 'none', background: 'var(--color-brand)', color: '#fff', fontWeight: 600, cursor: 'pointer', fontSize: 13 }}
          >
            {loginLoading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>
      </div>
    )
  }

  return (
    <div
      style={{
        display: 'flex',
        height: '100vh',
        background: 'var(--color-bg-base)',
        overflow: 'hidden',
        position: 'relative',
      }}
    >
      {/* Mobile Backdrop Overlay */}
      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left sidebar with real connection & KB status */}
      <Sidebar
        activeNav={activeNav}
        onNavChange={(nav) => {
          setActiveNav(nav)
          setSidebarOpen(false)
        }}
        connectionStatus={connectionStatus}
        kbReady={connectionStatus === 'connected'}
        customerConfig={customerConfig}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      {/* Right side: header + content */}
      <div
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          background: 'var(--color-bg-surface)',
          minWidth: 0,
        }}
      >
        <Header
          title={PAGE_TITLES[activeNav] || 'Enterprise AI Assistant'}
          connectionStatus={connectionStatus}
          customerConfig={customerConfig}
          onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
        />

        {/* Backend Unavailable Banner (Section 6 Requirement) */}
        {connectionStatus !== 'connected' && connectionStatus !== 'checking' && (
          <div
            id="backend-unavailable-banner"
            style={{
              background: 'rgba(239, 68, 68, 0.1)',
              borderBottom: '1px solid rgba(239, 68, 68, 0.3)',
              padding: '10px 28px',
              display: 'flex',
              alignItems: 'center',
              gap: '12px',
              color: '#f87171',
              fontSize: '12px',
              flexShrink: 0,
            }}
          >
            <span style={{ fontSize: '14px' }}>⚠️</span>
            <div>
              <strong>Backend Unavailable:</strong> Unable to connect to the AI service. Check whether the backend is running.
            </div>
          </div>
        )}

        {/* Main content area */}
        <main style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column' }}>
          {/* Phase 6: Operational Telemetry & Overview Dashboard */}
          {activeNav === 'overview' && (
            <DashboardView onNavigate={setActiveNav} />
          )}

          {/* Phase 4/5/6: Grounded AI Assistant Chat with Visible Pipeline */}
          {activeNav === 'assistant' && (
            <ChatView customerConfig={customerConfig} />
          )}

          {/* Phase 2/6: Knowledge Base with Visual Processing Lifecycle */}
          {activeNav === 'knowledge' && (
            <KnowledgeBaseView />
          )}

          {/* Phase 3: RAG Retrieval Playground */}
          {activeNav === 'retrieval' && (
            <RetrievalPlayground />
          )}

          {/* Phase 5: Guardrails and AI Safety Control Center */}
          {activeNav === 'guardrails' && (
            <GuardrailsView />
          )}

          {/* Phase 6: Real-time Analytics & Audit Log */}
          {activeNav === 'analytics' && (
            <AnalyticsView />
          )}
        </main>
      </div>
    </div>
  )
}

export default App
