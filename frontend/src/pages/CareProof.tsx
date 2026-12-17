import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Play, Save, ShieldCheck } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Loading, Note, PageHeader, StatCard } from '../components/ui'
import { fmtDateTime, gateTone, humanize } from '../utils'

const PILLAR_COLORS: Record<string, string> = { SAF: '#0d9488', EQP: '#2563eb', CRG: '#7c3aed', MON: '#0891b2', OUT: '#059669' }

export default function CareProof() {
  const { roleIn } = useAuth()
  const isAdmin = roleIn('admin')
  const [summary, setSummary] = useState<any>(null)
  const [assessments, setAssessments] = useState<any[]>([])
  const [config, setConfig] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get('/careproof/summary'), api.get('/careproof/assessments?limit=120'), api.get('/careproof/config')])
      .then(([s, a, c]) => { setSummary(s.data); setAssessments(a.data); setConfig(JSON.parse(JSON.stringify(c.data))) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])

  const assessAll = async () => {
    setBusy('all'); setMsg('')
    try { const r = await api.post('/careproof/assess-all'); setMsg(`CareProof assessments recomputed for ${r.data.assessed} patients.`); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const saveConfig = async () => {
    setBusy('save'); setMsg('')
    try {
      await api.put('/careproof/config', {
        pillars: config.pillars.map((p: any) => ({ code: p.code, weight: Number(p.weight) })),
        indicators: config.indicators.map((i: any) => ({ code: i.code, weight: Number(i.weight), required_performance: Number(i.required_performance), critical: !!i.critical, active: !!i.active })),
      })
      setMsg('CareProof standard configuration saved. Re-run assessments to apply the new weights or thresholds.')
      load()
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const upd = (kind: string, idx: number, field: string, value: any) => {
    const next = { ...config }
    next[kind][idx] = { ...next[kind][idx], [field]: value }
    setConfig(next)
  }

  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={load} />
  const s = summary || {}
  const pillarData = (s.pillar_averages || []).map((p: any) => ({ name: p.code, label: p.name, value: p.mean_pct }))

  return (
    <div className="space-y-4">
      <PageHeader title="CareProof Standard" subtitle="Evidence-based 100-point quality assessment across five pillars with configurable weights, inverse scoring for negative indicators, missing-evidence = 0 and critical safety gates. Proposed framework — not a certification."
        actions={<>
          {roleIn('admin', 'doctor', 'researcher') && <Button onClick={assessAll} disabled={busy === 'all'}><Play size={15} /> {busy === 'all' ? 'Assessing…' : 'Assess all patients'}</Button>}
        </>} />
      {msg && <Note tone="teal">{msg}</Note>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Patients assessed" value={s.assessed_patients ?? 0} icon={ShieldCheck} tone="navy" sub="Latest assessment per patient" />
        <StatCard label="Mean CareProof score" value={s.avg_score ?? 0} tone="teal" sub="Out of 100 · proposed framework" />
        <StatCard label="Critical safety gate blocked" value={s.distribution?.blocked ?? 0} tone="red" sub="A high average cannot conceal a critical failure" />
        <StatCard label="Mean evidence completeness" value={`${s.avg_evidence_completeness ?? 0}%`} tone="blue" sub="Share of applicable indicator weight with evidence" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Pillar performance" subtitle="Mean achieved % per pillar across latest assessments">
          <div className="h-60">
            <ResponsiveContainer>
              <BarChart data={pillarData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v: any) => [`${v}%`, 'Mean achieved']} />
                <Bar dataKey="value" radius={[6, 6, 0, 0]}>{pillarData.map((p: any) => <Cell key={p.code} fill={PILLAR_COLORS[p.code] || '#0d9488'} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Provisional score bands" subtitle="Gate-passed patients by score band (not a certification)">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {Object.entries(s.distribution || {}).filter(([k]) => k !== 'blocked').map(([k, v]: any) => (
              <div key={k} className="rounded-xl bg-slate-50 border border-slate-100 p-3"><div className="text-xs text-slate-500">{k}</div><div className="text-2xl font-bold text-navy">{v}</div></div>
            ))}
            <div className="rounded-xl bg-rose-50 border border-rose-100 p-3"><div className="text-xs text-rose-600">Gate blocked</div><div className="text-2xl font-bold text-rose-700">{s.distribution?.blocked ?? 0}</div></div>
          </div>
          <div className="text-xs text-slate-500 mt-3 leading-relaxed">{config?.disclaimer}</div>
        </Card>
      </div>

      <Card title="Assessment history" subtitle="Latest assessments first — open one for pillar, indicator, evidence and recommendation detail" pad={false}>
        {assessments.length === 0 ? <Empty title="No assessments yet" /> : (
          <div className="overflow-x-auto max-h-[520px]"><table className="w-full min-w-[860px]">
            <thead className="sticky top-0"><tr><th className="th">Patient</th><th className="th">Assessed</th><th className="th">CareProof score</th><th className="th">Gate</th><th className="th">Evidence completeness</th><th className="th">Provisional interpretation</th><th className="th"></th></tr></thead>
            <tbody>{assessments.map((a: any) => (
              <tr key={a.id} className="hover:bg-slate-50">
                <td className="td"><Link to={`/patients/${a.patient_id}`} className="font-medium text-navy hover:underline">{a.patient_code || ('#' + a.patient_id)}</Link></td>
                <td className="td text-xs whitespace-nowrap">{fmtDateTime(a.assessed_at)}</td>
                <td className="td font-semibold">{a.total_score}</td>
                <td className="td"><Badge tone={gateTone(a.gate_status)}>{a.gate_status === 'blocked' ? 'Blocked' : 'Pass'}</Badge>{a.critical_failures_count > 0 && <span className="text-[11px] text-rose-600 ml-1">{a.critical_failures_count} critical</span>}</td>
                <td className="td text-xs">{(a.evidence_completeness * 100).toFixed(0)}%</td>
                <td className="td text-xs text-slate-600 max-w-[280px]">{a.score_band}</td>
                <td className="td text-right"><Link to={`/careproof/assessments/${a.id}`} className="text-xs font-medium text-teal-700 hover:underline">Open →</Link></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>

      {config && (
        <Card title="CareProof Standard configuration" subtitle={isAdmin ? 'Weights, required performance and critical flags are editable by administrators. Changes apply to new assessments.' : 'Read-only view — only administrators can change the standard.'}
          actions={isAdmin && <Button onClick={saveConfig} disabled={busy === 'save'}><Save size={15} /> {busy === 'save' ? 'Saving…' : 'Save standard'}</Button>}>
          <div className="grid lg:grid-cols-2 gap-5">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">Pillars (default 20 points each)</div>
              <div className="space-y-2">
                {config.pillars.map((p: any, i: number) => (
                  <div key={p.code} className="rounded-xl border border-slate-200 p-3 flex items-start gap-3">
                    <span className="h-8 w-8 rounded-lg text-white flex items-center justify-center text-[11px] font-bold" style={{ background: PILLAR_COLORS[p.code] || '#0d9488' }}>{p.code}</span>
                    <div className="flex-1 min-w-0"><div className="text-sm font-medium text-navy">{p.name}</div><div className="text-[11px] text-slate-500">{p.description}</div></div>
                    <div className="w-24"><label className="label">Weight</label><input className="input py-1" type="number" min={1} max={100} value={p.weight} disabled={!isAdmin} onChange={(e) => upd('pillars', i, 'weight', e.target.value)} /></div>
                  </div>
                ))}
              </div>
              <div className="text-[11px] text-slate-500 mt-2">Sum of pillar weights: {config.pillars.reduce((a: number, p: any) => a + Number(p.weight || 0), 0)} / 100</div>
            </div>
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">Indicators ({config.indicators.length})</div>
              <div className="overflow-x-auto max-h-[430px] border border-slate-200 rounded-xl">
                <table className="w-full min-w-[520px]">
                  <thead className="sticky top-0"><tr><th className="th">Code</th><th className="th">Indicator</th><th className="th">Weight</th><th className="th">Required</th><th className="th">Critical</th><th className="th">Active</th></tr></thead>
                  <tbody>{config.indicators.map((ind: any, i: number) => (
                    <tr key={ind.code}>
                      <td className="td text-[11px] font-mono">{ind.code}<div className="text-slate-400">{ind.orientation === 'negative' ? 'inverse' : 'standard'}</div></td>
                      <td className="td text-xs">{ind.name}<div className="text-[10px] text-slate-400">{ind.unit}</div></td>
                      <td className="td"><input className="input py-1 w-16" type="number" step="0.5" value={ind.weight} disabled={!isAdmin} onChange={(e) => upd('indicators', i, 'weight', e.target.value)} /></td>
                      <td className="td"><input className="input py-1 w-20" type="number" step="0.05" value={ind.required_performance} disabled={!isAdmin} onChange={(e) => upd('indicators', i, 'required_performance', e.target.value)} /></td>
                      <td className="td"><input type="checkbox" className="h-4 w-4 accent-rose-600" checked={!!ind.critical} disabled={!isAdmin} onChange={(e) => upd('indicators', i, 'critical', e.target.checked)} /></td>
                      <td className="td"><input type="checkbox" className="h-4 w-4 accent-teal-600" checked={!!ind.active} disabled={!isAdmin} onChange={(e) => upd('indicators', i, 'active', e.target.checked)} /></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </div>
          </div>
          <div className="text-[11px] text-slate-400 mt-3">{config.methodology_version} · {humanize('missing evidence scores 0 · not-applicable indicators excluded with pillar weight redistributed · critical indicator below 50% of weight blocks the provisional band')}</div>
        </Card>
      )}
    </div>
  )
}
