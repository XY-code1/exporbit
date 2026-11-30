import {request} from './http.js'

export const communicationApi = {
  list: inquiryId => request(`/inquiries/${inquiryId}/communications`),
  ensure: (inquiryId, purpose = '澄清需求并推进报价') =>
    request(`/inquiries/${inquiryId}/communications`, {method: 'POST', body: JSON.stringify({purpose})}),
  get: communicationId => request(`/communications/${communicationId}`),
  generate: (communicationId, payload) =>
    request(`/communications/${communicationId}/generate`, {method: 'POST', body: JSON.stringify(payload)}),
  versions: communicationId => request(`/communications/${communicationId}/versions`),
  saveVersion: (communicationId, payload) =>
    request(`/communications/${communicationId}/versions`, {method: 'POST', body: JSON.stringify(payload)}),
  restoreVersion: (communicationId, versionId) =>
    request(`/communications/${communicationId}/versions/${versionId}/restore`, {method: 'POST'}),
  confirm: (communicationId, revision) =>
    request(`/communications/${communicationId}/confirm`, {
      method: 'POST',
      headers: {'If-Match': String(revision)},
    }),
  revoke: (communicationId, revision) =>
    request(`/communications/${communicationId}/revoke`, {
      method: 'POST',
      headers: {'If-Match': String(revision)},
    }),
}
