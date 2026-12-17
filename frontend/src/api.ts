import axios from 'axios'

export const api = axios.create({ baseURL: '/api', timeout: 120000 })

api.interceptors.request.use((cfg) => {
  const t = localStorage.getItem('cp_token')
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401 && !window.location.pathname.startsWith('/login')) {
      localStorage.removeItem('cp_token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  },
)

export function errMsg(e: any): string {
  const d = e?.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x: any) => x.msg || JSON.stringify(x)).join('; ')
  if (d) return JSON.stringify(d)
  return e?.message || 'Request failed'
}

export function getToken(): string | null {
  return localStorage.getItem('cp_token')
}
