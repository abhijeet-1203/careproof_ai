import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { GraduationCap, Plus } from 'lucide-react'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, PageHeader, StatCard } from '../components/ui'
import { fmtDateTime, humanize } from '../utils'

const CATS = ['basic_patient_care', 'infection_prevention', 'vital_signs', 'medication_safety', 'emergency_response', 'equipment_operation', 'patient_communication', 'clinical_documentation', 'privacy_confidentiality']

export default function Caregivers() {
  const { roleIn } = useAuth()
  const canAssess = roleIn('admin', 'doctor')
  const [rows, setRows] = useState<any[]>([])
  const [summary, setSummary] = useState<any>(null)
  const [detail, setDetail] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<any>({ name: '', role: 'caregiver', experience_years: 2 })
  const [assess, setAssess] = useState<any>({ category: 'vital_signs', method: 'theory_quiz', score: 80, assessor_name: '', assessor_qualification: '', is_validated: false, expires_at: '' })
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get('/caregivers'), api.get('/caregivers/summary')]).then(([a, s]) => { setRows(a.data); setSummary(s.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])
  const openDetail = async (id: number) => { try { const r = await api.get(`/caregivers/${id}`); setDetail(r.data) } catch (e) { setMsg(errMsg(e)) } }
  const refreshDetail = async (id: number) => { await load(); await openDetail(id) }

  const addCaregiver = async () => {
    setBusy('add')
    try { await api.post('/caregivers', { ...form, experience_years: Number(form.experience_years) }); setShowAdd(false); setForm({ name: '', role: 'caregiver', experience_years: 2 }); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const submitAssessment = async () => {
    if (!detail) return
    setBusy('assess')
    try {
      const body: any = { category: assess.category, method: assess.method, score: Number(assess.score), assessor_name: assess.assessor_name || null, assessor_qualification: assess.assessor_qualification || null, is_validated: !!assess.is_validated, expires_at: assess.expires_at || null }
      await api.post(`/caregivers/${detail.id}/assessments`, body)
      setMsg('Assessment recorded'); refreshDetail(detail.id)
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }

  if (loading) return <Loading />
  return (
    <div className="space-y-4">
      <PageHeader title="Caregivers & Nurses" subtitle="Competency = 40% theory + 60% validated practical assessment (only current practical assessments validated by a qualified assessor count). Theory scores alone are not treated as practical competence."
        actions={roleIn('admin') && <Button onClick={() => setShowAdd(true)}><Plus size={15} /> Add caregiver</Button>} />
      {msg && <Note tone="teal">{msg}</Note>}
      {error && <ErrorBox error={error} onRetry={load} />}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Caregivers & nurses" value={summary?.total ?? 0} icon={GraduationCap} tone="navy" sub={`${summary?.active ?? 0} active`} />
        <StatCard label="Mean competency score" value={summary?.mean_competency ?? 0} tone="teal" sub="Out of 100 across 9 categories" />
        <StatCard label="Fully validated practical" value={`${summary?.fully_validated_practical ?? 0}/${summary?.total ?? 0}`} tone="blue" sub="All 9 categories have validated practical assessment" />
        <StatCard label="Open competency gaps" value={summary?.total_gaps ?? 0} tone="amber" sub="Missing/expired training, practical or low theory" />
      </div>

      <Card pad={false}>
        {rows.length === 0 ? <Empty title="No caregivers registered" /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[940px]">
            <thead><tr><th className="th">Code</th><th className="th">Name</th><th className="th">Role</th><th className="th">Experience</th><th className="th">Competency</th><th className="th">Validated practical</th><th className="th">Training current</th><th className="th">Theory avg</th><th className="th">Gaps</th><th className="th">Patients</th></tr></thead>
            <tbody>{rows.map((c) => (
              <tr key={c.id} className="hover:bg-slate-50 cursor-pointer" onClick={() => openDetail(c.id)}>
                <td className="td font-mono text-xs">{c.code}</td>
                <td className="td font-medium text-navy">{c.name}</td>
                <td className="td text-xs capitalize">{humanize(c.role)}</td>
                <td className="td text-xs">{c.experience_years} yrs</td>
                <td className="td"><div className="flex items-center gap-2"><span className="font-semibold">{c.competency_score}</span><span className="text-slate-300">/100</span>
                  <div className="h-1.5 w-16 bg-slate-100 rounded-full overflow-hidden"><div className={`h-full ${c.competency_score >= 85 ? 'bg-emerald-500' : c.competency_score >= 65 ? 'bg-teal-500' : c.competency_score >= 50 ? 'bg-amber-500' : 'bg-rose-500'}`} style={{ width: `${c.competency_score}%` }} /></div></div></td>
                <td className="td text-xs">{c.validated_practical_categories}/9</td>
                <td className="td text-xs">{c.training_current_categories}/9</td>
                <td className="td text-xs">{c.theory_avg}</td>
                <td className="td">{c.gaps > 0 ? <Badge tone="amber">{c.gaps}</Badge> : <Badge tone="green">none</Badge>}</td>
                <td className="td text-xs">{c.assigned_patients}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>

      <Modal open={showAdd} title="Add caregiver" onClose={() => setShowAdd(false)}>
        <div className="space-y-3">
          <Field label="Name"><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Role"><select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="caregiver">Caregiver</option><option value="nurse">Nurse</option><option value="physiotherapist">Physiotherapist</option></select></Field>
            <Field label="Experience (years)"><input className="input" type="number" step="0.5" value={form.experience_years} onChange={(e) => setForm({ ...form, experience_years: e.target.value })} /></Field>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowAdd(false)}>Cancel</Button><Button onClick={addCaregiver} disabled={busy === 'add' || form.name.trim().length < 2}>Add caregiver</Button></div>
      </Modal>

      <Modal open={!!detail} title={detail ? `${detail.code} · ${detail.name}` : ''} onClose={() => setDetail(null)} wide>
        {detail && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <div><div className="text-3xl font-bold text-navy">{detail.competency_score}<span className="text-sm font-normal text-slate-400">/100</span></div><div className="text-[11px] text-slate-500">mean competency across 9 categories</div></div>
              <Badge tone="slate">{humanize(detail.role)}</Badge><Badge tone={detail.status === 'active' ? 'green' : 'slate'}>{humanize(detail.status)}</Badge>
              <span className="text-xs text-slate-500">{detail.experience_years} yrs experience · qualifications verified {detail.qualifications_verified}/{detail.qualifications?.length || 0} · theory avg {detail.theory_avg} · validated practical avg {detail.practical_validated_avg ?? '—'}</span>
            </div>
            <div className="grid md:grid-cols-2 gap-4">
              <div className="table-wrap"><table className="w-full">
                <thead><tr><th className="th">Category</th><th className="th">Theory</th><th className="th">Practical</th><th className="th">Validated</th><th className="th">Training</th><th className="th">Score</th></tr></thead>
                <tbody>{detail.categories.map((c: any) => (
                  <tr key={c.category}><td className="td text-xs">{c.label}</td><td className="td text-xs">{c.theory_score ?? '—'}</td>
                    <td className="td text-xs">{c.practical_score ?? '—'}{c.practical_expired && <span className="text-rose-500"> expired</span>}</td>
                    <td className="td">{c.practical_validated ? <Badge tone="green">validated</Badge> : <Badge tone="amber">no</Badge>}</td>
                    <td className="td">{c.training_current ? <Badge tone="green">current</Badge> : <Badge tone="amber">expired</Badge>}</td>
                    <td className="td text-xs font-semibold">{c.score}</td></tr>))}
                </tbody></table></div>
              <div className="space-y-3">
                <div className="rounded-xl border border-slate-200 p-3">
                  <div className="text-sm font-medium text-navy mb-1">Competency gaps ({detail.gaps.length})</div>
                  {detail.gaps.length === 0 ? <div className="text-xs text-slate-500">No gaps recorded.</div> : (
                    <ul className="text-xs space-y-1 max-h-40 overflow-y-auto">{detail.gaps.slice(0, 20).map((g: any, i: number) => <li key={i}><b>{g.label}</b> — {g.recommendation}</li>)}</ul>
                  )}
                </div>
                {canAssess && (
                  <div className="rounded-xl border border-slate-200 p-3">
                    <div className="text-sm font-medium text-navy mb-2">Record assessment</div>
                    <div className="grid grid-cols-2 gap-2">
                      <Field label="Category"><select className="input" value={assess.category} onChange={(e) => setAssess({ ...assess, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</select></Field>
                      <Field label="Method"><select className="input" value={assess.method} onChange={(e) => setAssess({ ...assess, method: e.target.value })}><option value="theory_quiz">Theory quiz</option><option value="practical_assessment">Practical assessment</option></select></Field>
                      <Field label="Score (0–100)"><input className="input" type="number" min={0} max={100} value={assess.score} onChange={(e) => setAssess({ ...assess, score: e.target.value })} /></Field>
                      <Field label="Expires (optional)"><input className="input" type="date" value={assess.expires_at} onChange={(e) => setAssess({ ...assess, expires_at: e.target.value })} /></Field>
                      <Field label="Assessor name"><input className="input" value={assess.assessor_name} onChange={(e) => setAssess({ ...assess, assessor_name: e.target.value })} /></Field>
                      <Field label="Assessor qualification"><input className="input" value={assess.assessor_qualification} onChange={(e) => setAssess({ ...assess, assessor_qualification: e.target.value })} placeholder="required to validate" /></Field>
                    </div>
                    {assess.method === 'practical_assessment' && <label className="flex items-center gap-2 text-xs text-slate-700 mt-2"><input type="checkbox" className="h-4 w-4 accent-teal-600" checked={!!assess.is_validated} onChange={(e) => setAssess({ ...assess, is_validated: e.target.checked })} /> Validated by a qualified assessor</label>}
                    <Button size="sm" className="mt-2" onClick={submitAssessment} disabled={busy === 'assess'}>Save assessment</Button>
                  </div>
                )}
                <div className="rounded-xl border border-slate-200 p-3">
                  <div className="text-sm font-medium text-navy mb-1">Assigned patients ({detail.assigned_patients?.length || 0})</div>
                  <div className="flex flex-wrap gap-1.5">{detail.assigned_patients?.map((p: any) => <Link key={p.id} to={`/patients/${p.id}`} className="text-[11px] rounded-full bg-slate-100 px-2 py-0.5 text-slate-600 hover:bg-teal-50 hover:text-teal-700">{p.code}</Link>)}</div>
                </div>
              </div>
            </div>
            <div className="text-[11px] text-slate-400">{detail.method_note}</div>
          </div>
        )}
      </Modal>
    </div>
  )
}
