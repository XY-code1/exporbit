import {request} from './http.js'

export const productApi = {
  list: () => request('/products'),
  create: payload => request('/products', {method: 'POST', body: JSON.stringify(payload)}),
  listMatches: inquiryId => request(`/inquiries/${inquiryId}/product-matches`),
  addMatch: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/product-matches`, {method: 'POST', body: JSON.stringify(payload)}),
  updateMatch: (inquiryId, matchId, payload, revision) =>
    request(`/inquiries/${inquiryId}/product-matches/${matchId}`, {
      method: 'PATCH',
      headers: {'If-Match': String(revision)},
      body: JSON.stringify(payload),
    }),
  deleteMatch: (inquiryId, matchId) =>
    request(`/inquiries/${inquiryId}/product-matches/${matchId}`, {method: 'DELETE'}),
}
