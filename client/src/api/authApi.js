/**
 * client/src/api/authApi.js
 * -------------------------
 * Phase 3 Authentication & Session API endpoints.
 */

import { request, setAuthToken } from './api'

export async function getAuthStatus() {
  return request('/api/auth/status')
}

export async function loginUser(username, password) {
  const data = await request('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
  if (data?.access_token) {
    setAuthToken(data.access_token)
  }
  return data
}

export async function logoutUser() {
  try {
    await request('/api/auth/logout', { method: 'POST' })
  } finally {
    setAuthToken(null)
  }
}

export async function getCurrentUser() {
  return request('/api/auth/me')
}
