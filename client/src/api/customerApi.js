/**
 * client/src/api/customerApi.js
 * ------------------------------
 * Customer Configuration & FDE Simulation API endpoints (Phase 8).
 *
 * Provides:
 * - getCustomerConfig(): Read runtime configuration (Enterprise AI Knowledge Assistant)
 * - updateCustomerConfig(config): Update live settings (Top-K, Threshold, Org Name, etc.)
 * - getCustomerScenario(): Retrieve FDE scenario metadata, requirements, and feedback
 * - getCustomerDomains(): Retrieve active knowledge domains (HR, Finance, IT)
 */

import { request } from './api'

/**
 * Fetch current active customer configuration.
 * @returns {Promise<{organization: string, assistant_name: string, domains: string[], max_input_length: number, rag_top_k: number, grounding_threshold: number, allow_unknown_answers: boolean, show_sources: boolean}>}
 */
export async function getCustomerConfig() {
  return request('/api/customer/config')
}

/**
 * Update customer configuration without editing source code.
 * @param {object} updatedConfig - Partial or full configuration fields
 * @returns {Promise<{success: boolean, message: string, config: object}>}
 */
export async function updateCustomerConfig(updatedConfig) {
  return request('/api/customer/config', {
    method: 'PUT',
    body: JSON.stringify(updatedConfig),
  })
}

/**
 * Fetch full FDE implementation scenario including requirements, controls, and feedback.
 * @returns {Promise<object>}
 */
export async function getCustomerScenario() {
  return request('/api/customer/scenario')
}

/**
 * List configured customer knowledge domains.
 * @returns {Promise<{organization: string, domains: string[]}>}
 */
export async function getCustomerDomains() {
  return request('/api/customer/domains')
}
