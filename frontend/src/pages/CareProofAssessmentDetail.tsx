import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, FileDown, ShieldAlert, ShieldCheck } from 'lucide-react'
import { api, errMsg } from '../api'
import { downloadWithAuth, fmtDateTime, gateTone, humanize, scoreTone } from '../utils'
import { Badge, Button, Card, ErrorBox, Loading, Note } from '../components/ui'

const PILLAR_COLORS: Record<string, string> = { SAF: 'bg-teal-600', EQP: 'bg-blue-600', CRG: 'bg-violet-600', MON: 'bg-cyan-600', OUT: 'bg-emerald-600' }

export default function CareProofAssessmentDetail() {
  const { id } = useParams()
  const [a, setA] = useState<any>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { api.get(`/careproof/assessments/${id}`).then((r) => setA(r.data)).catch((e) => setError(errMsg(e))) }, [id])

  const downloadPdf = async () => {
    setBusy(true)
    try {
      const r = await api.post('/reports/generate', { report_type: 'careproof_assessment', format: 'pdf', patient_id: a.patient_id, params: { assessment_id: a.id } })
      await downloadWithAuth(api, r.data.download_url, `${r.data.report_id}.pdf`)
    } catch (e) { setError(errMsg(e)) } finally { setBusy(false) }
  }

  if (error) return <ErrorBox error={error} />
  if (!a) return <Loading />
  const blocked = a.gate_status === 'blocked'
  const pillars = a.pillar_scores || []

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <Link to="/careproof" className="text-xs text-slate-500 hover:text-teal-700">← CareProof Standard</Link>
          <h1 className="text-xl sm:text-2xl font-bold text-navy mt-1">CareProof assessment · {a.patient_code}</h1>
          <div className="text-xs text-slate-500 mt-1">
            {a.patient_name && <Link className="text-teal-700 hover:underline" to={`/patients/${a.patient_id}`}>{a.patient_name}</Link>} · period {a.period_start} → {a.period_end} · assessed {fmtDateTime(a.assessed_at)} · {a.methodology_version}
          </div>
        </div>
        <Button variant="outline" onClick={downloadPdf} disabled={busy}><FileDown size={15} /> {busy ? 'Generating…' : 'Download PDF report'}</Button>
      </div>

      <div className={`rounded-2xl border p-5 flex flex-col sm:flex-row sm:items-center gap-4 ${blocked ? 'bg-rose-50 border-rose-200' : 'bg-emerald-50 border-emerald-200'}`}>
        {blocked ? <ShieldAlert className="text-rose-600 shrink-0" size={30} /> : <ShieldCheck className="text-emerald-600 shrink-0" size={30} />}
        <div className="flex-1">
          <div className={`text-sm font-semibold ${blocked ? 'text-rose-800' : 'text-emerald-800'}`}>{blocked ? 'CRITICAL SAFETY GATE BLOCKED' : 'Critical safety gates passed'}</div>
          <div className="text-xs mt-0.5 text-slate-600">{a.score_band}</div>
          <div className="text-[11px] text-slate-500 mt-1">A high average score cannot conceal a failed critical safety check. This is a proposed framework — NOT a certification of hospital-grade care.</div>
        </div>
        <div className="text-left sm:text-right">
          <div className="text-4xl font-bold text-navy">{a.total_score}<span className="text-base font-normal text-slate-400"> / {a.max_score}</span></div>
          <div className="text-xs text-slate-500">Evidence completeness {(a.evidence_completeness * 100).toFixed(0)}%</div>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {pillars.map((p: any) => (
          <div key={p.code} className="card card-pad">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-500">{p.code}</span>
              {!p.included && <Badge tone="slate">N/A</Badge>}
              {p.included && p.missing_evidence > 0 && <Badge tone="amber">{p.missing_evidence} missing evidence</Badge>}
            </div>
            <div className="text-sm font-medium text-navy mt-0.5 min-h-[36px]">{p.name}</div>
            {p.included ? (<>
              <div className="text-2xl font-bold text-navy">{p.score}<span className="text-xs font-normal text-slate-400"> / {p.max ?? p.weight}</span></div>
              <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden mt-1.5"><div className={`h-full ${PILLAR_COLORS[p.code] || 'bg-teal-600'}`} style={{ width: `${Math.round((p.pct || 0) * 100)}%` }} /></div>
              <div className="text-[11px] text-slate-500 mt-1">{p.applicable_indicators}/{p.total_indicators} indicators applicable · missing evidence {p.missing_evidence}</div>
            </>) : <div className="text-xs text-slate-500 mt-2">No applicable indicators in this period — excluded; total rescaled.</div>}
          </div>
        ))}
      </div>

      {blocked && (
        <Card title={<span className="flex items-center gap-2 text-rose-700"><AlertTriangle size={16} /> Critical safety failures</span>} pad={false}>
          <div className="overflow-x-auto"><table className="w-full min-w-[720px]">
            <thead><tr><th className="th">Code</th><th className="th">Critical indicator</th><th className="th">Score</th><th className="th">Max</th><th className="th">Evidence</th><th className="th">Finding</th></tr></thead>
            <tbody>{a.critical_failures.map((c: any) => (
              <tr key={c.code}><td className="td font-mono text-xs">{c.code}</td><td className="td text-sm font-medium">{c.name}</td><td className="td text-rose-700 font-semibold">{c.score}</td><td className="td">{c.max_weight}</td><td className="td text-xs">{humanize(c.evidence_status)}</td><td className="td text-xs text-slate-600">{c.note}</td></tr>
            ))}</tbody></table></div>
        </Card>
      )}

      <Card title="Indicator-level scores" subtitle="Indicator score = (observed / required) × weight, or inverse for negatively oriented indicators. Missing evidence scores 0. Not-applicable indicators are excluded and pillar weights redistributed." pad={false}>
        <div className="overflow-x-auto"><table className="w-full min-w-[1080px]">
          <thead><tr><th className="th">Code</th><th className="th">Indicator</th><th className="th">Weight</th><th className="th">Observed</th><th className="th">Required</th><th className="th">Score</th><th className="th">Evidence</th><th className="th">Critical</th><th className="th">Evidence note</th></tr></thead>
          <tbody>{a.indicator_scores.map((r: any) => (
            <tr key={r.code} className={!r.applicable ? 'opacity-50' : ''}>
              <td className="td font-mono text-[11px]">{r.code}<div className="text-slate-400">{r.pillar}</div></td>
              <td className="td text-xs"><div className="font-medium text-slate-800">{r.name}</div><div className="text-[10px] text-slate-400">{r.orientation === 'negative' ? 'Inverse-scored' : 'Positive'} · {r.orientation === 'negative' ? 'count' : ''}</div></td>
              <td className="td text-xs">{r.weight}</td>
              <td className="td text-xs">{r.applicable ? (r.observed === null ? '—' : r.observed) : 'n/a'}</td>
              <td className="td text-xs">{r.required}</td>
              <td className="td text-xs font-semibold">{r.applicable ? r.score : '—'}</td>
              <td className="td">{!r.applicable ? <Badge tone="slate">not applicable</Badge> : r.evidence_status === 'missing' ? <Badge tone="red">missing (0 pts)</Badge> : r.evidence_status === 'partial' ? <Badge tone="amber">partial</Badge> : <Badge tone="green">verified</Badge>}</td>
              <td className="td">{r.critical ? <Badge tone={r.applicable && r.score < 0.5 * r.max_weight ? 'red' : 'navy'}>CRITICAL</Badge> : ''}</td>
              <td className="td text-[11px] text-slate-500 max-w-[320px]">{r.note}<div className="text-slate-400">{r.sources}</div></td>
            </tr>
          ))}</tbody>
        </table></div>
      </Card>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Improvement recommendations" subtitle="Generated for indicators below 90% of their weight or with missing evidence">
          {a.recommendations.length === 0 ? <Note tone="teal">No indicator below 90% — nothing flagged in this assessment.</Note> : (
            <div className="space-y-2">{a.recommendations.map((r: any) => (
              <div key={r.code} className="rounded-xl border border-slate-200 p-3">
                <div className="flex items-center gap-2 flex-wrap"><Badge tone={r.critical ? 'red' : 'slate'}>{r.code}</Badge><span className="text-sm font-medium text-navy">{r.indicator}</span>
                  <span className="text-xs text-slate-500 ml-auto">{r.score}/{r.max_weight} pts · {Math.round((r.pct || 0) * 100)}%</span></div>
                <div className="text-xs text-slate-600 mt-1">{r.recommendation}</div>
              </div>
            ))}</div>
          )}
        </Card>
        <Card title="Method notes">
          <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1.5">
            <li>Five pillars, default 20 points each; indicator weights configurable by administrators.</li>
            <li>Positive indicator: min(observed / required, 1) × weight. Negative (inverse) indicator: max(0, 1 − observed / required) × weight.</li>
            <li>Missing or unverified evidence scores 0 — never full points.</li>
            <li>Not-applicable indicators are excluded and pillar weight is redistributed; pillars with no applicable indicators are excluded and the total rescaled to 100.</li>
            <li>Critical gate: any critical indicator below 50% of its weight blocks the provisional band.</li>
            <li>No score certifies hospital-grade care. The framework is proposed and awaits independent validation.</li>
          </ul>
        </Card>
      </div>
    </div>
  )
}
