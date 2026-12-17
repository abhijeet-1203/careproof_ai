import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BrainCircuit, Play } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Loading, Note, PageHeader, StatCard } from '../components/ui'
import { LEVEL_LABEL, fmtDateTime, humanize, riskTone, round } from '../utils'

export default function RiskAnalysis() {
  const { roleIn } = useAuth()
  const [summary, setSummary] = useState<any>(null)
  const [meta, setMeta] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get('/risk/summary'), api.get('/risk/models')]).then(([s, m]) => { setSummary(s.data); setMeta(m.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])

  const analyzeAll = async () => {
    setBusy('all'); setMsg('')
    try { const r = await api.post('/risk/analyze-all'); setMsg(`Analysis complete: ${r.data.analyzed} patients analysed, ${r.data.skipped_no_data} skipped (no data).`); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const analyzeOne = async (id: number) => {
    setBusy(String(id)); setMsg('')
    try { await api.post(`/risk/analyze/${id}`); load() } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }

  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={load} />
  const dist = summary?.distribution || { normal: 0, review: 0, urgent: 0 }
  const rf = meta?.models?.risk_random_forest || {}
  const lr = meta?.models?.risk_logistic_regression || {}
  const iso = meta?.models?.anomaly_isolation_forest || {}
  const trend = meta?.trend_model || {}
  const miss = meta?.missingness_model || {}
  const distData = [{ name: 'Normal monitoring', key: 'normal', value: dist.normal }, { name: 'Needs clinical review', key: 'review', value: dist.review }, { name: 'Urgent escalation review', key: 'urgent', value: dist.urgent }]
  const colors: Record<string, string> = { normal: '#10b981', review: '#f59e0b', urgent: '#e11d48' }

  return (
    <div className="space-y-4">
      <PageHeader title="AI Risk Analysis" subtitle="Decision-support signals from four models: anomaly detection (IsolationForest), risk classification (RandomForest vs LogisticRegression baseline), trend analysis and missing-data analysis. Trained and evaluated on the platform monitoring dataset."
        actions={roleIn('admin', 'doctor', 'researcher') && <Button onClick={analyzeAll} disabled={busy === 'all'}><Play size={15} /> {busy === 'all' ? 'Analysing all…' : 'Analyze all patients'}</Button>} />
      {msg && <Note tone="teal">{msg}</Note>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard label="Assessed patients" value={`${summary?.assessed_patients ?? 0} / ${summary?.total_patients ?? 0}`} icon={BrainCircuit} tone="navy" sub="Latest assessment per patient" />
        <StatCard label="Normal monitoring" value={dist.normal} tone="green" sub="Within monitoring ranges" />
        <StatCard label="Needs clinical review" value={dist.review} tone="amber" sub="Risk model: review" />
        <StatCard label="Urgent escalation review" value={dist.urgent} tone="red" sub="Risk model: urgent" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Current risk distribution" subtitle="Latest stored classification per patient">
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={distData} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 10 }} width={140} />
                <Tooltip />
                <Bar dataKey="value" radius={[0, 6, 6, 0]}>{distData.map((d) => <Cell key={d.key} fill={colors[d.key]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Model performance (held-out patients)" subtitle={`Model version ${meta?.model_version} · trained ${fmtDateTime(meta?.trained_at)}`}>
          <div className="space-y-2 text-sm">
            {[
              ['Selected classifier', humanize(meta?.selected_classifier || '—')],
              ['RandomForest macro F1 / accuracy', `${rf.macro_f1 ?? '—'} / ${rf.accuracy ?? '—'}`],
              ['LogisticRegression macro F1 (baseline)', `${lr.macro_f1 ?? '—'}`],
              ['IsolationForest precision / recall', `${iso.precision ?? '—'} / ${iso.recall ?? '—'}`],
              ['Trend model precision / recall', `${trend.precision ?? '—'} / ${trend.recall ?? '—'}`],
              ['Missingness — gap F1 / delay F1', `${miss?.gap_detection?.f1 ?? '—'} / ${miss?.delay_detection?.f1 ?? '—'}`],
              ['Training rows / patients', `${meta?.dataset?.rows ?? '—'} / ${meta?.dataset?.patients ?? '—'}`],
            ].map(([k, v]) => <div key={k as string} className="flex justify-between gap-3 border-b border-slate-100 pb-1.5"><span className="text-slate-500 text-xs">{k}</span><span className="font-medium text-navy text-right">{v}</span></div>)}
          </div>
          <div className="text-[11px] text-slate-400 mt-2">Split: {meta?.dataset?.split}</div>
        </Card>
        <Card title="Top features (RandomForest importance)" subtitle="What drives the risk classifier">
          <div className="space-y-1.5">
            {(meta?.feature_importance || []).slice(0, 8).map((f: any) => (
              <div key={f.feature} className="text-xs">
                <div className="flex justify-between"><span className="text-slate-600">{f.feature}</span><span className="text-slate-400">{f.importance}</span></div>
                <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-teal-500" style={{ width: `${Math.min(100, f.importance * 500)}%` }} /></div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card title="Model comparison & evaluation details" pad={false}>
        <div className="overflow-x-auto"><table className="w-full min-w-[820px]">
          <thead><tr><th className="th">Model</th><th className="th">Task</th><th className="th">Accuracy</th><th className="th">Macro precision</th><th className="th">Macro recall</th><th className="th">Macro F1</th><th className="th">ROC-AUC (OvR)</th></tr></thead>
          <tbody>
            <tr><td className="td font-medium">RandomForest</td><td className="td">3-class risk category</td><td className="td">{rf.accuracy}</td><td className="td">{rf.macro_precision}</td><td className="td">{rf.macro_recall}</td><td className="td">{rf.macro_f1}</td><td className="td">{rf.roc_auc_ovr_macro}</td></tr>
            <tr><td className="td font-medium">LogisticRegression</td><td className="td">Interpretable baseline</td><td className="td">{lr.accuracy}</td><td className="td">{lr.macro_precision}</td><td className="td">{lr.macro_recall}</td><td className="td">{lr.macro_f1}</td><td className="td">{lr.roc_auc_ovr_macro}</td></tr>
            <tr><td className="td font-medium">IsolationForest</td><td className="td">Anomaly detection</td><td className="td">—</td><td className="td">{iso.precision}</td><td className="td">{iso.recall}</td><td className="td">{iso.f1}</td><td className="td">FPR {iso.false_positive_rate}</td></tr>
            <tr><td className="td font-medium">Trend analysis (rules)</td><td className="td">Gradual deterioration windows</td><td className="td">—</td><td className="td">{trend.precision}</td><td className="td">{trend.recall}</td><td className="td">{trend.f1}</td><td className="td">—</td></tr>
            <tr><td className="td font-medium">Missingness analysis (rules)</td><td className="td">Gaps / delays</td><td className="td">—</td><td className="td">{miss?.gap_detection?.precision}</td><td className="td">{miss?.gap_detection?.recall}</td><td className="td">{miss?.gap_detection?.f1}</td><td className="td">delay F1 {miss?.delay_detection?.f1}</td></tr>
          </tbody>
        </table></div>
        <div className="p-4 text-xs text-slate-500">Test rows: {meta?.dataset?.test_rows} · test patients: {meta?.dataset?.test_patients} · train rows: {meta?.dataset?.train_rows} · class balance: {JSON.stringify(meta?.dataset?.class_balance)}</div>
      </Card>

      <Card title="Patients by latest risk signal" subtitle="Sorted by risk score. Click a patient for full assessment, SHAP factors and history." pad={false}
        actions={roleIn('admin', 'doctor', 'researcher') && null}>
        {summary?.latest?.length === 0 ? <Empty title="No assessments yet" hint="Click 'Analyze all patients'." /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[840px]">
            <thead><tr><th className="th">Patient</th><th className="th">Risk level</th><th className="th">Risk score</th><th className="th">Trend</th><th className="th">Anomaly</th><th className="th">Top factor</th><th className="th">Assessed</th><th className="th"></th></tr></thead>
            <tbody>
              {(summary?.latest || []).map((p: any) => (
                <tr key={p.patient_id} className="hover:bg-slate-50">
                  <td className="td"><Link to={`/patients/${p.patient_id}`} className="font-medium text-navy hover:text-teal-700 hover:underline">{p.name}</Link><div className="text-[11px] text-slate-400 font-mono">{p.code}</div></td>
                  <td className="td"><Badge tone={riskTone(p.risk_level)}>{LEVEL_LABEL[p.risk_level] || humanize(p.risk_level)}</Badge></td>
                  <td className="td font-medium">{round(p.risk_score, 3)}</td>
                  <td className="td capitalize text-xs">{p.trend_direction}</td>
                  <td className="td text-xs">{p.is_anomaly ? <Badge tone="amber">flagged</Badge> : 'no'}</td>
                  <td className="td text-xs text-slate-600">{p.top_factor || '—'}</td>
                  <td className="td text-xs text-slate-500">{fmtDateTime(p.assessed_at)}</td>
                  <td className="td text-right">{roleIn('admin', 'doctor', 'researcher') && <Button size="sm" variant="outline" onClick={() => analyzeOne(p.patient_id)} disabled={busy === String(p.patient_id)}>{busy === String(p.patient_id) ? '…' : 'Re-run'}</Button>}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </Card>

      <Note tone="amber">
        <b>How to read this:</b> outputs are decision-support signals, not diagnoses or predictions of certain deterioration. Evaluation metrics measure internal consistency on the platform monitoring dataset and claim no clinical accuracy. Clinical escalation thresholds are configurable and require qualified review.
      </Note>
      <Card title="Known limitations" subtitle="Stored with the model metadata">
        <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">{(meta?.limitations || []).map((l: string, i: number) => <li key={i}>{l}</li>)}</ul>
      </Card>
    </div>
  )
}
