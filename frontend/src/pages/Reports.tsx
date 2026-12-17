import { useEffect, useState } from 'react'
import { FileDown, FileText } from 'lucide-react'
import { api, errMsg } from '../api'
import { downloadWithAuth, fmtDateTime, humanize } from '../utils'
import { Button, Card, Empty, ErrorBox, Field, Loading, Note, PageHeader } from '../components/ui'

export default function Reports() {
  const [types, setTypes] = useState<any[]>([])
  const [history, setHistory] = useState<any[]>([])
  const [patients, setPatients] = useState<any[]>([])
  const [reportType, setReportType] = useState('patient_monitoring')
  const [format, setFormat] = useState('pdf')
  const [patientId, setPatientId] = useState('')
  const [days, setDays] = useState(7)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')

  const load = () => {
    setError('')
    Promise.all([api.get('/reports/types'), api.get('/reports'), api.get('/patients')])
      .then(([t, h, p]) => { setTypes(t.data); setHistory(h.data); setPatients(p.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])
  const current = types.find((t) => t.type === reportType)

  const generate = async () => {
    setBusy('gen'); setMsg('')
    try {
      const body: any = { report_type: reportType, format, params: reportType === 'patient_monitoring' ? { days } : {} }
      if (current?.requires_patient) { if (!patientId) { setMsg('Select a patient for this report type'); return } body.patient_id = Number(patientId) }
      const r = await api.post('/reports/generate', body)
      setMsg(`Generated ${r.data.report_id} (${r.data.format.toUpperCase()}, ${(r.data.size_bytes / 1024).toFixed(1)} KB). Every report carries report ID, timestamp, dataset type, methodology, completeness and limitations.`)
      api.get('/reports').then((x) => setHistory(x.data))
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const download = async (r: any) => {
    try { await downloadWithAuth(api, r.download_url, `${r.report_id}.${r.format}`) } catch (e) { setMsg(errMsg(e)) }
  }

  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={load} />

  return (
    <div className="space-y-4">
      <PageHeader title="Reports & Research Documentation" subtitle="Generate PDF and CSV reports. Each report is stamped with Report ID, generation time, dataset type, methodology, data completeness, limitations and source references." />
      {msg && <Note tone="teal">{msg}</Note>}
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Generate a report">
          <div className="space-y-3">
            <Field label="Report type">
              <select className="input" value={reportType} onChange={(e) => setReportType(e.target.value)}>
                {types.map((t) => <option key={t.type} value={t.type}>{t.label}</option>)}
              </select>
            </Field>
            {current && <div className="text-[11px] text-slate-500 bg-slate-50 rounded-lg p-2.5 border border-slate-100">{current.methodology}</div>}
            {current?.requires_patient && (
              <Field label="Patient">
                <select className="input" value={patientId} onChange={(e) => setPatientId(e.target.value)}>
                  <option value="">— select patient —</option>
                  {patients.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
                </select>
              </Field>
            )}
            {reportType === 'patient_monitoring' && (
              <Field label="Monitoring window (days)"><select className="input" value={days} onChange={(e) => setDays(Number(e.target.value))}><option value={7}>7 days</option><option value={30}>30 days</option></select></Field>
            )}
            <Field label="Format">
              <div className="flex gap-2">
                {['pdf', 'csv'].map((f) => <button key={f} type="button" onClick={() => setFormat(f)} className={`flex-1 rounded-lg border px-3 py-2 text-sm font-medium ${format === f ? 'border-teal-500 bg-teal-50 text-teal-700' : 'border-slate-200 text-slate-600'}`}>{f.toUpperCase()}</button>)}
              </div>
            </Field>
            <Button onClick={generate} disabled={busy === 'gen'} className="w-full"><FileText size={15} /> {busy === 'gen' ? 'Generating…' : 'Generate report'}</Button>
            <Note tone="amber">Report files are generated from the current monitoring database. Exports for researchers use de-identified patient labels.</Note>
          </div>
        </Card>

        <Card title="Generated reports" subtitle={`${history.length} report(s) stored`} className="lg:col-span-2" pad={false}>
          {history.length === 0 ? <Empty title="No reports generated yet" hint="Choose a report type and generate your first PDF or CSV." /> : (
            <div className="overflow-x-auto max-h-[560px]"><table className="w-full min-w-[760px]">
              <thead className="sticky top-0"><tr><th className="th">Report ID</th><th className="th">Title</th><th className="th">Type</th><th className="th">Format</th><th className="th">Generated</th><th className="th">By</th><th className="th">Dataset</th><th className="th">Size</th><th className="th"></th></tr></thead>
              <tbody>{history.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="td font-mono text-[11px]">{r.report_id}</td>
                  <td className="td text-xs">{r.title}</td>
                  <td className="td text-xs">{humanize(r.report_type)}</td>
                  <td className="td"><span className="badge bg-slate-100 text-slate-700 uppercase">{r.format}</span></td>
                  <td className="td text-xs whitespace-nowrap">{fmtDateTime(r.generated_at)}</td>
                  <td className="td text-[11px] text-slate-500">{r.generated_by}</td>
                  <td className="td text-[11px] text-slate-500">{r.dataset_type}</td>
                  <td className="td text-xs">{(r.size_bytes / 1024).toFixed(1)} KB</td>
                  <td className="td text-right"><Button size="sm" variant="outline" onClick={() => download(r)}><FileDown size={13} /> Download</Button></td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
      </div>
    </div>
  )
}
