import {request} from './http.js'

export const actionApi = {
  list: inquiryId => request(`/inquiries/${inquiryId}/actions`),
  get: actionId => request(`/actions/${actionId}`),
  create: (inquiryId, payload) =>
    request(`/inquiries/${inquiryId}/actions`, {method: 'POST', body: JSON.stringify(payload)}),
  // 行动状态迁移必须带 If-Match，否则后端返回 428。
  update: (actionId, revision, payload) =>
    request(`/actions/${actionId}`, {
      method: 'PATCH',
      headers: {'If-Match': String(revision)},
      body: JSON.stringify(payload),
    }),
}
