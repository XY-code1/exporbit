import {request} from './http.js'

export const customerApi = {
  profile: inquiryId => request(`/inquiries/${inquiryId}/customer-profile`),
  investigate: inquiryId => request(`/inquiries/${inquiryId}/customer-profile/investigate`, {method: 'POST'}),
  // 人工修正必须带 If-Match，否则后端返回 428
  update: (inquiryId, revision, payload) => request(`/inquiries/${inquiryId}/customer-profile`, {
    method: 'PATCH',
    headers: {'If-Match': String(revision)},
    body: JSON.stringify(payload),
  }),
  addSignal: (inquiryId, payload) => request(`/inquiries/${inquiryId}/customer-profile/risk-signals`, {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  updateSignal: (inquiryId, signalId, payload) =>
    request(`/inquiries/${inquiryId}/customer-profile/risk-signals/${signalId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
}
