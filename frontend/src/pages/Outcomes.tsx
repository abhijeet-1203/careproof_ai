import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errMsg } from '../api'
import { Badge, Card, Empty, ErrorBox, Loading, Note, PageHeader, StatCard } from '../components/ui'
import { humanize, riskTone } from '../utils'

const DIMS = [
  { key: 'quality_level', label: 'CareProof quality level' }, { key: 'caregiver', label: 'Caregiver group' },
  { key: 'equipment_category', label: 'Equipment category' }, { key: 'patient', label: 'Individual patient' },
]
const COLORS = ['#0d9488', '#2563eb', '#7c3aed', '#0891b2', '#059669', '#d97706', '#e11d48', '#64748b', '#0f766e', '#9333ea']

export default function Outcomes() {
  const [summary, setSummary] = useState<any>(null)
  const [dim, setDim] = useState('quality_level')
  const [compare, setCompare] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setError('')
    Promise.all([api.get('/outcomes/summary'), api.get(`/outcomes/compare?dimension=${dim}`)])
      .then(([s, c]) => { setSummary(s.data); setCompare(c.data) }).catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }, [dim])

  if (loading && !summary) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={() => setDim(dim)} />
  const s = summary?.summary || {}
  const rows = compare?.rows || []
  const chartData = rows.filter((r: any) => r.satisfaction !== null).slice(0, 12).map((r: any) => ({ name: r.group.length > 18 ? r.group.slice(0, 16) + '…' : r.group, satisfaction: r.satisfaction, adherence: r.adherence }))

  return (
    <div className="space-y-4">
      <PageHeader title="Patient Outcomes & Research Analytics" subtitle="Outcome indicators and comparisons across patients, care periods, caregivers, equipment categories and CareProof quality levels. Associations are descriptive only — not evidence of causation." />

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatCard label="Mean satisfaction" value={`${s.satisfaction ?? 0}/10`} tone="green" sub={`${s.n ?? 0} patients with outcomes`} />
        <StatCard label="Care-plan adherence" value={`${s.adherence ?? 0}%`} tone="teal" sub="Mean across latest outcome records" />
        <StatCard label="Adverse events documented" value={s.adverse_events ?? 0} tone={s.adverse_events ? 'amber' : 'green'} sub="Count across latest records" />
        <StatCard label="Unplanned transfers" value={s.unplanned_transfers ?? 0} tone={s.unplanned_transfers ? 'amber' : 'green'} sub="Count across latest records" />
        <StatCard label="Readmissions" value={s.readmissions ?? 0} tone={s.readmissions ? 'amber' : 'green'} sub="Count across latest records" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Outcomes by CareProof quality band" subtitle="Latest assessment band per patient — descriptive association only" pad={false}>
          <div className="overflow-x-auto"><table className="w-full min-w-[620px]">
            <thead><tr><th className="th">Quality band</th><th className="th">Patients</th><th className="th">Satisfaction</th><th className="th">Adherence</th><th className="th">Adverse events</th><th className="th">Transfers</th></tr></thead>
            <tbody>{(summary?.by_quality_band || []).map((r: any) => (
              <tr key={r.band}><td className="td text-xs font-medium">{r.band}</td><td className="td">{r.n}</td><td className="td">{r.satisfaction}</td><td className="td">{r.adherence}%</td><td className="td">{r.adverse_events}</td><td className="td">{r.unplanned_transfers}</td></tr>
            ))}</tbody></table></div>
          <div className="text-[11px] text-slate-500 p-3">{summary?.note}</div>
        </Card>

        <Card title={`Compare by: ${DIMS.find((d) => d.key === dim)?.label}`}
          actions={<select className="input py-1.5 text-xs w-52" value={dim} onChange={(e) => setDim(e.target.value)}>{DIMS.map((d) => <option key={d.key} value={d.key}>{d.label}</option>)}</select>}>
          {rows.length === 0 ? <Empty title="No outcome records for this comparison" /> : (
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={48} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="satisfaction" name="Satisfaction /10" radius={[5, 5, 0, 0]}>{chartData.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <Card title="Comparison table" subtitle={compare?.caveat} pad={false}>
        {rows.length === 0 ? <Empty title="No rows" /> : (
          <div className="overflow-x-auto max-h-[480px]"><table className="w-full min-w-[760px]">
            <thead className="sticky top-0"><tr><th className="th">Group</th><th className="th">N</th><th className="th">Satisfaction</th><th className="th">Adherence</th><th className="th">Adverse events</th><th className="th">Unplanned transfers</th><th className="th">Readmissions</th></tr></thead>
            <tbody>{rows.map((r: any) => (
              <tr key={r.group}><td className="td text-xs font-medium">{r.group}</td><td className="td">{r.n}</td><td className="td">{r.satisfaction ?? '—'}</td><td className="td">{r.adherence ?? '—'}%</td><td className="td">{r.adverse_events}</td><td className="td">{r.unplanned_transfers}</td><td className="td">{r.readmissions}</td></tr>
            ))}</tbody></table></div>
        )}
      </Card>

      <Note tone="amber">
        <b>Association is not causation.</b> A higher CareProof score is <u>not</u> claimed to cause better patient outcomes. These comparisons use observational monitoring data; no validated causal study exists. Groups differ in size and case mix.
      </Note>
    </div>
  )
}
