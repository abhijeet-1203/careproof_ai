import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Activity, AlertTriangle, BrainCircuit, ClipboardList, HeartPulse, History, Pencil, Plus, ShieldCheck, UserX,
} from 'lucide-react'
import {
  CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, Tabs } from '../components/ui'
import { LEVEL_LABEL, fmtDate, fmtDateTime, gateTone, humanize, riskTone, round, scoreTone, sourceLabel } from '../utils'

const TABS = [
  { key: 'overview', label: 'Overview' }, { key: 'vitals', label: 'Vital Signs' }, { key: 'risk', label: 'Risk Assessment' },
  { key: 'careplan', label: 'Care Plan' }, { key: 'caregivers', label: 'Assigned Caregivers' }, { key: 'equipment', label: 'Equipment' },
  { key: 'incidents', label: 'Incidents' }, { key: 'outcomes', label: 'Patient Outcomes' },
]
const PARAMS = [
  { key: 'hr', label: 'Heart rate', unit: 'bpm' }, { key: 'spo2', label: 'SpO₂', unit: '%' },
  { key: 'sbp', label: 'Systolic BP', unit: 'mmHg' }, { key: 'dbp', label: 'Diastolic BP', unit: 'mmHg' },
  { key: 'temp', label: 'Temperature', unit: '°C' }, { key: 'rr', label: 'Respiratory rate', unit: '/min' },
  { key: 'glucose', label: 'Glucose', unit: 'mg/dL' },
]

