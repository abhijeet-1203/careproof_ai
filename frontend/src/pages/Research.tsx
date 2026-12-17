import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ExternalLink, Plus, Save } from 'lucide-react'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, PageHeader, StatCard, Tabs } from '../components/ui'
import { humanize } from '../utils'

const SECTION_LABELS: [string, string][] = [
  ['objective', '1. Research objective'], ['research_questions', '2. Research questions'], ['study_design', '3. Study design'],
  ['target_population', '4. Target population'], ['inclusion_criteria', '5. Inclusion criteria'], ['exclusion_criteria', '6. Exclusion criteria'],
  ['sample_size', '7. Sample size assumptions'], ['data_collection', '8. Data collection'], ['study_duration', '9. Study duration'],
  ['outcome_measures', '10. Outcome measures'], ['statistical_analysis', '11. Statistical analysis'], ['ethics_approval', '12. Ethics approval'],
  ['informed_consent', '13. Informed consent'], ['privacy_confidentiality', '14. Privacy and confidentiality'], ['limitations', '15. Limitations'],
]

export default function Research() {
  const { roleIn } = useAuth()
  const canEdit = roleIn('admin', 'researcher')
  const [tab, setTab] = useState('evidence')
  const [evidence, setEvidence] = useState<any[]>([])
  const [protocol, setProtocol] = useState<any>(null)
  const [pilot, setPilot] = useState<any>(null)
  const [category, setCategory] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<any>({ title: '', authors: '', year: 2024, journal_or_org: '', doi_or_url: '', category: 'patient_safety', key_findings: '', limitations: '', relevance: '' })

  const load = () => {
    setError('')
    Promise.all([api.get('/research/evidence'), api.get('/research/protocol'), api.get('/research/pilot-analysis')])
      .then(([e, p, a]) => { setEvidence(e.data); setProtocol(p.data); setPilot(a.data) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(load, [])

  const addEvidence = async () => {
    setBusy('add')
    try { await api.post('/research/evidence', { ...form, year: form.year ? Number(form.year) : null }); setShowAdd(false); setMsg('Evidence entry added (marked unverified until reviewed)'); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const saveProtocol = async () => {
    setBusy('proto')
    try { await api.put('/research/protocol', { sections: protocol.sections, status: protocol.status || 'proposed' }); setMsg('Research protocol saved (status: proposed — no human-subject data collected)') }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const updSection = (k: string, v: string) => setProtocol({ ...protocol, sections: { ...protocol.sections, [k]: v } })

  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={load} />
  const categories = Array.from(new Set(evidence.map((e) => e.category))).filter(Boolean)
  const shown = category ? evidence.filter((e) => e.category === category) : evidence
  const p = pilot || {}

  return (
    <div className="space-y-4">
      <PageHeader title="Research & Evidence" subtitle="Verified evidence library, structured research protocol and pilot analysis. No citations, thresholds or findings are fabricated; all sources link out for verification." />
      {msg && <Note tone="teal">{msg}</Note>}
      <Tabs tabs={[{ key: 'evidence', label: 'Evidence Library', count: evidence.length }, { key: 'protocol', label: 'Research Protocol' }, { key: 'pilot', label: 'Pilot Analysis' }]} value={tab} onChange={setTab} />

      {tab === 'evidence' && (
        <>
          <div className="flex flex-wrap items-center gap-2 justify-between">
            <div className="flex flex-wrap gap-1.5">
              <button onClick={() => setCategory('')} className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${category === '' ? 'bg-navy text-white border-navy' : 'bg-white border-slate-200 text-slate-600'}`}>All</button>
              {categories.map((c) => <button key={c} onClick={() => setCategory(c as string)} className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${category === c ? 'bg-navy text-white border-navy' : 'bg-white border-slate-200 text-slate-600'}`}>{humanize(c as string)}</button>)}
            </div>
            {canEdit && <Button size="sm" onClick={() => setShowAdd(true)}><Plus size={14} /> Add evidence</Button>}
          </div>
          {shown.length === 0 ? <Card><Empty title="Evidence library is empty" hint="The verified evidence library is loaded from research/evidence_library.json at bootstrap." /></Card> : (
            <div className="grid md:grid-cols-2 gap-3">
              {shown.map((e: any) => (
                <Card key={e.id} className="flex flex-col">
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-[11px] font-mono text-slate-400">{e.ref_code} · {e.year} · {humanize(e.category)}</div>
                    <Badge tone={e.verified ? 'green' : 'amber'}>{e.verified ? 'verified source' : 'unverified entry'}</Badge>
                  </div>
                  <a href={e.doi_or_url} target="_blank" rel="noreferrer" className="text-sm font-semibold text-navy hover:text-teal-700 mt-1 leading-snug flex items-start gap-1">{e.title} <ExternalLink size={13} className="mt-0.5 shrink-0" /></a>
                  <div className="text-[11px] text-slate-500 mt-1">{e.authors} · {e.journal_or_org} {e.doi_or_url ? `· ${e.doi_or_url}` : ''}</div>
                  <div className="text-xs text-slate-600 mt-2"><b className="text-slate-700">Key findings:</b> {e.key_findings}</div>
                  <div className="text-xs text-slate-600 mt-1"><b className="text-slate-700">Limitations:</b> {e.limitations}</div>
                  <div className="text-xs text-slate-600 mt-1"><b className="text-slate-700">Relevance:</b> {e.relevance_to_careproof}</div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'protocol' && protocol && (
        <Card title="Research protocol builder" subtitle="Proposed methodology — not a completed validation"
          actions={canEdit ? <Button onClick={saveProtocol} disabled={busy === 'proto'}><Save size={15} /> {busy === 'proto' ? 'Saving…' : 'Save protocol'}</Button> : <span className="text-xs text-slate-400">Read-only (researcher/admin can edit)</span>}>
          <Note tone="amber">{protocol.note || 'PROPOSED methodology only. No human-subject data collected, no ethics approval obtained.'}</Note>
          <div className="grid md:grid-cols-2 gap-3 mt-4">
            {SECTION_LABELS.map(([k, label]) => (
              <Field key={k} label={label}><textarea className="input text-xs leading-relaxed" rows={k === 'objective' || k === 'study_design' ? 3 : 2} disabled={!canEdit} value={protocol.sections?.[k] || ''} onChange={(e) => updSection(k, e.target.value)} /></Field>
            ))}
          </div>
          <div className="mt-2 text-[11px] text-slate-400">{protocol.updated_by ? `Last saved by ${protocol.updated_by}` : 'Not yet saved'} · status: {protocol.status || 'proposed'}</div>
        </Card>
      )}

      {tab === 'pilot' && (
        <div className="space-y-4">
          <Note tone="amber"><b>{p.data_type}</b> — pilot analytics demonstrating the analysis pipeline; they are NOT clinical research findings.</Note>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <StatCard label="Patients in dataset" value={p.dataset?.patients ?? '—'} tone="navy" sub={`${p.dataset?.vital_readings ?? '—'} vital readings · ${p.readings_in_database ?? '—'} readings in DB`} />
            <StatCard label="Mean CareProof score" value={p.careproof?.mean_score ?? '—'} tone="teal" sub={`median ${p.careproof?.median_score ?? '—'} · ${p.careproof?.blocked ?? '—'} gate-blocked`} />
            <StatCard label="Equipment operational" value={`${p.equipment?.operational_pct ?? 0}%`} tone="blue" sub={`${p.equipment?.operational ?? 0}/${p.equipment?.total ?? 0} devices`} />
            <StatCard label="Caregiver competency" value={p.caregivers?.mean_competency ?? '—'} tone="purple" sub={`${p.caregivers?.fully_validated_practical ?? 0}/${p.caregivers?.total ?? 0} fully validated practical`} />
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            <Card title="Score by cohort tier" subtitle="Validates the spread of the scoring engine (not clinical performance)">
              <div className="h-56">
                <ResponsiveContainer>
                  <BarChart data={Object.entries(p.tier_comparison || {}).map(([k, v]: any) => ({ name: humanize(k), mean: v.mean, n: v.n }))} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis domain={[0, 100]} tick={{ fontSize: 11 }} /><Tooltip />
                    <Bar dataKey="mean" radius={[6, 6, 0, 0]}>{['#059669', '#0d9488', '#e11d48'].map((c, i) => <Cell key={i} fill={c} />)}</Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title="Model evaluation (patient-level hold-out)" pad={false}>
              <div className="overflow-x-auto"><table className="w-full">
                <thead><tr><th className="th">Model</th><th className="th">Metric</th><th className="th">Value</th></tr></thead>
                <tbody>
                  <tr><td className="td text-xs">RandomForest</td><td className="td text-xs">Macro F1 / accuracy</td><td className="td text-xs">{p.ml?.random_forest?.macro_f1} / {p.ml?.random_forest?.accuracy}</td></tr>
                  <tr><td className="td text-xs">LogisticRegression</td><td className="td text-xs">Macro F1 (baseline)</td><td className="td text-xs">{p.ml?.logistic_regression?.macro_f1}</td></tr>
                  <tr><td className="td text-xs">IsolationForest</td><td className="td text-xs">Precision / recall</td><td className="td text-xs">{p.ml?.isolation_forest?.precision} / {p.ml?.isolation_forest?.recall}</td></tr>
                  <tr><td className="td text-xs">Trend rules</td><td className="td text-xs">Precision / recall / F1</td><td className="td text-xs">{p.ml?.trend?.precision} / {p.ml?.trend?.recall} / {p.ml?.trend?.f1}</td></tr>
                  <tr><td className="td text-xs">Missingness rules</td><td className="td text-xs">Gap F1 / delay F1</td><td className="td text-xs">{p.ml?.missingness?.gap_detection?.f1} / {p.ml?.missingness?.delay_detection?.f1}</td></tr>
                </tbody></table></div>
              <div className="text-[11px] text-slate-500 p-3">Training rows {p.ml?.dataset?.rows} · test rows {p.ml?.dataset?.test_rows} · class balance {JSON.stringify(p.ml?.dataset?.class_balance)}</div>
            </Card>
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            <Card title="Associations (descriptive only)">
              <div className="space-y-2 text-sm">
                <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500 text-xs">CareProof score vs satisfaction (Pearson r)</span><span className="font-semibold">{p.associations?.careproof_vs_satisfaction_pearson_r ?? '—'}</span></div>
                <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500 text-xs">CareProof score vs care-plan adherence (Pearson r)</span><span className="font-semibold">{p.associations?.careproof_vs_adherence_pearson_r ?? '—'}</span></div>
                <div className="text-xs text-slate-500">n = {p.associations?.n} · {p.associations?.note}</div>
              </div>
            </Card>
            <Card title="Limitations">
              <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">{(p.limitations || []).map((l: string, i: number) => <li key={i}>{l}</li>)}</ul>
            </Card>
          </div>
        </div>
      )}

      <Modal open={showAdd} title="Add evidence entry" onClose={() => setShowAdd(false)} wide>
        <div className="grid sm:grid-cols-2 gap-3">
          <div className="sm:col-span-2"><Field label="Title"><input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field></div>
          <Field label="Authors"><input className="input" value={form.authors} onChange={(e) => setForm({ ...form, authors: e.target.value })} /></Field>
          <Field label="Year"><input className="input" type="number" value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })} /></Field>
          <Field label="Journal / organisation"><input className="input" value={form.journal_or_org} onChange={(e) => setForm({ ...form, journal_or_org: e.target.value })} /></Field>
          <Field label="DOI or source URL"><input className="input" value={form.doi_or_url} onChange={(e) => setForm({ ...form, doi_or_url: e.target.value })} /></Field>
          <Field label="Category"><select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{['patient_safety', 'quality_standards', 'home_healthcare', 'early_warning', 'equipment_safety', 'caregiver_competency', 'outcomes', 'data_ethics'].map((c) => <option key={c} value={c}>{humanize(c)}</option>)}</select></Field>
          <div className="sm:col-span-2"><Field label="Key findings"><textarea className="input" rows={2} value={form.key_findings} onChange={(e) => setForm({ ...form, key_findings: e.target.value })} /></Field></div>
          <Field label="Limitations"><textarea className="input" rows={2} value={form.limitations} onChange={(e) => setForm({ ...form, limitations: e.target.value })} /></Field>
          <Field label="Relevance to CareProof"><textarea className="input" rows={2} value={form.relevance} onChange={(e) => setForm({ ...form, relevance: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowAdd(false)}>Cancel</Button><Button onClick={addEvidence} disabled={busy === 'add' || form.title.trim().length < 3}>Add entry</Button></div>
      </Modal>
    </div>
  )
}
