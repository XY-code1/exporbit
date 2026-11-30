const API_BASE = import.meta.env?.VITE_API_BASE_URL || 'http://localhost:8010/api/v1'

export {API_BASE}

export async function request(path, options = {}) {
  let response
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {...(isFormData ? {} : {'Content-Type': 'application/json'}), ...(options.headers || {})},
    })
  } catch {
    throw new Error('无法连接服务器，请检查网络后重试。')
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = new Error(body?.error?.message || `请求失败（${response.status}）`)
    error.code = body?.error?.code
    error.status = response.status
    throw error
  }
  return body
}
