import {request} from './http.js'

export const inquiryApi = {
  list: ({query = '', status = '', cursor = '', limit = ''} = {}) => {
    const params = new URLSearchParams()
    if (query) params.set('q', query)
    if (status) params.set('workflow_status', status)
    if (cursor) params.set('cursor', cursor)
    if (limit) params.set('limit', limit)
    return request(`/inquiries${params.size ? `?${params}` : ''}`)
  },
  get: id => request(`/inquiries/${id}`),
  create: payload => request('/inquiries', {method: 'POST', body: JSON.stringify(payload)}),
  // 字段级人工编辑：必须带 If-Match，否则后端返回 428。
  update: (id, revision, payload) => request(`/inquiries/${id}`, {
    method: 'PATCH',
    headers: {'If-Match': String(revision)},
    body: JSON.stringify(payload),
  }),
  snapshot: id => request(`/inquiries/${id}/snapshot`),
  importFiles: files => {
    const form = new FormData()
    files.forEach(file => form.append('files', file))
    return request('/inquiries/import', {method: 'POST', body: form})
  },
  uploadLimits: () => request('/inquiries/upload-limits'),
  files: id => request(`/inquiries/${id}/files`),
  failedFiles: () => request('/inquiries/failed-files'),
  reparseFile: fileId => request(`/inquiry-files/${fileId}/reparse`, {method: 'POST'}),
  extract: id => request(`/inquiries/${id}/extract`, {method: 'POST'}),
  latestExtraction: id => request(`/inquiries/${id}/extractions/latest`),
  extractionHistory: id => request(`/inquiries/${id}/extractions`),
  extraction: (inquiryId, extractionId) => request(`/inquiries/${inquiryId}/extractions/${extractionId}`),
}
