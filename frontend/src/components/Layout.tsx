import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity, Bell, BrainCircuit, FileText, FlaskConical, GraduationCap, HeartPulse, LayoutDashboard,
  LineChart, LogOut, Menu, Settings, ShieldCheck, Siren, Users, X, Hospital,
} from 'lucide-react'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import { fmtDateTime, humanize } from '../utils'
import { Badge } from './ui'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/patients', label: 'Patients', icon: Users },
  { to: '/monitoring', label: 'Patient Monitoring', icon: Activity },
  { to: '/risk', label: 'AI Risk Analysis', icon: BrainCircuit },
  { to: '/careproof', label: 'CareProof Standard', icon: ShieldCheck },
  { to: '/equipment', label: 'Equipment', icon: HeartPulse },
  { to: '/caregivers', label: 'Caregivers', icon: GraduationCap },
  { to: '/incidents', label: 'Incidents', icon: Siren },
  { to: '/outcomes', label: 'Outcomes', icon: LineChart },
  { to: '/research', label: 'Research Analytics', icon: FlaskConical },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifs, setNotifs] = useState<any>({ open_count: 0, items: [] })
  const nav = useNavigate()
  const loc = useLocation()
  const boxRef = useRef<HTMLDivElement>(null)

  const loadNotifs = () => api.get('/dashboard/notifications').then((r) => setNotifs(r.data)).catch(() => {})
  useEffect(() => {
    loadNotifs()
    const t = setInterval(loadNotifs, 45000)
    return () => clearInterval(t)
  }, [])
  useEffect(() => { setOpen(false); setNotifOpen(false) }, [loc.pathname])
  useEffect(() => {
    const h = (e: MouseEvent) => { if (boxRef.current && !boxRef.current.contains(e.target as Node)) setNotifOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* sidebar */}
      <aside className={`fixed inset-y-0 left-0 z-40 w-64 bg-navy text-white flex flex-col transform transition-transform lg:translate-x-0 lg:static lg:inset-auto ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex items-center gap-2.5 px-5 py-4 border-b border-white/10">
          <div className="rounded-xl bg-teal-500/20 text-teal-300 p-2"><Hospital size={20} /></div>
          <div className="leading-tight">
            <div className="font-bold tracking-tight">CareProof AI</div>
            <div className="text-[11px] text-teal-300">Measure Care. Prove Trust.</div>
          </div>
          <button className="ml-auto lg:hidden text-white/70" onClick={() => setOpen(false)}><X size={18} /></button>
        </div>
        <nav className="flex-1 overflow-y-auto py-3 px-3 space-y-0.5">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end as any}
              className={({ isActive }) => `flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${isActive ? 'bg-white/12 bg-white/10 text-white' : 'text-slate-300 hover:bg-white/5 hover:text-white'}`}>
              <item.icon size={16} /> {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="p-3 border-t border-white/10 text-[11px] text-slate-400">
          <div className="flex items-center gap-2 mb-2">
            <div className="h-7 w-7 rounded-full bg-teal-500 text-white flex items-center justify-center text-xs font-bold">{(user?.name || 'U').charAt(0)}</div>
            <div className="min-w-0">
              <div className="text-slate-100 text-xs font-medium truncate">{user?.name}</div>
              <div className="capitalize">{user?.role}</div>
            </div>
          </div>
          <button onClick={() => { logout(); nav('/login') }} className="flex items-center gap-1.5 hover:text-white w-full py-1"><LogOut size={13} /> Sign out</button>
        </div>
      </aside>
      {open && <div className="fixed inset-0 bg-slate-900/40 z-30 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex-1 min-w-0 flex flex-col">
        {/* topbar */}
        <header className="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200">
          <div className="flex items-center gap-3 px-4 sm:px-6 h-14">
            <button className="lg:hidden p-1.5 rounded-lg hover:bg-slate-100" onClick={() => setOpen(true)}><Menu size={20} /></button>
            <div className="hidden sm:flex items-center gap-2 text-xs font-medium text-slate-500">
              <span className="h-2 w-2 rounded-full bg-teal-500 animate-pulse" /> Live home-monitoring active
            </div>
            <div className="ml-auto flex items-center gap-1.5">
              <div className="relative" ref={boxRef}>
                <button onClick={() => setNotifOpen((v) => !v)} className="relative p-2 rounded-lg hover:bg-slate-100 text-slate-600">
                  <Bell size={18} />
                  {notifs.open_count > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-0.5 rounded-full bg-rose-500 text-white text-[10px] leading-4 text-center">{notifs.open_count}</span>}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 max-h-96 overflow-y-auto bg-white rounded-xl shadow-xl border border-slate-200 p-2 z-50">
                    <div className="px-2 py-1.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">Open alerts</div>
                    {notifs.items.length === 0 && <div className="text-sm text-slate-500 px-2 py-4">No open alerts.</div>}
                    {notifs.items.map((n: any) => (
                      <button key={n.id} onClick={() => { nav(`/patients/${n.patient_id ?? ''}`); setNotifOpen(false) }} className="w-full text-left px-2 py-2 rounded-lg hover:bg-slate-50">
                        <div className="flex items-center gap-2">
                          <Badge tone={n.level === 'urgent_escalation' ? 'red' : 'amber'}>{n.level === 'urgent_escalation' ? 'Urgent' : 'Review'}</Badge>
                          <span className="text-[11px] text-slate-400">{fmtDateTime(n.created_at)}</span>
                        </div>
                        <div className="text-xs text-slate-700 mt-1 line-clamp-2">{n.title}</div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <div className="hidden md:flex items-center gap-2 pl-2 pr-1 py-1 rounded-lg">
                <div className="h-7 w-7 rounded-full bg-navy text-white flex items-center justify-center text-xs font-bold">{(user?.name || 'U').charAt(0)}</div>
                <div className="leading-tight">
                  <div className="text-xs font-medium text-slate-700 max-w-[140px] truncate">{user?.name}</div>
                  <div className="text-[10px] text-slate-400 capitalize">{humanize(user?.role)}</div>
                </div>
              </div>
            </div>
          </div>
        </header>
        <main className="flex-1 p-4 sm:p-6 max-w-[1500px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