export default function PatientDetail() {
  const { id } = useParams()
  const { user, roleIn } = useAuth()
  const [tab, setTab] = useState('overview')
  const [patient, setPatient] = useState<any>(null)
  const [vitals, setVitals] = useState<any>(null)
  const [risk, setRisk] = useState<any>(null)
  const [caregivers, setCaregivers] = useState<any>(null)
  const [equipment, setEquipment] = useState<any[]>([])
  const [incidents, setIncidents] = useState<any[]>([])
  const [outcomes, setOutcomes] = useState<any[]>([])
  const [alerts, setAlerts] = useState<any[]>([])
  const [assessment, setAssessment] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')

  const [vitalParam, setVitalParam] = useState('hr')
  const [vitalDays, setVitalDays] = useState(7)
  const [showVital, setShowVital] = useState(false)
  const [vitalForm, setVitalForm] = useState<any>({ hr: '', spo2: '', sbp: '', dbp: '', temp: '', rr: '', glucose: '' })
  const [vitalResult, setVitalResult] = useState<any>(null)
  const [editOpen, setEditOpen] = useState(false)
  const [editForm, setEditForm] = useState<any>({})
  const [outcomeOpen, setOutcomeOpen] = useState(false)
  const [outcomeForm, setOutcomeForm] = useState<any>({ satisfaction: 8, adverse_events: 0, unplanned_transfers: 0, readmissions: 0, care_plan_adherence_pct: 90, continuity_notes: '' })
  const [careForm, setCareForm] = useState<any>({ patient_id_verified: true, infection_prevention_followed: true, med_admin_documented: true, emergency_kit_checked: true, safety_checklist_pct: 100, documentation_complete: true })

  const load = () => {
    setError('')
    Promise.all([
      api.get(`/patients/${id}`), api.get(`/patients/${id}/vitals?days=30&mode=all`), api.get(`/patients/${id}/risk`),
      api.get(`/patients/${id}/caregivers`), api.get(`/patients/${id}/equipment`), api.get(`/patients/${id}/incidents`),
      api.get(`/patients/${id}/outcomes`), api.get(`/patients/${id}/alerts`), api.get(`/patients/${id}/assessment`),
    ]).then(([p, v, r, cg, eq, inc, out, al, as]) => {
      setPatient(p.data); setVitals(v.data); setRisk(r.data); setCaregivers(cg.data); setEquipment(eq.data);
      setIncidents(inc.data); setOutcomes(out.data); setAlerts(al.data); setAssessment(as.data.assessment)
    }).catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(() => { setLoading(true); load() }, [id])

  const flash = (m: string) => { setMsg(m); setTimeout(() => setMsg(''), 5000) }

  const runRisk = async () => {
    setBusy('risk'); try { const r = await api.post(`/risk/analyze/${id}`); flash(`Risk analysis complete: ${humanize(r.data.risk_level)} (score ${round(r.data.risk_score, 2)})`); load() }
    catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }
  const runCareproof = async () => {
    setBusy('cp'); try { const r = await api.post(`/careproof/assess/${id}`); flash(`CareProof assessment complete: ${r.data.total_score}/100 · gate ${r.data.gate_status.toUpperCase()}`); load() }
    catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }
  const submitVital = async () => {
    setBusy('vital'); setVitalResult(null)
    try {
      const body: any = { patient_id: Number(id) }
      for (const k of ['hr', 'spo2', 'sbp', 'dbp', 'temp', 'rr', 'glucose']) if (vitalForm[k] !== '') body[k] = Number(vitalForm[k])
      const r = await api.post(`/patients/${id}/vitals`, body)
      setVitalResult(r.data); setShowVital(false); setVitalForm({ hr: '', spo2: '', sbp: '', dbp: '', temp: '', rr: '', glucose: '' })
      load()
    } catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }
  const saveEdit = async () => {
    setBusy('edit')
    try {
      await api.patch(`/patients/${id}`, { ...editForm, age: editForm.age !== undefined ? Number(editForm.age) : undefined,
        conditions: typeof editForm.conditions === 'string' ? editForm.conditions.split(',').map((s: string) => s.trim()).filter(Boolean) : editForm.conditions })
      setEditOpen(false); flash('Patient updated'); load()
    } catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }
  const deactivate = async () => {
    if (!window.confirm('Deactivate this patient record? (soft delete — the record is kept, marked inactive/discharged)')) return
    try { await api.delete(`/patients/${id}`); flash('Patient deactivated'); load() } catch (e) { flash(errMsg(e)) }
  }
  const submitOutcome = async () => {
    setBusy('outcome')
    try {
      await api.post('/outcomes', { patient_id: Number(id), satisfaction: Number(outcomeForm.satisfaction), adverse_events: Number(outcomeForm.adverse_events),
        unplanned_transfers: Number(outcomeForm.unplanned_transfers), readmissions: Number(outcomeForm.readmissions),
        care_plan_adherence_pct: Number(outcomeForm.care_plan_adherence_pct), continuity_notes: outcomeForm.continuity_notes || null })
      setOutcomeOpen(false); flash('Outcome record added'); load()
    } catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }
  const submitCare = async () => {
    setBusy('care')
    try { await api.post(`/patients/${id}/care-records`, { patient_id: Number(id), ...careForm, safety_checklist_pct: Number(careForm.safety_checklist_pct) }); flash('Care documentation recorded') }
    catch (e) { flash(errMsg(e)) } finally { setBusy('') }
  }

  const chartData = useMemo(() => {
    if (!vitals?.readings) return []
    const cutoff = Date.now() - vitalDays * 86400000
    const last = vitals.readings.length ? new Date(vitals.readings[vitals.readings.length - 1].recorded_at).getTime() : Date.now()
    return vitals.readings.filter((r: any) => new Date(r.recorded_at).getTime() >= last - vitalDays * 86400000 && r[vitalParam] !== null)
      .map((r: any) => ({ t: r.recorded_at, value: r[vitalParam], label: r.simulated_label }))
  }, [vitals, vitalParam, vitalDays])

  if (loading) return <Loading label="Loading patient profile…" />
  if (error) return <ErrorBox error={error} onRetry={load} />
  if (!patient) return null
  const param = PARAMS.find((p) => p.key === vitalParam)!
  const latestRisk = risk?.assessments?.[0]
  const baselineVal = patient.baseline_vitals?.[vitalParam]

  return (
    <div className="space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-3">
        <div>
          <Link to="/patients" className="text-xs text-slate-500 hover:text-teal-700">← Patients</Link>
          <h1 className="text-xl sm:text-2xl font-bold text-navy mt-1">{patient.name}</h1>
          <div className="flex flex-wrap items-center gap-2 mt-1.5 text-xs text-slate-500">
            <span className="font-mono">{patient.code}</span><span>·</span><span>{patient.age} yrs · {humanize(patient.gender)}</span><span>·</span>
            <Badge tone={patient.monitoring_status === 'monitored' ? 'teal' : 'slate'}>{humanize(patient.monitoring_status)}</Badge>
            {!patient.is_active && <Badge tone="red">Inactive</Badge>}
            {latestRisk && <Badge tone={riskTone(latestRisk.risk_level)}>Risk: {humanize(latestRisk.risk_level)}</Badge>}
            {assessment && <Badge tone={gateTone(assessment.gate_status)}>CareProof {assessment.total_score} · {assessment.gate_status === 'blocked' ? 'Gate blocked' : 'Gate pass'}</Badge>}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {roleIn('admin', 'doctor', 'researcher') && <Button variant="outline" onClick={runRisk} disabled={busy === 'risk'}><BrainCircuit size={15} /> {busy === 'risk' ? 'Analysing…' : 'Run risk analysis'}</Button>}
          {roleIn('admin', 'doctor', 'researcher') && <Button variant="outline" onClick={runCareproof} disabled={busy === 'cp'}><ShieldCheck size={15} /> {busy === 'cp' ? 'Assessing…' : 'Run CareProof assessment'}</Button>}
          {roleIn('admin', 'doctor') && <Button variant="outline" onClick={() => { setEditForm({ name: patient.name, age: patient.age, conditions: (patient.conditions || []).join(', '), care_plan: patient.care_plan, monitoring_status: patient.monitoring_status, monitoring_frequency: patient.monitoring_frequency }); setEditOpen(true) }}><Pencil size={14} /> Edit</Button>}
          {roleIn('admin') && <Button variant="ghost" onClick={deactivate}><UserX size={14} /> Deactivate</Button>}
        </div>
      </div>
      {msg && <Note tone="teal">{msg}</Note>}
      {vitalResult && (
        <Note tone={vitalResult.early_warning?.level === 'urgent_escalation' ? 'red' : vitalResult.early_warning?.level === 'review_required' ? 'amber' : 'teal'}>
          <b>Observation recorded.</b> Early-warning level: <b>{LEVEL_LABEL[vitalResult.early_warning?.level] || vitalResult.early_warning?.level}</b>. {(vitalResult.early_warning?.reasons || []).join(' · ')}
          {vitalResult.early_warning?.level === 'urgent_escalation' && (
            <ul className="list-disc pl-4 mt-1.5 space-y-0.5">{vitalResult.early_warning.emergency_instructions.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          )}
        </Note>
      )}

      <Tabs tabs={TABS} value={tab} onChange={setTab} />

      {tab === 'overview' && (
        <div className="grid lg:grid-cols-3 gap-4">
          <Card title="Patient profile">
            <dl className="text-sm space-y-2">
              <div className="flex justify-between gap-3"><dt className="text-slate-500">Conditions</dt><dd className="text-right">{(patient.conditions || []).join(', ') || '—'}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-slate-500">Care start</dt><dd>{fmtDate(patient.start_date)}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-slate-500">Monitoring</dt><dd>{patient.monitoring_frequency} ({patient.readings_per_day}/day)</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-slate-500">Nurse</dt><dd>{patient.assigned_nurse_name || '—'}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-slate-500">Caregiver</dt><dd>{patient.assigned_caregiver_name || '—'}</dd></div>
              <div><dt className="text-slate-500 mb-0.5">Medical history</dt><dd className="text-slate-700 text-xs leading-relaxed">{patient.medical_history || '—'}</dd></div>
            </dl>
          </Card>
          <Card title="Baseline vital signs">
            <div className="grid grid-cols-3 gap-2">
              {PARAMS.map((p) => (
                <div key={p.key} className="rounded-xl bg-slate-50 border border-slate-100 p-2.5">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">{p.label}</div>
                  <div className="text-lg font-semibold text-navy">{patient.baseline_vitals?.[p.key] ?? '—'} <span className="text-[10px] font-normal text-slate-400">{p.unit}</span></div>
                </div>
              ))}
            </div>
          </Card>
          <div className="space-y-4">
            <Card title="Latest AI risk signal" actions={roleIn('admin', 'doctor', 'researcher') && <button className="text-xs text-teal-700 font-medium" onClick={runRisk}>Re-run</button>}>
              {latestRisk ? (
                <div className="space-y-1.5 text-sm">
                  <div className="flex items-center gap-2"><Badge tone={riskTone(latestRisk.risk_level)}>{LEVEL_LABEL[latestRisk.risk_level] || latestRisk.risk_level}</Badge>
                    <span className="text-xs text-slate-500">score {round(latestRisk.risk_score, 2)} · {fmtDateTime(latestRisk.assessed_at)}</span></div>
                  <div className="text-xs text-slate-600">Trend: <b className="capitalize">{latestRisk.trend_direction}</b> · Anomaly: <b>{latestRisk.is_anomaly ? 'flagged' : 'no'}</b> · Source: {sourceLabel(latestRisk.data_source)}</div>
                  <div className="text-[11px] text-slate-400">Decision-support signal — not a diagnosis.</div>
                  <button className="text-xs text-teal-700 font-medium hover:underline" onClick={() => setTab('risk')}>Open risk assessment →</button>
                </div>
              ) : <Empty title="Not assessed yet" hint="Run the risk analysis to generate a signal." />}
            </Card>
            <Card title="CareProof summary" actions={assessment && <Link className="text-xs text-teal-700 font-medium hover:underline" to={`/careproof/assessments/${assessment.id}`}>Open assessment →</Link>}>
              {assessment ? (
                <div className="space-y-1 text-sm">
                  <div className="flex items-baseline gap-2"><span className="text-2xl font-bold text-navy">{assessment.total_score}</span><span className="text-xs text-slate-500">/ 100 · evidence completeness {(assessment.evidence_completeness * 100).toFixed(0)}%</span></div>
                  <Badge tone={gateTone(assessment.gate_status)}>{assessment.gate_status === 'blocked' ? 'Critical safety gate BLOCKED' : 'Critical safety gates passed'}</Badge>
                  <div className="text-[11px] text-slate-500">{assessment.score_band}</div>
                </div>
              ) : <Empty title="No CareProof assessment yet" />}
            </Card>
          </div>
        </div>
      )}

      {tab === 'vitals' && (
        <div className="space-y-4">
          <Card title="Vital-sign time series" subtitle={`${vitals?.count || 0} observations loaded · baseline reference shown`}
            actions={<div className="flex gap-2 flex-wrap items-center">
              <select className="input py-1.5 text-xs w-40" value={vitalParam} onChange={(e) => setVitalParam(e.target.value)}>
                {PARAMS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
              </select>
              <select className="input py-1.5 text-xs w-24" value={vitalDays} onChange={(e) => setVitalDays(Number(e.target.value))}>
                <option value={3}>3 days</option><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option>
              </select>
              {roleIn('admin', 'doctor', 'nurse', 'caregiver') && <Button size="sm" onClick={() => setShowVital(true)}><Plus size={14} /> Add observation</Button>}
            </div>}>
            {chartData.length === 0 ? <Empty title="No observations for this parameter in the selected window" /> : (
              <div className="h-72">
                <ResponsiveContainer>
                  <LineChart data={chartData} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="t" tick={{ fontSize: 10 }} tickFormatter={(v) => fmtDateTime(v)} minTickGap={40} />
                    <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                    <Tooltip labelFormatter={(v) => fmtDateTime(v)} formatter={(v: any) => [`${v} ${param.unit}`, param.label]} />
                    {baselineVal !== undefined && baselineVal !== null && <ReferenceLine y={Number(baselineVal)} stroke="#94a3b8" strokeDasharray="5 4" label={{ value: `baseline ${baselineVal}`, fontSize: 10, fill: '#64748b' }} />}
                    <Line type="monotone" dataKey="value" stroke="#0d9488" strokeWidth={1.8} dot={{ r: 1.5 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
          <Card title="Recent observations" pad={false}>
            <div className="overflow-x-auto max-h-[480px]">
              <table className="w-full min-w-[980px]">
                <thead className="sticky top-0"><tr>
                  <th className="th">Recorded</th><th className="th">HR</th><th className="th">SpO₂</th><th className="th">SBP</th><th className="th">DBP</th>
                  <th className="th">Temp</th><th className="th">RR</th><th className="th">Glucose</th><th className="th">Source</th><th className="th">Quality</th><th className="th">Rule flag</th>
                </tr></thead>
                <tbody>
                  {[...(vitals?.readings || [])].reverse().slice(0, 60).map((r: any) => (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="td text-xs whitespace-nowrap">{fmtDateTime(r.recorded_at)}</td>
                      <td className="td">{r.hr ?? '—'}</td><td className="td">{r.spo2 ?? '—'}</td><td className="td">{r.sbp ?? '—'}</td><td className="td">{r.dbp ?? '—'}</td>
                      <td className="td">{r.temp ?? '—'}</td><td className="td">{r.rr ?? '—'}</td><td className="td">{r.glucose ?? '—'}</td>
                      <td className="td"><Badge tone={r.source === 'monitoring_record' ? 'slate' : r.source === 'device_stream' ? 'teal' : 'blue'}>{sourceLabel(r.source)}</Badge></td>
                      <td className="td">{r.quality_status !== 'valid' ? <Badge tone="amber">{humanize(r.quality_status)}</Badge> : <span className="text-xs text-slate-400">valid</span>}</td>
                      <td className="td">{r.simulated_label === 2 ? <Badge tone="red">Urgent</Badge> : r.simulated_label === 1 ? <Badge tone="amber">Review</Badge> : r.simulated_label === 0 ? <span className="text-xs text-slate-400">Normal</span> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Alerts for this patient" pad={false}>
            {alerts.length === 0 ? <Empty title="No alerts recorded for this patient" /> : (
              <div className="divide-y divide-slate-100 px-4">
                {alerts.slice(0, 12).map((a: any) => (
                  <div key={a.id} className="py-2.5 flex items-start gap-3">
                    <Badge tone={riskTone(a.level)}>{LEVEL_LABEL[a.level] || a.level}</Badge>
                    <div className="flex-1 min-w-0"><div className="text-sm text-slate-800">{a.title}</div><div className="text-[11px] text-slate-500">{a.reason}</div></div>
                    <div className="text-right shrink-0"><Badge tone={a.status === 'open' ? 'red' : a.status === 'acknowledged' ? 'amber' : 'green'}>{humanize(a.status)}</Badge>
                      <div className="text-[10px] text-slate-400 mt-0.5">{fmtDateTime(a.created_at)}</div></div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === 'risk' && (
        <div className="space-y-4">
          {!latestRisk ? <Card><Empty title="No risk assessment yet" hint="Use 'Run risk analysis' to score the latest observation window." /></Card> : (
            <>
              <div className="grid md:grid-cols-3 gap-4">
                <Card title="Latest assessment" subtitle={fmtDateTime(latestRisk.assessed_at)}>
                  <div className="flex items-center gap-2 mb-2"><Badge tone={riskTone(latestRisk.risk_level)}>{LEVEL_LABEL[latestRisk.risk_level] || latestRisk.risk_level}</Badge>
                    <span className="text-xs text-slate-500">model {latestRisk.model_version} · {sourceLabel(latestRisk.data_source)}</span></div>
                  <div className="text-3xl font-bold text-navy">{round(latestRisk.risk_score, 3)}<span className="text-xs font-normal text-slate-400 ml-1">risk score (0–1)</span></div>
                  <div className="mt-3 space-y-1.5">
                    {['normal', 'review', 'urgent'].map((k) => (
                      <div key={k}><div className="flex justify-between text-[11px] text-slate-500"><span className="capitalize">{k}</span><span>{(latestRisk.class_probabilities?.[k] * 100 || 0).toFixed(1)}%</span></div>
                        <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className={`h-full ${k === 'urgent' ? 'bg-rose-500' : k === 'review' ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${(latestRisk.class_probabilities?.[k] || 0) * 100}%` }} /></div></div>
                    ))}
                  </div>
                  <div className="mt-3 text-xs text-slate-500">IsolationForest anomaly: <b>{latestRisk.is_anomaly ? 'flagged' : 'not flagged'}</b> (decision score {round(latestRisk.anomaly_score, 3)})</div>
                </Card>
                <Card title="Trend & monitoring quality">
                  <div className="text-sm mb-2">Trend direction: <Badge tone={latestRisk.trend_direction === 'worsening' ? 'red' : latestRisk.trend_direction === 'improving' ? 'green' : 'slate'}>{latestRisk.trend_direction}</Badge></div>
                  {(latestRisk.trend_details?.flags || []).length === 0 ? <div className="text-xs text-slate-500">No concerning trend flags in the window.</div> : (
                    <ul className="text-xs space-y-1 mb-2">{latestRisk.trend_details.flags.map((f: any, i: number) => <li key={i}><b className="uppercase">{f.parameter}</b> {f.direction} · {f.slope_per_hour}/h · change {f.change} ({f.rule})</li>)}</ul>
                  )}
                  <div className="text-xs text-slate-600 mt-3">Missingness: {latestRisk.missingness?.observed ?? '—'} of {latestRisk.missingness?.expected ?? '—'} expected observations · gap {latestRisk.missingness?.max_gap_hours ?? '—'}h · delayed {(latestRisk.missingness?.delayed_ratio * 100 || 0).toFixed(0)}%</div>
                  <div className="flex flex-wrap gap-1 mt-1.5">{(latestRisk.missingness?.flags || []).length === 0 ? <span className="text-xs text-slate-400">No monitoring quality flags</span> : latestRisk.missingness.flags.map((f: string) => <Badge key={f} tone="amber">{humanize(f)}</Badge>)}</div>
                </Card>
                <Card title="Why this signal? (top factors)" subtitle="SHAP contributions for the predicted class">
                  {(latestRisk.top_factors || []).length === 0 ? <div className="text-xs text-slate-500">No factor explanations stored for this assessment.</div> : (
                    <div className="space-y-1.5">
                      {latestRisk.top_factors.slice(0, 6).map((f: any, i: number) => (
                        <div key={i} className="flex items-center justify-between gap-2 text-xs">
                          <span className="text-slate-700">{f.label}</span>
                          <span className={`font-medium ${f.contribution > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>{f.contribution > 0 ? '+' : ''}{f.contribution} <span className="text-slate-400 font-normal">(value {f.value})</span></span>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="text-[11px] text-slate-400 mt-2">Decision-support signal — not a diagnosis.</div>
                </Card>
              </div>
              <Card title="Assessment history" pad={false}>
                <div className="overflow-x-auto"><table className="w-full min-w-[700px]">
                  <thead><tr><th className="th">Assessed</th><th className="th">Risk level</th><th className="th">Risk score</th><th className="th">Anomaly</th><th className="th">Trend</th><th className="th">Source</th></tr></thead>
                  <tbody>{risk.assessments.map((r: any) => (
                    <tr key={r.id}><td className="td text-xs">{fmtDateTime(r.assessed_at)}</td><td className="td"><Badge tone={riskTone(r.risk_level)}>{humanize(r.risk_level)}</Badge></td><td className="td">{round(r.risk_score, 3)}</td><td className="td">{r.is_anomaly ? 'yes' : 'no'}</td><td className="td capitalize">{r.trend_direction}</td><td className="td text-xs text-slate-500">{sourceLabel(r.data_source)}</td></tr>
                  ))}</tbody></table></div>
              </Card>
            </>
          )}
        </div>
      )}

      {tab === 'careplan' && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Card title="Care plan">
            <p className="text-sm text-slate-700 leading-relaxed">{patient.care_plan || 'No care plan recorded.'}</p>
            <div className="mt-4 flex flex-wrap gap-1.5">{(patient.required_equipment || []).length === 0 ? <span className="text-xs text-slate-400">No equipment requirement recorded.</span> : (patient.required_equipment || []).map((e: string) => <Badge key={e} tone="blue">{humanize(e)}</Badge>)}</div>
          </Card>
          {roleIn('admin', 'doctor', 'nurse', 'caregiver') && (
            <Card title="Record care documentation" subtitle="Evidence used by the Patient Safety and Monitoring pillars">
              <div className="grid sm:grid-cols-2 gap-2 text-sm">
                {([
                  ['patient_id_verified', 'Patient identity verified'], ['infection_prevention_followed', 'Infection prevention followed'],
                  ['med_admin_documented', 'Medication administration documented'], ['emergency_kit_checked', 'Emergency kit checked'],
                  ['documentation_complete', 'Documentation complete'],
                ] as const).map(([k, label]) => (
                  <label key={k} className="flex items-center gap-2 text-slate-700"><input type="checkbox" className="h-4 w-4 accent-teal-600" checked={!!careForm[k]} onChange={(e) => setCareForm({ ...careForm, [k]: e.target.checked })} /> {label}</label>
                ))}
              </div>
              <div className="mt-3 max-w-xs"><Field label="Safety checklist %"><input className="input" type="number" min={0} max={100} value={careForm.safety_checklist_pct} onChange={(e) => setCareForm({ ...careForm, safety_checklist_pct: e.target.value })} /></Field></div>
              <Button className="mt-3" onClick={submitCare} disabled={busy === 'care'}><ClipboardList size={15} /> {busy === 'care' ? 'Saving…' : 'Save care documentation'}</Button>
            </Card>
          )}
        </div>
      )}

      {tab === 'caregivers' && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Card title="Assigned caregiver competency" subtitle={caregivers?.caregiver ? `${caregivers.caregiver.code} · ${caregivers.caregiver.name} (${caregivers.caregiver.role})` : ''}>
            {!caregivers?.caregiver ? <Empty title="No caregiver assigned" /> : (
              <>
                <div className="flex items-baseline gap-2 mb-3"><span className="text-3xl font-bold text-navy">{caregivers.caregiver.competency_score}</span><span className="text-xs text-slate-500">/100 · validated practical: {caregivers.caregiver.validated_practical_categories}/9 categories · training current {caregivers.caregiver.training_current_categories}/9</span></div>
                <div className="table-wrap"><table className="w-full">
                  <thead><tr><th className="th">Category</th><th className="th">Theory</th><th className="th">Practical</th><th className="th">Validated</th><th className="th">Training</th><th className="th">Score</th></tr></thead>
                  <tbody>{caregivers.caregiver.categories.map((c: any) => (
                    <tr key={c.category}><td className="td text-xs">{c.label}</td><td className="td text-xs">{c.theory_score ?? '—'}</td><td className="td text-xs">{c.practical_score ?? '—'}</td>
                      <td className="td">{c.practical_validated ? <Badge tone="green">yes</Badge> : <Badge tone="amber">no</Badge>}</td>
                      <td className="td">{c.training_current ? 'current' : <Badge tone="amber">expired</Badge>}</td><td className="td text-xs font-medium">{c.score}</td></tr>))}
                  </tbody></table></div>
                <div className="text-[11px] text-slate-400 mt-2">{caregivers.caregiver.method_note}</div>
              </>
            )}
          </Card>
          <Card title="Assigned nurse">
            {caregivers?.nurse ? <div className="text-sm"><div className="font-medium text-navy">{caregivers.nurse.name}</div><div className="text-xs text-slate-500">{caregivers.nurse.email} · {humanize(caregivers.nurse.role)}</div></div> : <Empty title="No nurse assigned" />}
          </Card>
        </div>
      )}

      {tab === 'equipment' && (
        <Card title="Assigned equipment" pad={false}>
          {equipment.length === 0 ? <Empty title="No equipment assigned or registered for this patient" /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[760px]">
              <thead><tr><th className="th">Code</th><th className="th">Device</th><th className="th">Manufacturer / Model</th><th className="th">Status</th><th className="th">Calibration due</th><th className="th">Next maintenance</th><th className="th">Last inspection</th></tr></thead>
              <tbody>{equipment.map((e: any) => (
                <tr key={e.id}><td className="td font-mono text-xs">{e.code}</td><td className="td">{e.name}</td><td className="td text-xs">{e.manufacturer} · {e.model}</td>
                  <td className="td"><Badge tone={e.status === 'operational' ? 'green' : e.status === 'under_repair' ? 'red' : 'amber'}>{humanize(e.status)}</Badge></td>
                  <td className="td text-xs">{e.calibration_due ?? '—'}</td><td className="td text-xs">{e.next_maintenance ?? '—'}</td><td className="td text-xs">{e.last_inspection ?? '—'}</td></tr>))}
              </tbody></table></div>
          )}
        </Card>
      )}

      {tab === 'incidents' && (
        <Card title="Incidents" pad={false}>
          {incidents.length === 0 ? <Empty title="No incidents reported for this patient" /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[860px]">
              <thead><tr><th className="th">Code</th><th className="th">Category</th><th className="th">Severity</th><th className="th">Occurred</th><th className="th">Status</th><th className="th">Description</th><th className="th">Root cause</th></tr></thead>
              <tbody>{incidents.map((i: any) => (
                <tr key={i.id}><td className="td font-mono text-xs">{i.code}</td><td className="td text-xs">{humanize(i.category)}</td>
                  <td className="td"><Badge tone={riskTone(i.severity)}>{humanize(i.severity)}</Badge></td><td className="td text-xs">{fmtDateTime(i.occurred_at)}</td>
                  <td className="td"><Badge tone={i.escalation_status === 'closed' || i.escalation_status === 'resolved' ? 'green' : 'amber'}>{humanize(i.escalation_status)}</Badge></td>
                  <td className="td text-xs max-w-[260px]">{i.description}</td><td className="td text-xs max-w-[200px]">{i.root_cause || '—'}</td></tr>))}
              </tbody></table></div>
          )}
        </Card>
      )}

      {tab === 'outcomes' && (
        <Card title="Patient outcomes & experience" actions={roleIn('admin', 'doctor') && <Button size="sm" onClick={() => setOutcomeOpen(true)}><Plus size={14} /> Add outcome record</Button>} pad={false}>
          {outcomes.length === 0 ? <Empty title="No outcome records yet" /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[760px]">
              <thead><tr><th className="th">Period</th><th className="th">Satisfaction /10</th><th className="th">Adverse events</th><th className="th">Unplanned transfers</th><th className="th">Readmissions</th><th className="th">Care-plan adherence</th><th className="th">Notes</th></tr></thead>
              <tbody>{outcomes.map((o: any) => (
                <tr key={o.id}><td className="td text-xs">{o.period_start} → {o.period_end}</td><td className="td">{o.satisfaction}</td><td className="td">{o.adverse_events}</td>
                  <td className="td">{o.unplanned_transfers}</td><td className="td">{o.readmissions}</td><td className="td">{o.care_plan_adherence_pct}%</td><td className="td text-xs text-slate-500">{o.continuity_notes || '—'}</td></tr>))}
              </tbody></table></div>
          )}
        </Card>
      )}

      {/* ---------- modals ---------- */}
      <Modal open={showVital} title="Add clinical observation" onClose={() => setShowVital(false)}>
        <div className="grid grid-cols-2 gap-3">
          {PARAMS.map((p) => (
            <Field key={p.key} label={`${p.label} (${p.unit})`}>
              <input className="input" type="number" step="0.1" value={vitalForm[p.key]} onChange={(e) => setVitalForm({ ...vitalForm, [p.key]: e.target.value })} placeholder="optional" />
            </Field>
          ))}
        </div>
        <Note tone="teal">Clinician-entered observation. The reading is validated, scored by the operational early-warning rules and the risk model, and tagged as a clinician entry.</Note>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowVital(false)}>Cancel</Button>
          <Button onClick={submitVital} disabled={busy === 'vital' || PARAMS.every((p) => vitalForm[p.key] === '')}>{busy === 'vital' ? 'Recording…' : 'Record observation'}</Button></div>
      </Modal>

      <Modal open={editOpen} title="Edit patient" onClose={() => setEditOpen(false)}>
        <div className="space-y-3">
          <Field label="Name"><input className="input" value={editForm.name || ''} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Age"><input className="input" type="number" value={editForm.age ?? ''} onChange={(e) => setEditForm({ ...editForm, age: e.target.value })} /></Field>
            <Field label="Monitoring status"><select className="input" value={editForm.monitoring_status || 'monitored'} onChange={(e) => setEditForm({ ...editForm, monitoring_status: e.target.value })}><option value="monitored">monitored</option><option value="paused">paused</option><option value="discharged">discharged</option></select></Field>
          </div>
          <Field label="Conditions (comma separated)"><input className="input" value={editForm.conditions || ''} onChange={(e) => setEditForm({ ...editForm, conditions: e.target.value })} /></Field>
          <Field label="Care plan"><textarea className="input" rows={3} value={editForm.care_plan || ''} onChange={(e) => setEditForm({ ...editForm, care_plan: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setEditOpen(false)}>Cancel</Button><Button onClick={saveEdit} disabled={busy === 'edit'}>{busy === 'edit' ? 'Saving…' : 'Save changes'}</Button></div>
      </Modal>

      <Modal open={outcomeOpen} title="Add outcome record" onClose={() => setOutcomeOpen(false)}>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Satisfaction (0–10)"><input className="input" type="number" min={0} max={10} step="0.1" value={outcomeForm.satisfaction} onChange={(e) => setOutcomeForm({ ...outcomeForm, satisfaction: e.target.value })} /></Field>
          <Field label="Care-plan adherence %"><input className="input" type="number" min={0} max={100} value={outcomeForm.care_plan_adherence_pct} onChange={(e) => setOutcomeForm({ ...outcomeForm, care_plan_adherence_pct: e.target.value })} /></Field>
          <Field label="Adverse events"><input className="input" type="number" min={0} value={outcomeForm.adverse_events} onChange={(e) => setOutcomeForm({ ...outcomeForm, adverse_events: e.target.value })} /></Field>
          <Field label="Unplanned transfers"><input className="input" type="number" min={0} value={outcomeForm.unplanned_transfers} onChange={(e) => setOutcomeForm({ ...outcomeForm, unplanned_transfers: e.target.value })} /></Field>
          <Field label="Readmissions"><input className="input" type="number" min={0} value={outcomeForm.readmissions} onChange={(e) => setOutcomeForm({ ...outcomeForm, readmissions: e.target.value })} /></Field>
          <div className="col-span-2"><Field label="Continuity notes"><textarea className="input" rows={2} value={outcomeForm.continuity_notes} onChange={(e) => setOutcomeForm({ ...outcomeForm, continuity_notes: e.target.value })} /></Field></div>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setOutcomeOpen(false)}>Cancel</Button><Button onClick={submitOutcome} disabled={busy === 'outcome'}>Save outcome</Button></div>
      </Modal>
    </div>
  )
}
