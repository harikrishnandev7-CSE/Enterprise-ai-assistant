/**
 * Header.jsx
 * ----------
 * The top bar of the application's main content area.
 *
 * It shows:
 * - The current page title
 * - The backend connection status indicator
 *
 * The connection status is REAL — it reflects an actual
 * HTTP call to the FastAPI /health endpoint (see useBackendStatus.js).
 */

function Header({ title, connectionStatus, demoMode = 'engineering', onToggleDemoMode, customerConfig, onToggleSidebar }) {
  /**
   * connectionStatus can be one of:
   *   'checking'     — waiting for the first response
   *   'connected'    — GET /health returned 200 OK
   *   'disconnected' — request failed or returned an error
   */

  const statusConfig = {
    checking: {
      dot: '○',
      label: 'Checking Backend...',
      color: 'var(--color-text-muted)',
    },
    connected: {
      dot: '●',
      label: 'Backend Connected',
      color: 'var(--color-success)',
    },
    unavailable: {
      dot: '○',
      label: 'Backend Unavailable',
      color: 'var(--color-error)',
    },
    disconnected: {
      dot: '○',
      label: 'Backend Unavailable',
      color: 'var(--color-error)',
    },
  }

  const status = statusConfig[connectionStatus] || statusConfig.unavailable

  return (
    <header
      style={{
        height: 'var(--header-height)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 28px',
        borderBottom: '1px solid var(--color-border)',
        background: 'var(--color-bg-surface)',
        flexShrink: 0,
        gap: '16px',
      }}
    >
      {/* Page title & Customer Organization branding */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
        {onToggleSidebar && (
          <button
            type="button"
            className="mobile-toggle-btn"
            onClick={onToggleSidebar}
            style={{
              background: 'transparent',
              border: '1px solid var(--color-border)',
              borderRadius: '6px',
              color: 'var(--color-text-primary)',
              fontSize: '16px',
              padding: '6px 10px',
              cursor: 'pointer',
              alignItems: 'center',
              justifyContent: 'center',
            }}
            title="Toggle menu"
          >
            ☰
          </button>
        )}
        <h1
          style={{
            fontSize: 15,
            fontWeight: 600,
            color: 'var(--color-text-primary)',
            letterSpacing: '-0.01em',
            margin: 0,
          }}
        >
          {title}
        </h1>
        {customerConfig?.organization && (
          <span
            style={{
              fontSize: '11px',
              fontWeight: 600,
              padding: '2px 8px',
              borderRadius: '4px',
              background: 'rgba(99, 102, 241, 0.1)',
              color: '#818cf8',
              border: '1px solid rgba(99, 102, 241, 0.25)',
            }}
          >
            🏢 {customerConfig.organization}
          </span>
        )}
      </div>

      {/* Middle: Role-Based View Simulation Selector (Customer Mode vs Engineering Mode) */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
        <div
          style={{
            display: 'inline-flex',
            background: 'var(--color-bg-base)',
            borderRadius: '6px',
            border: '1px solid var(--color-border)',
            padding: '2px',
            alignItems: 'center',
          }}
          title="Demo role simulation — toggles customer vs engineering visibility"
        >
          <button
            id="mode-customer-btn"
            type="button"
            onClick={() => onToggleDemoMode && onToggleDemoMode('customer')}
            style={{
              background: demoMode === 'customer' ? 'var(--color-brand)' : 'transparent',
              color: demoMode === 'customer' ? '#fff' : 'var(--color-text-muted)',
              border: 'none',
              borderRadius: '4px',
              padding: '4px 10px',
              fontSize: '11px',
              fontWeight: demoMode === 'customer' ? 600 : 400,
              cursor: 'pointer',
              transition: 'all 0.15s ease',
            }}
          >
            👤 Customer Demo
          </button>
          <button
            id="mode-engineer-btn"
            type="button"
            onClick={() => onToggleDemoMode && onToggleDemoMode('engineering')}
            style={{
              background: demoMode === 'engineering' ? 'var(--color-brand)' : 'transparent',
              color: demoMode === 'engineering' ? '#fff' : 'var(--color-text-muted)',
              border: 'none',
              borderRadius: '4px',
              padding: '4px 10px',
              fontSize: '11px',
              fontWeight: demoMode === 'engineering' ? 600 : 400,
              cursor: 'pointer',
              transition: 'all 0.15s ease',
            }}
          >
            🛠️ Engineering Mode
          </button>
        </div>
        <span
          style={{
            fontSize: '10px',
            color: 'var(--color-text-muted)',
            fontStyle: 'italic',
          }}
        >
          (Demo Role Simulation)
        </span>
      </div>

      {/* Backend connection status indicator */}
      <div
        id="connection-status"
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          fontSize: 12,
          color: 'var(--color-text-secondary)',
          flexShrink: 0,
        }}
      >
        <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Backend</span>
        <span style={{ color: 'var(--color-border)' }}>·</span>
        {/* Dot indicator — filled if connected, hollow if not */}
        <span
          style={{
            color: status.color,
            fontSize: 10,
            lineHeight: 1,
            transition: 'color 0.3s ease',
          }}
        >
          {status.dot}
        </span>
        <span
          style={{
            color: status.color,
            fontWeight: 500,
            transition: 'color 0.3s ease',
          }}
        >
          {status.label}
        </span>
      </div>
    </header>
  )
}

export default Header
