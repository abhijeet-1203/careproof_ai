import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, BrainCircuit, HeartPulse, Hospital, ShieldCheck, Lock } from 'lucide-react'
import { errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Button } from '../components/ui'

const DEMO = [
  { role: 'Administrator', email: 'admin@careproof.local', password: 'Admin@123' },
  { role: 'Doctor / Clinical Supervisor', email: 'doctor@careproof.local', password: 'Doctor@123' },
  { role: 'Nurse', email: 'nurse@careproof.local', password: 'Nurse@123' },
  { role: 'Caregiver', email: 'caregiver@careproof.local', password: 'Caregiver@123' },
  { role: 'Researcher / Auditor', email: 'researcher@careproof.local', password: 'Research@123' },
]

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('admin@careproof.local')
  const [password, setPassword] = useState('Admin@123')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      await login(email.trim(), password)
      nav('/')
    } catch (e: any) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-slate-50">
      <div className="hidden lg:flex flex-col justify-between bg-navy text-white p-10 relative overflow-hidden">
        <div className="absolute -top-24 -right-24 h-80 w-80 rounded-full bg-teal-500/20 blur-3xl" />
        <div className="absolute bottom-0 left-0 h-72 w-72 rounded-full bg-teal-400/10 blur-3xl" />
        <div className="relative">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-teal-500/20 text-teal-300 p-3"><Hospital size={26} /></div>
            <div>
              <div className="text-xl font-bold tracking-tight">CareProof AI</div>
              <div className="text-xs text-teal-300">Measure Care. Prove Trust.</div>
            </div>
          </div>
          <h2 className="text-3xl font-bold leading-snug mt-14 max-w-md">
            Can home healthcare be measured against a hospital-grade standard?
          </h2>
          <p className="text-slate-300 text-sm mt-4 max-w-md leading-relaxed">
            An intelligent home-healthcare quality assessment, prediction and monitoring platform:
            100-point CareProof Standard, AI risk signals, equipment lifecycle, caregiver competency, incidents and research analytics.
          </p>
          <div className="grid grid-cols-2 gap-3 mt-8 max-w-md text-sm">
            {[
              { icon: ShieldCheck, t: '5-pillar CareProof Standard', s: 'weighted, configurable, critical safety gates' },
              { icon: BrainCircuit, t: 'AI patient monitoring', s: 'anomaly, risk, trend and missingness models' },
              { icon: HeartPulse, t: 'Equipment & caregiver safety', s: 'calibration, maintenance, validated competence' },
              { icon: Activity, t: 'Live patient monitoring', s: 'device streams, WebSockets, ingestion adapters' },
            ].map((f) => (
              <div key={f.t} className="rounded-xl bg-white/5 border border-white/10 p-3">
                <f.icon size={18} className="text-teal-300 mb-2" />
                <div className="font-medium text-sm">{f.t}</div>
                <div className="text-[11px] text-slate-400 mt-0.5">{f.s}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="relative text-[11px] text-slate-400">
          Decision-support prototype. The CareProof Standard is a proposed framework — not a certification or medical device.
        </div>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md">
          <div className="lg:hidden flex items-center gap-2 mb-6">
            <div className="rounded-xl bg-navy text-teal-300 p-2"><Hospital size={20} /></div>
            <div>
              <div className="font-bold text-navy">CareProof AI</div>
              <div className="text-[11px] text-teal-600">Measure Care. Prove Trust.</div>
            </div>
          </div>
          <h1 className="text-2xl font-bold text-navy">Sign in</h1>
          <p className="text-sm text-slate-500 mt-1">Use your CareProof account. Role-based access is enforced on the server.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <label className="block">
              <span className="label">Email</span>
              <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
            </label>
            <label className="block">
              <span className="label">Password</span>
              <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
            </label>
            {error && <div className="rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm px-3 py-2">{error}</div>}
            <Button type="submit" disabled={busy} className="w-full py-2.5">{busy ? 'Signing in…' : <><Lock size={15} /> Sign in</>}</Button>
          </form>

          <div className="mt-6">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-2">Access accounts</div>
            <div className="space-y-1.5">
              {DEMO.map((d) => (
                <button key={d.email} type="button" onClick={() => { setEmail(d.email); setPassword(d.password); setError('') }}
                  className="w-full text-left rounded-lg border border-slate-200 hover:border-teal-300 hover:bg-teal-50/50 px-3 py-2 transition-colors">
                  <div className="text-xs font-medium text-slate-700">{d.role}</div>
                  <div className="text-[11px] text-slate-400">{d.email} · {d.password}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
