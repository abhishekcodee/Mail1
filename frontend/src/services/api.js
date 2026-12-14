// Thin fetch wrapper for the Flask API. The JWT is sent in the Authorization header,
// so no cookies are involved and CSRF does not apply.
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const TOKEN_KEY = 'sendwise.token'

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  constructor(message, status, details) {
    super(message)
    this.status = status
    this.details = details
  }
}

const slowListeners = new Set()
export const onSlowRequest = (fn) => { slowListeners.add(fn); return () => slowListeners.delete(fn) }
let inflightSlow = 0
const setSlow = (delta) => { inflightSlow += delta; slowListeners.forEach((fn) => fn(inflightSlow > 0)) }

async function request(path, { method = 'GET', body, form, raw = false, timeout = 90000 } = {}) {
  const headers = {}
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeout)
  // A free Render instance can take ~1 minute to wake up: tell the UI when a request is slow.
  let slow = false
  const slowTimer = setTimeout(() => { slow = true; setSlow(1) }, 4000)
  let res
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method, headers, signal: ctrl.signal,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    })
  } catch (e) {
    throw new ApiError(e.name === 'AbortError' ? 'The server took too long to respond.' :
      'Cannot reach the server. Check your connection or try again in a moment.', 0)
  } finally {
    clearTimeout(timer)
    clearTimeout(slowTimer)
    if (slow) setSlow(-1)
  }

  if (res.status === 401 && token) {
    tokenStore.clear()
    window.dispatchEvent(new Event('sendwise:logout'))
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    let details
    try { const j = await res.json(); msg = j.error || msg; details = j.details } catch { /* not JSON */ }
    throw new ApiError(msg, res.status, details)
  }
  if (raw) return res
  return res.status === 204 ? null : res.json()
}

function qs(params = {}) {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function download(path, fallbackName) {
  const res = await request(path, { raw: true, timeout: 120000 })
  const blob = await res.blob()
  const cd = res.headers.get('Content-Disposition') || ''
  const name = /filename="?([^";]+)"?/.exec(cd)?.[1] || fallbackName
  const url = URL.createObjectURL(blob)
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const api = {
  login: (email, password) => request('/auth/login', { method: 'POST', body: { email, password } }),
  me: () => request('/auth/me'),
  changePassword: (current_password, new_password) =>
    request('/auth/change-password', { method: 'POST', body: { current_password, new_password } }),

  dashboard: () => request('/dashboard/stats'),
  systemInfo: () => request('/system/info'),
  health: () => request('/health'),

  campaigns: (params) => request(`/campaigns${qs(params)}`),
  campaign: (id) => request(`/campaigns/${id}`),
  createCampaign: (data) => request('/campaigns', { method: 'POST', body: data }),
  updateCampaign: (id, data) => request(`/campaigns/${id}`, { method: 'PUT', body: data }),
  deleteCampaign: (id) => request(`/campaigns/${id}`, { method: 'DELETE' }),
  campaignAction: (id, action, body = {}) => request(`/campaigns/${id}/${action}`, { method: 'POST', body }),

  recipients: (id, params) => request(`/campaigns/${id}/recipients${qs(params)}`),
  addRecipients: (id, recipients) => request(`/campaigns/${id}/recipients`, { method: 'POST', body: { recipients }, timeout: 120000 }),
  removeRecipient: (id, rid) => request(`/campaigns/${id}/recipients/${rid}`, { method: 'DELETE' }),
  clearRecipients: (id) => request(`/campaigns/${id}/recipients`, { method: 'DELETE' }),
  exportRecipients: (id, format) => download(`/campaigns/${id}/recipients/export${qs({ format })}`, `recipients.${format}`),
  parseFile: (file, emailColumn) => {
    const form = new FormData()
    form.append('file', file)
    if (emailColumn !== undefined && emailColumn !== null) form.append('email_column', String(emailColumn))
    return request('/recipients/parse', { method: 'POST', form, timeout: 120000 })
  },

  logs: (params) => request(`/logs${qs(params)}`),
  exportLogs: (params, format) => download(`/logs/export${qs({ ...params, format })}`, `email-logs.${format}`),

  smtp: () => request('/smtp'),
  saveSmtp: (data) => request('/smtp', { method: 'PUT', body: data }),
  testSmtp: (data) => request('/smtp/test', { method: 'POST', body: data ?? {} }),
  sendTestEmail: (data) => request('/smtp/test-email', { method: 'POST', body: data }),
}
