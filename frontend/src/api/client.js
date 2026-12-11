import { reactive } from 'vue'

export const authState = reactive({
  user: null,
  accessToken: '',
  initialized: false,
})

let refreshPromise = null

export class ApiError extends Error {
  constructor(status, code, detail, data = null) {
    super(detail || `请求失败 (${status})`)
    this.status = status
    this.code = code || 'HTTP_ERROR'
    this.detail = detail || this.message
    this.data = data
  }
}

export function setAuthSession(accessToken, user) {
  authState.accessToken = accessToken || ''
  authState.user = user || null
  authState.initialized = true
}

export function clearAuthSession() {
  authState.accessToken = ''
  authState.user = null
  authState.initialized = true
}

export async function silentRefresh() {
  if (refreshPromise) return refreshPromise
  refreshPromise = (async () => {
    try {
      const resp = await fetch('/api/v1/auth/refresh', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
        },
      })
      if (!resp.ok) {
        clearAuthSession()
        return false
      }
      const data = await resp.json()
      setAuthSession(data.access_token, data.user)
      return true
    } catch {
      clearAuthSession()
      return false
    } finally {
      refreshPromise = null
    }
  })()
  return refreshPromise
}

export async function apiRequest(path, options = {}, { retryOn401 = true } = {}) {
  const headers = new Headers(options.headers || {})
  headers.set('X-Requested-With', 'XMLHttpRequest')

  if (authState.accessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${authState.accessToken}`)
  }

  let body = options.body
  if (body && !(body instanceof FormData) && typeof body === 'object') {
    if (!headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    body = JSON.stringify(body)
  }

  const resp = await fetch(path, {
    ...options,
    body,
    headers,
    credentials: 'same-origin',
  })

  if (resp.status === 401 && retryOn401 && !path.startsWith('/api/v1/auth/login') && !path.startsWith('/api/v1/auth/refresh')) {
    const refreshed = await silentRefresh()
    if (refreshed) {
      return apiRequest(path, options, { retryOn401: false })
    }
    if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
      window.location.href = '/login'
    }
  }

  if (options.rawResponse) {
    if (!resp.ok) {
      let errData = {}
      try {
        errData = await resp.json()
      } catch {
        errData = {}
      }
      throw new ApiError(resp.status, errData.code, errData.detail || resp.statusText, errData)
    }
    return resp
  }

  const contentType = resp.headers.get('content-type') || ''
  let data = null
  if (contentType.includes('application/json')) {
    data = await resp.json()
  } else {
    data = await resp.text()
  }

  if (!resp.ok) {
    const code = data && typeof data === 'object' ? data.code : 'HTTP_ERROR'
    const detail = data && typeof data === 'object' ? (data.detail || JSON.stringify(data)) : String(data || resp.statusText)
    throw new ApiError(resp.status, code, detail, data)
  }
  return data
}

export async function apiDownload(path, fallbackFilename) {
  const resp = await apiRequest(path, { method: 'GET', rawResponse: true })
  const blob = await resp.blob()
  const disposition = resp.headers.get('content-disposition') || ''
  let filename = fallbackFilename
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  const plainMatch = disposition.match(/filename="?([^";]+)"?/i)
  if (utf8Match) {
    filename = decodeURIComponent(utf8Match[1])
  } else if (plainMatch) {
    filename = plainMatch[1]
  }

  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
