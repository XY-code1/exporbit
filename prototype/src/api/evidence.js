import {request} from './http.js'

export const evidenceApi = {
  providers: () => request('/providers'),
  list: inquiryId => request(`/inquiries/${inquiryId}/evidence`),
  captureManual: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/evidence`, {
      method: 'POST',
      body: JSON.stringify({kind: 'MANUAL', ...payload}),
    }),
  captureProvider: (inquiryId, {provider_code, query}) =>
    request(`/inquiries/${inquiryId}/evidence`, {
      method: 'POST',
      body: JSON.stringify({kind: 'PROVIDER', provider_code, query}),
    }),
  detail: evidenceId => request(`/evidence/${evidenceId}`),
  insights: inquiryId => request(`/inquiries/${inquiryId}/insights`),
  createInsight: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/insights`, {method: 'POST', body: JSON.stringify(payload)}),
  provenance: insightId => request(`/insights/${insightId}/provenance`),
}
