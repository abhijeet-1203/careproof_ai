import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, AlertTriangle, BellRing, HeartPulse, Hospital, ShieldCheck, Siren, Smile, Stethoscope, Users, Wrench,
} from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, errMsg } from '../api'
import { useMode } from '../context/ModeContext'
import { Badge, Card, Empty, ErrorBox, Loading, Note, PageHeader, StatCard, TONES } from '../components/ui'
import { fmtDate, fmtDateTime, humanize, riskTone } from '../utils'

const RISK_COLORS: Record<string, string> = { normal: '#10b981', review: '#f59e0b', urgent: '#e11d48' }
const PARAMS: { key: string; label: string; color: string }[] = [
  { key: 'hr', label: 'Heart rate (bpm)', color: '#0d9488' },
  { key: 'spo2', label: 'SpO₂ (%)', color: '#2563eb' },
  { key: 'sbp', label: 'Systolic BP (mmHg)', color: '#7c3aed' },
  { key: 'temp', label: 'Temperature (°C)', color: '#ea580c' },
  { key: 'rr', label: 'Respiratory rate (/min)', color: '#0f766e' },
]

export default function Overview() {
  const [days, setDays] = useState(30)
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [param, setParam] = useState('hr')

  const load = () => {
    setLoading(true); setError('')
    api.get(`/dashboard/summary?days=${days}`).then((r) => setData(r.data)).catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [days])

  if (loading && !data) return <Loading label="Calculating dashboard from live database…" />
  if (error) return <ErrorBox error={error} onRetry={load} />
  if (!data) return null
  const k = data.kpis
  const risk = [
    { name: 'Normal', key: 'normal', value: data.risk_distribution.normal },
    { name: 'Needs review', key: 'review', value: data.risk_distribution.review },
    { name: 'Urgent', key: 'urgent', value: data.risk_distribution.urgent },
  ]
  const eq = (data.equipment_status || []).map((x: any) => ({ name: humanize(x.status), value: x.count, status: x.status }))
  const p = PARAMS.find((x) => x.key === param) || PARAMS[0]

  return (
    <div className="space-y-5">
      <PageHeader title="Overview" subtitle={`Home healthcare quality, safety and monitoring at a glance — ${days}-day window. Every value is computed from the database.`}
        actions={
          <div className="flex gap-1 bg-slate-100 rounded-xl p-1">
            {[7, 30, 90].map((d) => (
              <button key={d} onClick={() => setDays(d)} className={`px-3 py-1.5 rounded-lg text-xs font-medium ${days === d ? 'bg-navy text-white' : 'text-slate-600 hover:bg-white'}`}>{d}d</button>
            ))}
          </div>
        } />

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
        <StatCard label="Registered patients" value={k.total_patients} icon={Users} tone="navy" sub="Active records in the register" />
        <StatCard label="Currently monitored" value={k.monitored_patients} icon={Activity} tone="teal" sub="Active monitoring plans" />
        <StatCard label="Registered caregivers" value={k.total_caregivers} icon={Stethoscope} tone="blue" sub={`${k.active_caregivers} active`} />
        <StatCard label="Medical equipment" value={k.total_equipment} icon={HeartPulse} tone="purple" sub="Registered devices" />
        <StatCard label="Equipment needing attention" value={k.equipment_needing_attention} icon={Wrench} tone={k.equipment_needing_attention ? 'amber' : 'green'} sub="Maintenance due · calibration expired · under repair" />
        <StatCard label="Patients with open alerts" value={k.patients_with_open_alerts} icon={BellRing} tone={k.patients_with_open_alerts ? 'red' : 'green'} sub={`${k.urgent_open_alerts} urgent open alert(s)`} />
        <StatCard label="Average CareProof score" value={`${k.avg_careproof_score}`} icon={ShieldCheck} tone="teal" sub="of 100 · proposed framework (not a certification)" />
        <StatCard label="Compliance (critical gates passed)" value={`${k.compliance_pct}%`} icon={Hospital} tone="navy" sub={`${k.careproof_assessed} patients assessed · ${k.gate_blocked} gate-blocked`} />
        <StatCard label="Patient satisfaction" value={`${data.outcomes.satisfaction_avg}/10`} icon={Smile} tone="green" sub={`${data.outcomes.records} outcome records`} />
        <StatCard label="Unplanned transfers / adverse events" value={`${data.outcomes.unplanned_transfers} / ${data.outcomes.adverse_events}`} icon={AlertTriangle} tone={data.outcomes.adverse_events ? 'amber' : 'green'} sub={`Care-plan adherence ${data.outcomes.adherence_avg}%`} />
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Patient risk distribution" subtitle="Latest ML risk category per assessed patient">
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={risk} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                  {risk.map((r) => <Cell key={r.key} fill={RISK_COLORS[r.key]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-[11px] text-slate-500 text-center">Assessments in this mode: {data.risk_assessments}</div>
        </Card>

        <Card title="CareProof score distribution" subtitle="Latest assessment per patient (gate-passed patients)">
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={[...data.score_distribution, { band: 'Gate blocked', count: k.gate_blocked, blocked: true }]} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="band" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {[...data.score_distribution, { band: 'Gate blocked', count: k.gate_blocked, blocked: true }].map((b: any, i: number) => (
                    <Cell key={i} fill={b.blocked ? '#e11d48' : '#0d9488'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-[11px] text-slate-500 text-center">Proposed bands — not a certification of hospital-grade care.</div>
        </Card>

        <Card title="Equipment safety status" subtitle="Register status from verified service records">
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={eq} layout="vertical" margin={{ top: 4, right: 16, left: 20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 10 }} width={110} />
                <Tooltip />
                <Bar dataKey="value" radius={[0, 6, 6, 0]}>
                  {eq.map((e: any, i: number) => (
                    <Cell key={i} fill={e.status === 'operational' ? '#10b981' : e.status === 'maintenance_due' ? '#f59e0b' : e.status === 'calibration_expired' ? '#f97316' : '#e11d48'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2" title="Patient vital-sign trends" subtitle="Daily mean across home monitoring records and device observations"
          actions={
            <div className="flex gap-1 flex-wrap">
              {PARAMS.map((x) => (
                <button key={x.key} onClick={() => setParam(x.key)} className={`px-2 py-1 rounded-md text-[11px] font-medium ${param === x.key ? 'bg-navy text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{x.key.toUpperCase()}</button>
              ))}
            </div>
          }>
          {data.vital_trends.length === 0 ? <Empty title="No observations in this window" hint="Start the live monitoring session on the Patient Monitoring page or widen the date range." /> : (
            <div className="h-64">
              <ResponsiveContainer>
                <LineChart data={data.vital_trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(d) => fmtDate(d).slice(0, 6)} interval="preserveStartEnd" />
                  <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                  <Tooltip labelFormatter={(d) => fmtDate(d)} formatter={(v: any) => [v, p.label]} />
                  <Line type="monotone" dataKey={p.key} stroke={p.color} strokeWidth={2} dot={false} name={p.label} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          <div className="text-[11px] text-slate-500 text-center mt-1">Mean {p.label} per day · {data.vital_trends.reduce((a: number, b: any) => a + b.count, 0)} observations in range</div>
        </Card>

        <Card title="Caregiver competency overview" subtitle={`Mean competency ${data.caregiver_overview.mean_competency}/100 · ${data.caregiver_overview.total} caregivers`}>
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={data.caregiver_overview.buckets} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="range" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-[11px] text-slate-500 text-center">Score bands of caregiver competency.</div>
        </Card>
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Recent alerts" subtitle="Latest early-warning and AI risk signals" actions={<Link to="/monitoring" className="text-xs text-teal-700 font-medium hover:underline">Monitoring →</Link>}>
          {data.recent_alerts.length === 0 ? <Empty title="No alerts yet" /> : (
            <div className="divide-y divide-slate-100">
              {data.recent_alerts.map((a: any) => (
                <Link key={a.id} to={`/patients/${a.patient_id}`} className="flex items-start gap-3 py-2.5 hover:bg-slate-50 rounded-lg px-1">
                  <Badge tone={riskTone(a.level)}>{a.level === 'urgent_escalation' ? 'Urgent' : a.level === 'review_required' ? 'Review' : 'Info'}</Badge>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm text-slate-800 truncate">{a.title}</div>
                    <div className="text-[11px] text-slate-500 truncate">{a.reason}</div>
                  </div>
                  <div className="text-[11px] text-slate-400 whitespace-nowrap">{fmtDateTime(a.created_at)}</div>
                </Link>
              ))}
            </div>
          )}
        </Card>
        <Card title="Recent incidents" subtitle="Latest reported incidents" actions={<Link to="/incidents" className="text-xs text-teal-700 font-medium hover:underline">Incidents →</Link>}>
          {data.recent_incidents.length === 0 ? <Empty title="No incidents reported" /> : (
            <div className="divide-y divide-slate-100">
              {data.recent_incidents.map((i: any) => (
                <div key={i.id} className="flex items-center gap-3 py-2.5">
                  <Siren size={15} className="text-slate-400 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm text-slate-800">{humanize(i.category)} <span className="text-slate-400">· {i.patient_code || 'no patient'}</span></div>
                    <div className="text-[11px] text-slate-500">{i.code} · {fmtDateTime(i.occurred_at)}</div>
                  </div>
                  <Badge tone={riskTone(i.severity)}>{humanize(i.severity)}</Badge>
                  <Badge tone={i.escalation_status === 'closed' || i.escalation_status === 'resolved' ? 'green' : 'amber'}>{humanize(i.escalation_status)}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
      <Note tone="slate">
        Data sources: home monitoring records, device streams and clinician entries · as of {fmtDateTime(data.mode.as_of)} · all values computed from the database at request time. Decision-support prototype — not for clinical use.
      </Note>
    </div>
  )
}
