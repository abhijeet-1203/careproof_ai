import { createContext, useContext, useEffect, useState, ReactNode } from 'react'
import { api } from '../api'

export type AppUser = { id: number; email: string; name: string; role: string; is_active?: boolean; capabilities?: string[] }

type AuthCtx = {
  user: AppUser | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  refresh: () => Promise<void>
  can: (cap: string) => boolean
  roleIn: (...roles: string[]) => boolean
}

const Ctx = createContext<AuthCtx>(null as any)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AppUser | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = async () => {
    const t = localStorage.getItem('cp_token')
    if (!t) { setUser(null); setLoading(false); return }
    try {
      const r = await api.get('/auth/me')
      setUser(r.data.user)
    } catch {
      setUser(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { refresh() }, [])

  const login = async (email: string, password: string) => {
    const r = await api.post('/auth/login', { email, password })
    localStorage.setItem('cp_token', r.data.token)
    setUser(r.data.user)
  }

  const logout = async () => {
    try { await api.post('/auth/logout') } catch { /* ignore */ }
    localStorage.removeItem('cp_token')
    setUser(null)
  }

  const can = (cap: string) => !!user?.capabilities?.includes(cap)
  const roleIn = (...roles: string[]) => !!user && roles.includes(user.role)

  return <Ctx.Provider value={{ user, loading, login, logout, refresh, can, roleIn }}>{children}</Ctx.Provider>
}

export function useAuth() { return useContext(Ctx) }
