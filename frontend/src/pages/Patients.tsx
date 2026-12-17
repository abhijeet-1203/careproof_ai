import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search } from 'lucide-react'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, PageHeader } from '../components/ui'
import { fmtDateTime, gateTone, humanize, riskTone } from '../utils'

const EMPTY_FORM = {
  name: '', age: 65, gender: 'female', conditions: 'Hypertension', medical_history: '', care_plan: '',
  monitoring_frequency: 'q6h', required_equipment: '', assigned_caregiver_id: '',
  hr: 78, spo2: 96, sbp: 126, dbp: 78, temp: 36.7, rr: 16,
}

export default function Patients() {
  const { roleIn } = useAuth()
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<any>(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [caregivers, setCaregivers] = useState<any[]>([])

  const load = () => {
    setLoading(true); setError('')
    api.get('/patients').then((r) => setRows(r.data)).catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])
  useEffect(() => { if (showAdd) api.get('/caregivers').then((r) => setCaregivers(r.data)).catch(() => {}) }, [showAdd])

  const filtered = useMemo(() => rows.filter((p) => {
    const s = search.toLowerCase()
    const hit = !s || [p.code, p.name, ...(p.conditions || [])].join(' ').toLowerCase().includes(s)
    const st = !statusFilter || p.monitoring_status === statusFilter
    return hit && st
  }), [rows, search, statusFilter])

  const submit = async () => {
    setSaving(true); setFormError('')
    try {
      const body: any = {
        name: form.name, age: Number(form.age), gender: form.gender, conditions: form.conditions.split(',').map((s: string) => s.trim()).filter(Boolean),
        medical_history: form.medical_history, care_plan: form.care_plan, monitoring_frequency: form.monitoring_frequency,
        required_equipment: form.required_equipment.split(',').map((s: string) => s.trim()).filter(Boolean),
        baseline_vitals: { hr: Number(form.hr), spo2: Number(form.spo2), sbp: Number(form.sbp), dbp: Number(form.dbp), temp: Number(form.temp), rr: Number(form.rr) },
        assigned_caregiver_id: form.assigned_caregiver_id ? Number(form.assigned_caregiver_id) : null,
      }
      await api.post('/patients', body)
      setShowAdd(false); setForm(EMPTY_FORM); load()
    } catch (e) { setFormError(errMsg(e)) } finally { setSaving(false) }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Patients" subtitle="Patient register with care plan, monitoring status, latest AI risk signal and CareProof score."
        actions={roleIn('admin', 'doctor') && <Button onClick={() => setShowAdd(true)}><Plus size={15} /> Add patient</Button>} />

      <div className="flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search by code, name or condition…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <select className="input sm:w-56" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All monitoring statuses</option>
          <option value="monitored">Monitored</option>
          <option value="paused">Paused</option>
          <option value="discharged">Discharged</option>
        </select>
      </div>

      {error && <ErrorBox error={error} onRetry={load} />}
      {loading ? <Loading /> : (
        <Card pad={false}>
          {filtered.length === 0 ? <Empty title="No patients match" hint="Adjust the search or filters." /> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px]">
                <thead><tr>
                  <th className="th">Code</th><th className="th">Patient</th><th className="th">Age / Sex</th><th className="th">Conditions</th>
                  <th className="th">Monitoring</th><th className="th">Latest risk</th><th className="th">CareProof</th><th className="th">Open alerts</th><th className="th">Last observation</th>
                </tr></thead>
                <tbody>
                  {filtered.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="td font-mono text-xs text-slate-500">{p.code}</td>
                      <td className="td"><Link className="font-medium text-navy hover:text-teal-700 hover:underline" to={`/patients/${p.id}`}>{p.name}</Link>
                        <div className="text-[11px] text-slate-400">{p.assigned_caregiver_name ? `Caregiver: ${p.assigned_caregiver_name}` : 'No caregiver assigned'}</div></td>
                      <td className="td whitespace-nowrap">{p.age} · {humanize(p.gender)}</td>
                      <td className="td text-xs text-slate-600 max-w-[220px]">{(p.conditions || []).join(', ') || '—'}</td>
                      <td className="td"><Badge tone={p.monitoring_status === 'monitored' ? 'teal' : p.monitoring_status === 'paused' ? 'amber' : 'slate'}>{humanize(p.monitoring_status)}</Badge>
                        <div className="text-[11px] text-slate-400 mt-1">{p.monitoring_frequency} · {p.readings_per_day}/day</div></td>
                      <td className="td">{p.latest_risk ? <Badge tone={riskTone(p.latest_risk)}>{humanize(p.latest_risk)}</Badge> : <span className="text-xs text-slate-400">not assessed</span>}</td>
                      <td className="td">{p.careproof_score !== null && p.careproof_score !== undefined ? (
                        <span className="inline-flex items-center gap-1.5"><span className={`font-semibold text-sm ${p.careproof_score >= 85 ? 'text-emerald-700' : p.careproof_score >= 70 ? 'text-teal-700' : p.careproof_score >= 50 ? 'text-amber-700' : 'text-rose-700'}`}>{p.careproof_score}</span>
                          <Badge tone={gateTone(p.gate_status)}>{p.gate_status === 'blocked' ? 'Gate blocked' : 'Pass'}</Badge></span>) : <span className="text-xs text-slate-400">—</span>}</td>
                      <td className="td">{p.open_alerts > 0 ? <Badge tone="red">{p.open_alerts} open</Badge> : <span className="text-xs text-slate-400">0</span>}</td>
                      <td className="td text-xs text-slate-500 whitespace-nowrap">{fmtDateTime(p.latest_reading_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
      <div className="text-xs text-slate-500">{filtered.length} of {rows.length} patient records shown. {roleIn('nurse', 'caregiver') ? 'You see only patients assigned to you.' : ''}</div>

      <Modal open={showAdd} title="Add patient" onClose={() => setShowAdd(false)} wide>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Patient name"><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Full name" /></Field>
          <div className="grid grid-cols-3 gap-2">
            <Field label="Age"><input className="input" type="number" value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} /></Field>
            <Field label="Gender"><select className="input" value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}><option>female</option><option>male</option><option>other</option></select></Field>
            <Field label="Monitoring"><select className="input" value={form.monitoring_frequency} onChange={(e) => setForm({ ...form, monitoring_frequency: e.target.value })}><option value="q4h">q4h</option><option value="q6h">q6h</option><option value="q8h">q8h</option><option value="daily">daily</option></select></Field>
          </div>
          <Field label="Conditions (comma separated)"><input className="input" value={form.conditions} onChange={(e) => setForm({ ...form, conditions: e.target.value })} /></Field>
          <Field label="Assigned caregiver"><select className="input" value={form.assigned_caregiver_id} onChange={(e) => setForm({ ...form, assigned_caregiver_id: e.target.value })}>
            <option value="">— none —</option>{caregivers.map((c) => <option key={c.id} value={c.id}>{c.code} · {c.name} ({c.role})</option>)}</select></Field>
          <div className="sm:col-span-2"><Field label="Medical history"><textarea className="input" rows={2} value={form.medical_history} onChange={(e) => setForm({ ...form, medical_history: e.target.value })} /></Field></div>
          <div className="sm:col-span-2"><Field label="Care plan"><textarea className="input" rows={2} value={form.care_plan} onChange={(e) => setForm({ ...form, care_plan: e.target.value })} /></Field></div>
          <Field label="Required equipment categories (comma separated)"><input className="input" value={form.required_equipment} onChange={(e) => setForm({ ...form, required_equipment: e.target.value })} placeholder="pulse_oximeter, bp_monitor" /></Field>
          <div className="grid grid-cols-6 gap-1.5">
            {(['hr', 'spo2', 'sbp', 'dbp', 'temp', 'rr'] as const).map((k) => (
              <Field key={k} label={k.toUpperCase()}><input className="input px-1.5" type="number" step="0.1" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></Field>
            ))}
          </div>
        </div>
        {formError && <div className="mt-3 text-sm text-rose-600">{formError}</div>}
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowAdd(false)}>Cancel</Button><Button onClick={submit} disabled={saving || form.name.trim().length < 2}>{saving ? 'Saving…' : 'Create patient'}</Button></div>
      </Modal>
    </div>
  )
}
