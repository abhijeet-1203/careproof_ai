import { ReactNode } from 'react'
import { AlertTriangle, Inbox, Loader2, X } from 'lucide-react'

export const TONES: Record<string, string> = {
  slate: 'bg-slate-100 text-slate-700',
  teal: 'bg-teal-50 text-teal-700',
  green: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  orange: 'bg-orange-50 text-orange-700',
  red: 'bg-rose-50 text-rose-700',
  blue: 'bg-blue-50 text-blue-700',
  purple: 'bg-violet-50 text-violet-700',
  navy: 'bg-navy-50 text-navy',
}

export function Badge({ children, tone = 'slate', className = '' }: { children: ReactNode; tone?: string; className?: string }) {
  return <span className={`badge ${TONES[tone] || TONES.slate} ${className}`}>{children}</span>
}

export function Card({ title, subtitle, actions, children, className = '', pad = true }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean
}) {
  return (
    <div className={`card ${className}`}>
      {(title || actions) && (
        <div className="flex items-start justify-between gap-3 px-4 sm:px-5 pt-4 pb-2">
          <div>
            {title && <div className="section-title">{title}</div>}
            {subtitle && <div className="text-xs text-slate-500 mt-0.5">{subtitle}</div>}
          </div>
          {actions && <div className="flex items-center gap-2 flex-wrap justify-end">{actions}</div>}
        </div>
      )}
      <div className={pad ? 'px-4 sm:px-5 pb-4 sm:pb-5 pt-1' : ''}>{children}</div>
    </div>
  )
}

export function StatCard({ label, value, sub, icon: Icon, tone = 'teal' }: {
  label: string; value: ReactNode; sub?: ReactNode; icon?: any; tone?: string
}) {
  return (
    <div className="card card-pad flex items-start gap-3">
      {Icon && <div className={`rounded-xl p-2.5 ${TONES[tone] || TONES.teal}`}><Icon size={18} /></div>}
      <div className="min-w-0">
        <div className="kpi-label">{label}</div>
        <div className="kpi-value">{value}</div>
        {sub && <div className="text-[11px] text-slate-500 mt-1 leading-snug">{sub}</div>}
      </div>
    </div>
  )
}

const BTN: Record<string, string> = {
  primary: 'btn-primary', navy: 'btn-navy', outline: 'btn-outline', ghost: 'btn-ghost', danger: 'btn-danger',
}

export function Button({ variant = 'primary', size, className = '', children, ...rest }: any) {
  return (
    <button className={`${BTN[variant] || BTN.primary} ${size === 'sm' ? 'btn-sm' : ''} ${className}`} {...rest}>
      {children}
    </button>
  )
}

export function Modal({ open, title, onClose, children, wide = false }: {
  open: boolean; title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4 sm:p-8" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className={`w-full ${wide ? 'max-w-4xl' : 'max-w-lg'} bg-white rounded-2xl shadow-xl border border-slate-200 my-4`}>
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
          <div className="font-semibold text-navy">{title}</div>
          <button onClick={onClose} className="p-1 rounded-lg hover:bg-slate-100 text-slate-500" aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="flex items-center gap-2 text-sm text-slate-500 py-10 justify-center"><Loader2 className="animate-spin" size={18} /> {label}</div>
}

export function ErrorBox({ error, onRetry }: { error: any; onRetry?: () => void }) {
  return (
    <div className="card card-pad border-rose-200 bg-rose-50/60 flex items-start gap-3">
      <AlertTriangle className="text-rose-500 mt-0.5" size={18} />
      <div className="flex-1 text-sm text-rose-700">
        <div className="font-medium">Something went wrong</div>
        <div className="text-xs mt-0.5 break-words">{String(error)}</div>
      </div>
      {onRetry && <Button variant="outline" size="sm" onClick={onRetry}>Retry</Button>}
    </div>
  )
}

export function Empty({ title, hint, icon: Icon = Inbox }: { title: string; hint?: string; icon?: any }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4">
      <div className="rounded-2xl bg-slate-100 p-3 text-slate-400 mb-3"><Icon size={22} /></div>
      <div className="text-sm font-medium text-slate-700">{title}</div>
      {hint && <div className="text-xs text-slate-500 mt-1 max-w-md">{hint}</div>}
    </div>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-slate-400 mt-1">{hint}</span>}
    </label>
  )
}

export function Tabs({ tabs, value, onChange }: { tabs: { key: string; label: string; count?: number }[]; value: string; onChange: (k: string) => void }) {
  return (
    <div className="flex gap-1.5 flex-wrap bg-slate-100 rounded-xl p-1 w-fit max-w-full">
      {tabs.map((t) => (
        <button key={t.key} onClick={() => onChange(t.key)} className={`tab ${value === t.key ? 'tab-active' : 'tab-idle'}`}>
          {t.label}{t.count !== undefined ? ` (${t.count})` : ''}
        </button>
      ))}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-4">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-navy tracking-tight">{title}</h1>
        {subtitle && <p className="text-sm text-slate-500 mt-1 max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
    </div>
  )
}

export function Note({ tone = 'slate', children }: { tone?: string; children: ReactNode }) {
  const map: Record<string, string> = {
    slate: 'bg-slate-50 border-slate-200 text-slate-600',
    amber: 'bg-amber-50 border-amber-200 text-amber-800',
    teal: 'bg-teal-50 border-teal-200 text-teal-800',
    red: 'bg-rose-50 border-rose-200 text-rose-800',
    blue: 'bg-blue-50 border-blue-200 text-blue-800',
  }
  return <div className={`rounded-xl border px-3.5 py-2.5 text-xs leading-relaxed ${map[tone] || map.slate}`}>{children}</div>
}
