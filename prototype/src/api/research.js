import {request} from './http.js'

/**
 * 知识研究 API。
 *
 * 研究返回的是 discovery candidate，不是证据；只有 decide 之后才进入证据链。
 */
export const researchApi = {
  questions: inquiryId => request(`/inquiries/${inquiryId}/business-questions`),
  addQuestion: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/business-questions`, {method: 'POST', body: JSON.stringify(payload)}),
  updateQuestion: (inquiryId, questionId, revision, payload) =>
    request(`/inquiries/${inquiryId}/business-questions/${questionId}`, {
      method: 'PATCH',
      headers: {'If-Match': String(revision)},
      body: JSON.stringify(payload),
    }),
  deleteQuestion: (inquiryId, questionId) =>
    request(`/inquiries/${inquiryId}/business-questions/${questionId}`, {method: 'DELETE'}),

  runResearch: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/research-runs`, {method: 'POST', body: JSON.stringify(payload)}),
  runs: inquiryId => request(`/inquiries/${inquiryId}/research-runs`),

  candidates: (inquiryId, state = '') =>
    request(`/inquiries/${inquiryId}/discovery-candidates${state ? `?state=${state}` : ''}`),
  decide: (inquiryId, candidateId, payload) =>
    request(`/inquiries/${inquiryId}/discovery-candidates/${candidateId}/decision`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
