/**
 * client/src/api/ragApi.js
 * ------------------------
 * RAG Semantic Retrieval & Vector Store statistics endpoints.
 */

import { request } from './api'

/**
 * Search the knowledge base for chunks semantically relevant to a query.
 *
 * @param {string} query - Natural language search phrase
 * @param {number} topK - Number of top chunks to retrieve
 * @param {number} threshold - Minimum cosine similarity score required
 * @param {string|null} domain - Optional customer domain filter (HR, Finance, IT)
 * @returns {Promise<object>}
 */
  export async function searchKnowledgeBase(query, topK = 3, threshold = 0.42, domain = null) {
    const payload = {
      query: (query || '').trim(),
      top_k: Number(topK),
      threshold: Number(threshold),
    }
    if (domain && domain.toLowerCase() !== 'all') {
      payload.domain = domain
    }

    return request('/rag/search', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  }

  /**
   * Get RAG vector database & embedding model metadata.
   * @returns {Promise<object>}
   */
  export async function getRagStats() {
    return request('/rag/stats')
  }
