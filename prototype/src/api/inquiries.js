import {request} from './http.js'

export const inquiryApi = {
  list: ({query = '', status = ''} = {}) => {
    const params = new URLSearchParams()
    if (query) params.set('q', query)
    if (status) params.set('workflow_status', status)
    return request(`/inquiries${params.size ? `?${params}` : ''}`)
  },
  get: id => request(`/inquiries/${id}`),
  create: payload => request('/inquiries', {method: 'POST', body: JSON.stringify(payload)}),
  update: (id, payload, revision) =>
    request(`/inquiries/${id}`, {
      method: 'PATCH',
      headers: {'If-Match': String(revision)},
      body: JSON.stringify(payload),
    }),
  importFiles: files => {
    const form = new FormData()
    files.forEach(file => form.append('files', file))
    return request('/inquiries/import', {method: 'POST', body: form})
  },
  files: id => request(`/inquiries/${id}/files`),
  extract: id => request(`/inquiries/${id}/extract`, {method: 'POST'}),
  latestExtraction: id => request(`/inquiries/${id}/extractions/latest`),
  extractionHistory: id => request(`/inquiries/${id}/extractions`),
  extraction: (inquiryId, extractionId) => request(`/inquiries/${inquiryId}/extractions/${extractionId}`),
}
