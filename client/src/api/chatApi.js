/**
 * client/src/api/chatApi.js
 * -------------------------
 * Chat and Guardrail API endpoints.
 */

import { request, LLM_CHAT_TIMEOUT_MS } from './api'

/**
 * Send user question through the 5-layer RAG & Guardrail pipeline.
 *
 * @param {string} message - User question or test injection payload
 * @param {number|null} topK - Optional number of top chunks to retrieve
 * @param {number|null} threshold - Cosine similarity cutoff
 * @param {string|null} domain - Optional knowledge domain filter (HR, Finance, IT)
 * @returns {Promise<object>}
 */
export async function sendChatMessage(message, topK = null, threshold = null, domain = null) {
  const payload = {
    message: message !== undefined && message !== null ? message : '',
  }
  if (topK !== null && topK !== undefined) {
    payload.top_k = Number(topK)
  }
  if (threshold !== null && threshold !== undefined) {
    payload.threshold = Number(threshold)
  }
  if (domain && domain.toLowerCase() !== 'all') {
    payload.domain = domain
  }

  return request('/chat', {
    method: 'POST',
    body: JSON.stringify(payload),
  }, LLM_CHAT_TIMEOUT_MS)
}

/**
 * Get Chat & Guardrail pipeline configuration status.
 * @returns {Promise<object>}
 */
export async function getChatStatus() {
  return request('/chat/status')
}
