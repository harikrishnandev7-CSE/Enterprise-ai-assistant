/**
 * client/src/api/api.js
 * ---------------------
 * Centralized HTTP Client for Enterprise AI Assistant.
 *
 * - Attaches Authorization Bearer token (when present in sessionStorage)
 *   and sends credentials for HttpOnly cookie support.
 * - Handles 401 (dispatches 'auth:unauthorized') and 403 safely.
 * - Only uses 127.0.0.1:8000 fallback in local development (never in production builds).
 */

export const BASE_URL = import.meta.env?.VITE_API_URL !== undefined
  ? import.meta.env.VITE_API_URL
  : ''

export const DEFAULT_TIMEOUT_MS = 15000
export const LLM_CHAT_TIMEOUT_MS = 60000

const TOKEN_STORAGE_KEY = 'enterprise_ai_token'

export function getAuthToken() {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setAuthToken(token) {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export async function request(path, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => {
    controller.abort()
  }, timeoutMs)

  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData
  const token = getAuthToken()

  const headers = {
    ...(!isFormData ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  }

  const fetchOptions = {
    ...options,
    headers,
    credentials: 'include',
    signal: controller.signal,
  }

  const primaryUrl = `${BASE_URL}${path}`

  try {
    let response
    try {
      response = await fetch(primaryUrl, fetchOptions)
    } catch (primaryErr) {
        const isDev = import.meta.env?.DEV
        if (isDev && !BASE_URL && (primaryErr.name === 'TypeError' || primaryErr.code === 'ERR_CONNECTION_REFUSED')) {
          const directUrl = `http://127.0.0.1:8000${path}`
          response = await fetch(directUrl, fetchOptions)
        } else {
          throw primaryErr
        }
      }
      clearTimeout(timeoutId)

      if (!response.ok) {
        if (response.status === 401 && !path.startsWith('/api/auth/login')) {
          setAuthToken(null)
          window.dispatchEvent(new CustomEvent('auth:unauthorized'))
        }

        let errorMessage = response.status === 403
          ? 'Permission denied: Admin privileges are required for this action.'
          : `Request failed with status ${response.status}`
        let errorCode = response.status === 401 ? 'UNAUTHORIZED' : response.status === 403 ? 'FORBIDDEN' : 'INTERNAL_SERVER_ERROR'

        try {
          const errorData = await response.json()
          if (errorData?.error?.message) {
            errorMessage = errorData.error.message
            errorCode = errorData.error.code || errorCode
          } else if (errorData?.detail?.message) {
            errorMessage = errorData.detail.message
            errorCode = errorData.detail.code || errorCode
          } else if (typeof errorData?.detail === 'string') {
            errorMessage = errorData.detail
          } else if (errorData?.message) {
            errorMessage = errorData.message
          }
        } catch {
          if (response.statusText) {
            errorMessage = `Server error: ${response.statusText} (${response.status})`
          }
        }

        const err = new Error(errorMessage)
        err.status = response.status
        err.code = errorCode
        throw err
      }

      return await response.json()
    } catch (error) {
      clearTimeout(timeoutId)

      if (error.name === 'AbortError') {
        const timeoutErr = new Error('The AI service took too long to respond. Please try again.')
        timeoutErr.code = 'REQUEST_TIMEOUT'
        timeoutErr.isTimeout = true
        throw timeoutErr
      }

      if (error.name === 'TypeError' && error.message.includes('fetch')) {
        const netErr = new Error('Unable to connect to the AI service. Check whether the backend is running.')
        netErr.code = 'BACKEND_UNAVAILABLE'
        netErr.isNetworkError = true
        throw netErr
      }

      throw error
    }
  }
