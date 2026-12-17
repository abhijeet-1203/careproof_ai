import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Wrench } from 'lucide-react'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, PageHeader, StatCard } from '../components/ui'
import { equipTone, humanize } from '../utils'

const CATS = ['pulse_oximeter', 'bp_monitor', 'thermometer', 'oxygen_concentrator', 'glucose_monitor', 'ecg_device', 'nebuliser', 'patient_monitor']
const STATUSES = ['operational', 'maintenance_due', 'calibration_expired', 'under_repair', 'retired']
const SERVICES = ['calibration', 'preventive_maintenance', 'inspection', 'fault_report', 'replacement', 'retirement']

export default function EquipmentPage() {
  const { roleIn } = useAuth()
  const canEdit = roleIn('admin', 'doctor')
  const [rows, setRows] = useState<any[]>([])
  const [summary, setSummary] = useState<any>(null)
  const [patients, setPatients] = useState<any[]>([])
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [detail, setDetail] = useState<any>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<any>({ name: '', category: 'pulse_oximeter', manufacturer: '', model: '', serial_number: '', status: 'operational', condition: 'good', patient_id: '', calibration_due: '', next_maintenance: '', notes: '' })
  const [svc, setSvc] = useState<any>({ service_type: 'calibration', outcome: 'passed', notes: '', performed_by: '' })
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get(`/equipment${status ? `?status=${status}` : ''}`), api.get('/equipment/summary'), api.get('/patients')])
      .then(([e, s, p]) => { setRows(e.data); setSummary(s.data); setPatients(p.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [status])

  const openDetail = async (id: number) => {
    try { const r = await api.get(`/equipment/${id}`); setDetail(r.data); setSvc({ service_type: 'calibration', outcome: 'passed', notes: '', performed_by: '' }) }
    catch (e) { setError(errMsg(e)) }
  }
  const refreshDetail = async (id: number) => { await load(); await openDetail(id) }

  const addEquipment = async () => {
    setBusy('add')
    try {
      const body: any = { ...form, patient_id: form.patient_id ? Number(form.patient_id) : null }
      for (const k of ['calibration_due', 'next_maintenance']) if (!body[k]) delete body[k]
      const r = await api.post('/equipment', body)
      setShowAdd(false); setMsg(`Equipment ${r.data.code} registered`); load()
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const recordService = async () => {
    if (!detail) return
    setBusy('svc')
    try { await api.post(`/equipment/${detail.id}/service`, svc); setMsg(`Service recorded for ${detail.code}`); refreshDetail(detail.id) }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const assign = async (patientId: string) => {
    if (!detail) return
    setBusy('assign')
    try { await api.patch(`/equipment/${detail.id}`, { patient_id: patientId ? Number(patientId) : null }); setMsg('Assignment updated'); refreshDetail(detail.id) }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const retire = async () => {
    if (!detail || !window.confirm('Retire this equipment? It will be unassigned and marked retired.')) return
    try { await api.delete(`/equipment/${detail.id}`); setMsg('Equipment retired'); setDetail(null); load() } catch (e) { setMsg(errMsg(e)) }
  }

  if (loading) return <Loading />
  return (
    <div className="space-y-4">
      <PageHeader title="Medical Equipment" subtitle="Equipment register, calibration validity, preventive maintenance, inspections, faults and lifecycle. Connectivity is never treated as proof of calibration."
        actions={canEdit && <Button onClick={() => setShowAdd(true)}><Plus size={15} /> Register equipment</Button>} />
      {msg && <Note tone="teal">{msg}</Note>}
      {error && <ErrorBox error={error} onRetry={load} />}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Registered devices" value={summary?.total ?? 0} tone="navy" icon={Wrench} sub={`${(summary?.categories || []).length} categories`} />
        <StatCard label="Operational" value={`${summary?.operational_pct ?? 0}%`} tone="green" sub={`${summary?.by_status?.operational ?? 0} of ${summary?.total ?? 0} devices`} />
        <StatCard label="Needs attention" value={summary?.needs_attention ?? 0} tone="amber" sub="Maintenance due · calibration expired · under repair" />
        <StatCard label="Calibration due ≤ 30 days" value={summary?.calibration_due_within_30d ?? 0} tone="blue" sub="Operational devices approaching due date" />
      </div>

      <div className="flex flex-wrap gap-1.5">
        {['', ...STATUSES].map((s) => (
          <button key={s} onClick={() => setStatus(s)} className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${status === s ? 'bg-navy text-white border-navy' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
            {s === '' ? `All (${summary?.total ?? ''})` : `${humanize(s)} (${summary?.by_status?.[s] ?? 0})`}
          </button>
        ))}
      </div>

      <Card pad={false}>
        {rows.length === 0 ? <Empty title="No equipment matches this filter" /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[980px]">
            <thead><tr><th className="th">Code</th><th className="th">Device</th><th className="th">Category</th><th className="th">Assigned patient</th><th className="th">Status</th><th className="th">Calibration due</th><th className="th">Next maintenance</th><th className="th">Condition</th><th className="th"></th></tr></thead>
            <tbody>{rows.map((e) => (
              <tr key={e.id} className="hover:bg-slate-50">
                <td className="td font-mono text-xs">{e.code}</td>
                <td className="td"><div className="font-medium text-slate-800">{e.name}</div><div className="text-[11px] text-slate-400">{e.manufacturer} {e.model} · SN {e.serial_number}</div></td>
                <td className="td text-xs">{humanize(e.category)}</td>
                <td className="td text-xs">{e.patient_id ? <Link className="text-teal-700 hover:underline" to={`/patients/${e.patient_id}`}>{e.patient_code}</Link> : <span className="text-slate-400">unassigned</span>}</td>
                <td className="td"><Badge tone={equipTone(e.status)}>{humanize(e.status)}</Badge></td>
                <td className="td text-xs">{e.calibration_due ?? '—'}</td>
                <td className="td text-xs">{e.next_maintenance ?? '—'}</td>
                <td className="td text-xs capitalize">{e.condition}</td>
                <td className="td text-right"><button className="text-xs font-medium text-teal-700 hover:underline" onClick={() => openDetail(e.id)}>Manage →</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>

      <Modal open={showAdd} title="Register equipment" onClose={() => setShowAdd(false)} wide>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Equipment name"><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Category"><select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</select></Field>
          <Field label="Manufacturer"><input className="input" value={form.manufacturer} onChange={(e) => setForm({ ...form, manufacturer: e.target.value })} /></Field>
          <Field label="Model"><input className="input" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} /></Field>
          <Field label="Serial number"><input className="input" value={form.serial_number} onChange={(e) => setForm({ ...form, serial_number: e.target.value })} /></Field>
          <Field label="Status"><select className="input" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>{STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</select></Field>
          <Field label="Calibration due"><input className="input" type="date" value={form.calibration_due} onChange={(e) => setForm({ ...form, calibration_due: e.target.value })} /></Field>
          <Field label="Next maintenance"><input className="input" type="date" value={form.next_maintenance} onChange={(e) => setForm({ ...form, next_maintenance: e.target.value })} /></Field>
          <Field label="Assign to patient"><select className="input" value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })}><option value="">— unassigned —</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></Field>
          <Field label="Condition"><select className="input" value={form.condition} onChange={(e) => setForm({ ...form, condition: e.target.value })}><option>good</option><option>fair</option><option>poor</option></select></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowAdd(false)}>Cancel</Button><Button onClick={addEquipment} disabled={busy === 'add' || form.name.trim().length < 2}>{busy === 'add' ? 'Saving…' : 'Register equipment'}</Button></div>
      </Modal>

      <Modal open={!!detail} title={detail ? `${detail.code} · ${detail.name}` : ''} onClose={() => setDetail(null)} wide>
        {detail && (
          <div className="space-y-4">
            <div className="grid sm:grid-cols-3 gap-2 text-xs">
              {[['Status', <Badge tone={equipTone(detail.status)}>{humanize(detail.status)}</Badge>], ['Category', humanize(detail.category)], ['Manufacturer / model', `${detail.manufacturer || '—'} · ${detail.model || '—'}`],
                ['Serial', detail.serial_number], ['Calibration', `${detail.calibration_date || '—'} → due ${detail.calibration_due || '—'}`], ['Next maintenance', detail.next_maintenance || '—'], ['Last inspection', detail.last_inspection || '—'], ['Warranty end', detail.warranty_end || '—'], ['Condition', detail.condition]].map(([k, v]: any, i) => (
                <div key={i} className="rounded-lg bg-slate-50 border border-slate-100 p-2.5"><div className="text-[10px] uppercase tracking-wide text-slate-400">{k}</div><div className="mt-0.5 text-slate-700">{v}</div></div>
              ))}
            </div>
            {canEdit && (
              <div className="grid sm:grid-cols-2 gap-3 border-t border-slate-100 pt-3">
                <div className="rounded-xl border border-slate-200 p-3">
                  <div className="text-sm font-medium text-navy mb-2">Record service / inspection</div>
                  <div className="grid grid-cols-2 gap-2">
                    <Field label="Service type"><select className="input" value={svc.service_type} onChange={(e) => setSvc({ ...svc, service_type: e.target.value })}>{SERVICES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}</select></Field>
                    <Field label="Outcome"><select className="input" value={svc.outcome} onChange={(e) => setSvc({ ...svc, outcome: e.target.value })}><option value="passed">passed</option><option value="failed">failed</option><option value="resolved">resolved</option><option value="open">open</option></select></Field>
                  </div>
                  <div className="mt-2"><Field label="Notes"><input className="input" value={svc.notes} onChange={(e) => setSvc({ ...svc, notes: e.target.value })} placeholder="e.g. verified against reference instrument" /></Field></div>
                  <Button size="sm" className="mt-2" onClick={recordService} disabled={busy === 'svc'}>Record service</Button>
                </div>
                <div className="rounded-xl border border-slate-200 p-3 space-y-3">
                  <div><div className="text-sm font-medium text-navy mb-1">Patient assignment</div>
                    <select className="input" value={detail.patient_id || ''} onChange={(e) => assign(e.target.value)} disabled={busy === 'assign'}>
                      <option value="">— unassigned —</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
                    </select></div>
                  {roleIn('admin') && <Button variant="danger" size="sm" onClick={retire}>Retire equipment</Button>}
                  <div className="text-[11px] text-slate-400">Changes are written to the audit log. Service records are marked verified when entered by an authorised user.</div>
                </div>
              </div>
            )}
            <div>
              <div className="text-sm font-medium text-navy mb-2">Service history</div>
              {detail.services?.length === 0 ? <Empty title="No service records" /> : (
                <div className="table-wrap"><table className="w-full">
                  <thead><tr><th className="th">Date</th><th className="th">Service</th><th className="th">Outcome</th><th className="th">Verified</th><th className="th">Performed by</th><th className="th">Notes</th></tr></thead>
                  <tbody>{detail.services.map((s: any) => (
                    <tr key={s.id}><td className="td text-xs">{s.performed_at.slice(0, 10)}</td><td className="td text-xs">{humanize(s.service_type)}</td>
                      <td className="td"><Badge tone={s.outcome === 'passed' || s.outcome === 'resolved' ? 'green' : s.outcome === 'failed' ? 'red' : 'amber'}>{humanize(s.outcome)}</Badge></td>
                      <td className="td text-xs">{s.verified ? 'yes' : 'no'}</td><td className="td text-xs">{s.performed_by}</td><td className="td text-xs text-slate-500">{s.notes || '—'}</td></tr>))}
                  </tbody></table></div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
