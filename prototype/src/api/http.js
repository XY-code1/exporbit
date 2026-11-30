const API_BASE = import.meta.env?.VITE_API_BASE_URL || 'http://localhost:8010/api/v1'

export {API_BASE}

/**
 * 结构化的请求错误：保留 HTTP 状态码与后端 error.details。
 * 409 冲突的处理需要区分"revision 过期"与其他冲突，仅凭 message 字符串
 * 无法可靠判断。
 */
export class ApiError extends Error {
  constructor(message, {status, code, details} = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status ?? 0
    this.code = code ?? ''
    this.details = details ?? {}
  }

  get isRevisionConflict() {
    return this.status === 409 && this.code === 'REVISION_CONFLICT'
  }
}

export async function request(path, options = {}) {
  let response
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {...(isFormData ? {} : {'Content-Type': 'application/json'}), ...(options.headers || {})},
    })
  } catch {
    throw new ApiError('无法连接服务器，请检查网络后重试。')
  }
  if (response.status === 204) return null
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new ApiError(body?.error?.message || `请求失败（${response.status}）`, {
      status: response.status,
      code: body?.error?.code,
      details: body?.error?.details,
    })
  }
  return body
}
