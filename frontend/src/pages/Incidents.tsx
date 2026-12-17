import { useEffect, useState } from 'react'
import { Plus, Siren } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, PageHeader, StatCard } from '../components/ui'
import { fmtDateTime, humanize, riskTone } from '../utils'

const CATS = ['abnormal_reading', 'delayed_escalation', 'medication_error', 'equipment_malfunction', 'infection_control_failure', 'caregiver_absence', 'patient_fall', 'missing_monitoring_data']
const STATUSES = ['open', 'acknowledged', 'escalated', 'under_investigation', 'resolved', 'closed']
const SEVS = ['low', 'medium', 'high', 'critical']
const COLORS = ['#0d9488', '#2563eb', '#7c3aed', '#0891b2', '#d97706', '#e11d48', '#059669', '#64748b']

export default function Incidents() {
  const { roleIn, user } = useAuth()
  const [rows, setRows] = useState<any[]>([])
  const [analytics, setAnalytics] = useState<any>(null)
  const [patients, setPatients] = useState<any[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [status, setStatus] = useState('')
  const [severity, setSeverity] = useState('')
  const [detail, setDetail] = useState<any>(null)
  const [edit, setEdit] = useState<any>({})
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<any>({ patient_id: '', category: 'patient_fall', severity: 'medium', description: '', action_taken: '' })
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get(`/incidents?status=${status}&severity=${severity}`), api.get('/incidents/analytics'), api.get('/patients')])
      .then(([i, a, p]) => { setRows(i.data); setAnalytics(a.data); setPatients(p.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [status, severity])

  const openDetail = (i: any) => { setDetail(i); setEdit({ action_taken: i.action_taken || '', resolution: i.resolution || '', root_cause: i.root_cause || '', preventive_action: i.preventive_action || '', escalation_status: i.escalation_status, severity: i.severity }) }
  const saveDetail = async (overrideStatus?: string) => {
    if (!detail) return
    setBusy('save'); setMsg('')
    try {
      const body: any = { ...edit }
      if (overrideStatus) body.escalation_status = overrideStatus
      if (user?.role === 'nurse' || user?.role === 'caregiver') { delete body.action_taken; delete body.resolution; delete body.root_cause; delete body.preventive_action; delete body.severity }
      const r = await api.patch(`/incidents/${detail.id}`, body)
      setDetail(r.data); setEdit({ action_taken: r.data.action_taken || '', resolution: r.data.resolution || '', root_cause: r.data.root_cause || '', preventive_action: r.data.preventive_action || '', escalation_status: r.data.escalation_status, severity: r.data.severity })
      setMsg(`Incident ${r.data.code} updated → ${humanize(r.data.escalation_status)}`); load()
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const report = async () => {
    setBusy('add')
    try {
      const body: any = { ...form, patient_id: form.patient_id ? Number(form.patient_id) : null }
      const r = await api.post('/incidents', body)
      setShowAdd(false); setForm({ patient_id: '', category: 'patient_fall', severity: 'medium', description: '', action_taken: '' }); setMsg(`Incident ${r.data.code} reported`); load()
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }

  if (loading) return <Loading />
  const catData = Object.entries(analytics?.by_category || {}).map(([k, v]) => ({ name: humanize(k), value: v }))
  const canFullEdit = roleIn('admin', 'doctor')

  return (
    <div className="space-y-4">
      <PageHeader title="Incident Management" subtitle="Report, investigate and track corrective actions. ML models never close clinical incidents — closure requires a named human reviewer, root cause and preventive action."
        actions={<Button onClick={() => setShowAdd(true)}><Plus size={15} /> Report incident</Button>} />
      {msg && <Note tone="teal">{msg}</Note>}
      {error && <ErrorBox error={error} onRetry={load} />}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Total incidents" value={analytics?.total ?? 0} icon={Siren} tone="navy" sub={`${analytics?.closed ?? 0} resolved/closed · ${analytics?.open ?? 0} still open`} />
        <StatCard label="Critical / high severity" value={(analytics?.by_severity?.critical || 0) + (analytics?.by_severity?.high || 0)} tone="red" sub={`${analytics?.by_severity?.medium || 0} medium · ${analytics?.by_severity?.low || 0} low`} />
        <StatCard label="Average hours to close" value={analytics?.avg_hours_to_close ?? '—'} tone="teal" sub="Resolved / closed incidents" />
        <StatCard label="Repeated incident patterns" value={analytics?.repeated?.length ?? 0} tone="amber" sub="Same patient + category reported ≥ 2 times" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Incidents by category">
          <div className="h-60">
            <ResponsiveContainer>
              <BarChart data={catData} layout="vertical" margin={{ left: 20, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 10 }} width={130} />
                <Tooltip />
                <Bar dataKey="value" radius={[0, 5, 5, 0]}>{catData.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Repeated incident detection" subtitle="Same patient + category reported 2 or more times">
          {!analytics?.repeated?.length ? <Empty title="No repeated patterns detected" /> : (
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {analytics.repeated.map((r: any, i: number) => (
                <div key={i} className="flex items-center justify-between text-xs border-b border-slate-100 pb-1.5">
                  <span><b>{r.patient_code || 'no patient'}</b> · {humanize(r.category)}</span><Badge tone="amber">{r.count}×</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="flex flex-col sm:flex-row gap-2">
        <select className="input sm:w-56" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</select>
        <select className="input sm:w-48" value={severity} onChange={(e) => setSeverity(e.target.value)}><option value="">All severities</option>{SEVS.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</select>
        <div className="text-xs text-slate-500 self-center">{rows.length} incidents shown</div>
      </div>

      <Card pad={false}>
        {rows.length === 0 ? <Empty title="No incidents match these filters" /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[980px]">
            <thead><tr><th className="th">Code</th><th className="th">Patient</th><th className="th">Category</th><th className="th">Severity</th><th className="th">Occurred</th><th className="th">Description</th><th className="th">Status</th><th className="th"></th></tr></thead>
            <tbody>{rows.map((i) => (
              <tr key={i.id} className="hover:bg-slate-50">
                <td className="td font-mono text-xs">{i.code}</td>
                <td className="td text-xs">{i.patient_code || '—'}</td>
                <td className="td text-xs">{humanize(i.category)}</td>
                <td className="td"><Badge tone={riskTone(i.severity)}>{humanize(i.severity)}</Badge></td>
                <td className="td text-xs whitespace-nowrap">{fmtDateTime(i.occurred_at)}</td>
                <td className="td text-xs max-w-[300px]">{i.description}</td>
                <td className="td"><Badge tone={i.escalation_status === 'closed' || i.escalation_status === 'resolved' ? 'green' : i.escalation_status === 'open' ? 'red' : 'amber'}>{humanize(i.escalation_status)}</Badge></td>
                <td className="td text-right"><button className="text-xs font-medium text-teal-700 hover:underline" onClick={() => openDetail(i)}>Investigate →</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>

      <Modal open={showAdd} title="Report incident" onClose={() => setShowAdd(false)}>
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Patient (optional)"><select className="input" value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })}><option value="">— no patient —</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></Field>
            <Field label="Category"><select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</select></Field>
            <Field label="Severity"><select className="input" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>{SEVS.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</select></Field>
          </div>
          <Field label="Description"><textarea className="input" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          <Field label="Immediate action taken"><textarea className="input" rows={2} value={form.action_taken} onChange={(e) => setForm({ ...form, action_taken: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowAdd(false)}>Cancel</Button><Button onClick={report} disabled={busy === 'add' || form.description.trim().length < 3}>Submit incident</Button></div>
      </Modal>

      <Modal open={!!detail} title={detail ? `${detail.code} · ${humanize(detail.category)}` : ''} onClose={() => setDetail(null)} wide>
        {detail && (
          <div className="space-y-4">
            <div className="text-sm text-slate-700 bg-slate-50 rounded-xl p-3 border border-slate-100">
              <div>{detail.description}</div>
              <div className="text-xs text-slate-500 mt-1">Patient {detail.patient_code || '—'} · {humanize(detail.severity)} · occurred {fmtDateTime(detail.occurred_at)} · reported by {detail.reported_by}</div>
              {detail.closed_by && <div className="text-xs text-emerald-700 mt-1">Closed by {detail.closed_by} at {fmtDateTime(detail.closed_at)}</div>}
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Action taken"><textarea className="input" rows={2} value={edit.action_taken} disabled={!canFullEdit} onChange={(e) => setEdit({ ...edit, action_taken: e.target.value })} /></Field>
              <Field label="Resolution"><textarea className="input" rows={2} value={edit.resolution} disabled={!canFullEdit} onChange={(e) => setEdit({ ...edit, resolution: e.target.value })} /></Field>
              <Field label="Root cause"><textarea className="input" rows={2} value={edit.root_cause} disabled={!canFullEdit} onChange={(e) => setEdit({ ...edit, root_cause: e.target.value })} /></Field>
              <Field label="Preventive action"><textarea className="input" rows={2} value={edit.preventive_action} disabled={!canFullEdit} onChange={(e) => setEdit({ ...edit, preventive_action: e.target.value })} /></Field>
            </div>
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
              <span className="text-xs text-slate-500">Workflow status:</span>
              <Badge tone={detail.escalation_status === 'closed' || detail.escalation_status === 'resolved' ? 'green' : detail.escalation_status === 'open' ? 'red' : 'amber'}>{humanize(detail.escalation_status)}</Badge>
              {detail.escalation_status === 'open' && <Button size="sm" variant="outline" onClick={() => saveDetail('acknowledged')} disabled={busy === 'save'}>Acknowledge</Button>}
              {canFullEdit && <>
                <Button size="sm" variant="outline" onClick={() => saveDetail('escalated')} disabled={busy === 'save'}>Escalate</Button>
                <Button size="sm" variant="outline" onClick={() => saveDetail('under_investigation')} disabled={busy === 'save'}>Start investigation</Button>
                <Button size="sm" variant="outline" onClick={() => saveDetail('resolved')} disabled={busy === 'save'}>Mark resolved</Button>
                <Button size="sm" variant="navy" onClick={() => saveDetail('closed')} disabled={busy === 'save'}>Close incident</Button>
                <span className="text-[11px] text-slate-400">Closing requires resolution + root cause + preventive action.</span>
              </>}
              {!canFullEdit && <span className="text-[11px] text-slate-400">Only a doctor or administrator can move the investigation workflow beyond acknowledgement.</span>}
            </div>
            {canFullEdit && <div className="flex justify-end"><Button size="sm" onClick={() => saveDetail()} disabled={busy === 'save'}>Save fields</Button></div>}
          </div>
        )}
      </Modal>
    </div>
  )
}
