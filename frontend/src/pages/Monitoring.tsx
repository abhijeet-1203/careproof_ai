import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, CircleStop, Pause, Play, Radio, Syringe, Wifi, WifiOff } from 'lucide-react'
import { api, errMsg, getToken } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Note, PageHeader } from '../components/ui'
import { LEVEL_LABEL, fmtDateTime, humanize, riskTone, sourceLabel } from '../utils'

export default function Monitoring() {
  const { roleIn } = useAuth()
  const [overview, setOverview] = useState<any>(null)
  const [sim, setSim] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [scenario, setScenario] = useState('mixed')
  const [intervalS, setIntervalS] = useState(3)
  const [injectPatient, setInjectPatient] = useState<number | ''>('')
  const [injectEvent, setInjectEvent] = useState('abnormal')
  const [wsConnected, setWsConnected] = useState(false)
  const [feed, setFeed] = useState<any[]>([])
  const [liveById, setLiveById] = useState<Record<number, any>>({})
  const [busy, setBusy] = useState('')
  const wsRef = useRef<WebSocket | null>(null)

  const load = () => {
    setError('')
    Promise.all([api.get('/monitoring/overview'), api.get('/devices/simulator')])
      .then(([o, s]) => { setOverview(o.data); setSim(s.data); if (!injectPatient && s.data.patient_ids?.length) setInjectPatient(s.data.patient_ids[0]) })
      .catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(() => { setLoading(true); setLiveById({}); load() }, [])
  useEffect(() => { const t = setInterval(() => { api.get('/monitoring/overview').then((r) => setOverview(r.data)).catch(() => {}); api.get('/devices/simulator').then((r) => setSim(r.data)).catch(() => {}) }, 12000); return () => clearInterval(t) }, [])

  // WebSocket live channel
  useEffect(() => {
    const token = getToken()
    if (!token) return
    const url = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws?token=${encodeURIComponent(token)}`
    let ws: WebSocket
    try { ws = new WebSocket(url) } catch { return }
    wsRef.current = ws
    ws.onopen = () => setWsConnected(true)
    ws.onclose = () => setWsConnected(false)
    ws.onerror = () => setWsConnected(false)
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data)
        if (msg.type === 'hello') { if (msg.data?.simulator) setSim(msg.data.simulator); return }
        if (msg.type === 'simulator_state') { setSim(msg.data); return }
        if (msg.type === 'pong') return
        if (msg.type === 'vital_update') {
          const d = msg.data
          setLiveById((prev) => ({ ...prev, [d.patient_id]: d }))
          setFeed((prev) => [{ id: `${Date.now()}-${Math.random()}`, kind: 'vital', at: new Date().toISOString(), text: `${d.patient_code}: HR ${d.values.hr} · SpO₂ ${d.values.spo2}% · BP ${d.values.sbp}/${d.values.dbp} · Temp ${d.values.temp} · RR ${d.values.rr} — ${LEVEL_LABEL[d.risk?.risk_level] || d.risk?.risk_level || '—'} (${sourceLabel(d.source)})`, tone: d.alert ? 'red' : d.risk?.risk_level === 'review' ? 'amber' : 'teal' }, ...prev].slice(0, 40))
          return
        }
        if (msg.type === 'alert' || msg.type === 'alert_update') {
          const d = msg.data
          setFeed((prev) => [{ id: `${Date.now()}-${Math.random()}`, kind: 'alert', at: new Date().toISOString(), text: `${d.patient_code ? d.patient_code + ': ' : ''}${d.title || ('Alert #' + d.id + ' ' + d.status)}${d.reason ? ' — ' + String(d.reason).slice(0, 120) : ''}`, tone: d.level === 'urgent_escalation' ? 'red' : 'amber' }, ...prev].slice(0, 40))
          return
        }
        if (msg.type === 'monitoring_gap' || msg.type === 'device_status' || msg.type === 'simulator_event') {
          setFeed((prev) => [{ id: `${Date.now()}-${Math.random()}`, kind: msg.type, at: new Date().toISOString(), text: msg.type === 'device_status' ? `${msg.data.patient_code}: device ${msg.data.connected ? 'connected' : 'disconnected'}` : msg.type === 'monitoring_gap' ? `${msg.data.patient_code}: ${msg.data.message}` : `${msg.data.patient_code || 'simulator'}: ${humanize(msg.data.event)}`, tone: 'slate' }, ...prev].slice(0, 40))
        }
      } catch { /* ignore malformed frames */ }
    }
    return () => { ws.close(); wsRef.current = null }
  }, [])

  const simAction = async (action: string, body?: any) => {
    setBusy(action)
    try {
      const r = await api.post(`/devices/simulator/${action}`, body || {})
      setSim(r.data)
      if (action === 'start' && r.data.patient_ids?.length) setInjectPatient(r.data.patient_ids[0])
    } catch (e) { setError(errMsg(e)) } finally { setBusy('') }
  }
  const inject = async () => {
    if (injectPatient === '') return
    setBusy('inject')
    try { const r = await api.post('/devices/simulator/inject', { patient_id: Number(injectPatient), event: injectEvent }); setSim(r.data) }
    catch (e) { setError(errMsg(e)) } finally { setBusy('') }
  }

  const rows = useMemo(() => {
    const list = overview?.patients || []
    return list.map((r: any) => {
      const lv = liveById[r.patient_id]
      if (lv && lv.recorded_at && (!r.latest || new Date(lv.recorded_at) >= new Date(r.latest.recorded_at))) {
        return { ...r, latest: { ...(r.latest || {}), ...lv.values, recorded_at: lv.recorded_at, source: lv.source, is_simulated: lv.is_simulated },
          risk: lv.risk ? { ...(r.risk || {}), risk_level: lv.risk.risk_level, risk_score: lv.risk.risk_score } : r.risk,
          freshness_minutes: Math.max(0, (Date.now() - new Date(lv.recorded_at).getTime()) / 60000), fresh: true, _ws: true }
      }
      return r
    })
  }, [overview, liveById])

  const liveCount = rows.filter((r: any) => r.latest && r.latest.source !== 'monitoring_record').length

  return (
    <div className="space-y-4">
      <PageHeader title="Patient Monitoring" subtitle="Latest observations, freshness, early-warning level and open alerts per patient. Live device updates arrive over WebSockets."
        actions={<Badge tone={wsConnected ? 'green' : 'slate'}><span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'}`} /> WebSocket {wsConnected ? 'connected' : 'offline'}</Badge>} />

      {error && <ErrorBox error={error} onRetry={load} />}

      <Card title="Live monitoring session" subtitle="Home device stream — observations are tagged with their source and flow through the monitoring, risk and alert pipeline in real time."
          actions={<Badge tone={sim?.status === 'running' ? 'green' : sim?.status === 'paused' ? 'amber' : 'slate'}>{humanize(sim?.status || 'stopped')}</Badge>}>
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-40"><Field label="Scenario"><select className="input" value={scenario} onChange={(e) => setScenario(e.target.value)} disabled={roleIn('nurse', 'caregiver', 'researcher')}>
              <option value="mixed">Mixed events</option><option value="normal">Normal readings</option><option value="deterioration">Progressive deterioration</option><option value="outage">Device outage</option>
            </select></Field></div>
            <div className="w-28"><Field label="Interval (s)"><input className="input" type="number" min={0.5} max={60} value={intervalS} onChange={(e) => setIntervalS(Number(e.target.value))} disabled={roleIn('nurse', 'caregiver', 'researcher')} /></Field></div>
            <div className="flex gap-2 flex-wrap">
              {roleIn('admin', 'doctor') ? (<>
                <Button onClick={() => simAction('start', { scenario, interval_s: intervalS })} disabled={!!busy || sim?.status === 'running'}><Play size={15} /> Start</Button>
                {sim?.status === 'running' && <Button variant="outline" onClick={() => simAction('pause')} disabled={!!busy}><Pause size={15} /> Pause</Button>}
                {sim?.status === 'paused' && <Button variant="outline" onClick={() => simAction('resume')} disabled={!!busy}><Play size={15} /> Resume</Button>}
                <Button variant="outline" onClick={() => simAction('stop')} disabled={!!busy || sim?.status === 'stopped'}><CircleStop size={15} /> Stop</Button>
              </>) : <span className="text-xs text-slate-500">View-only: only a doctor or administrator can control the monitoring session.</span>}
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 mt-4 text-xs">
            {[['Status', humanize(sim?.status || 'stopped')], ['Ticks', sim?.stats?.ticks ?? 0], ['Readings', sim?.stats?.readings ?? 0], ['Alerts raised', sim?.stats?.alerts ?? 0], ['WebSocket clients', sim?.ws_clients ?? 0]].map(([k, v]) => (
              <div key={k as string} className="rounded-lg bg-slate-50 border border-slate-100 px-3 py-2"><div className="text-[10px] uppercase tracking-wide text-slate-400">{k}</div><div className="font-semibold text-navy">{v}</div></div>
            ))}
          </div>
          {roleIn('admin', 'doctor') && sim?.status !== 'stopped' && (sim?.patients?.length || 0) > 0 && (
            <div className="flex flex-wrap items-end gap-2 mt-4 pt-4 border-t border-slate-100">
              <div className="w-56"><Field label="Patient in live session"><select className="input" value={injectPatient} onChange={(e) => setInjectPatient(Number(e.target.value))}>
                {(sim?.patients || []).map((p: any) => <option key={p.id} value={p.id}>{p.code}{p.disconnected ? ' (disconnected)' : ''}</option>)}
              </select></Field></div>
              <div className="w-48"><Field label="Inject event"><select className="input" value={injectEvent} onChange={(e) => setInjectEvent(e.target.value)}>
                <option value="abnormal">Abnormal reading</option><option value="sudden_change">Sudden change</option><option value="missing">Missing observations</option>
                <option value="delayed">Delayed observation</option><option value="disconnect">Device disconnect</option><option value="recovery">Recovery</option>
              </select></Field></div>
              <Button variant="outline" onClick={inject} disabled={busy === 'inject'}><Syringe size={15} /> Inject event</Button>
              <span className="text-[11px] text-slate-500">Events let you exercise the monitoring pipeline: abnormal reading, sudden change, data gap, delay, disconnect, recovery.</span>
            </div>
          )}
        </Card>

      {loading ? <Loading /> : (
        <Card title="Monitored patients"
          subtitle={`${overview?.counts?.total || 0} patients · ${liveCount} with live device or clinician observations · updated ${fmtDateTime(overview?.as_of)}`}
          pad={false}>
          {rows.length === 0 && (
            <Empty icon={WifiOff} title="No patients to display" hint="No patients are assigned to your account yet." />
          )}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1080px]">
              <thead><tr>
                <th className="th">Patient</th><th className="th">Latest readings</th><th className="th">Recorded</th><th className="th">Freshness</th>
                <th className="th">Source</th><th className="th">Risk signal</th><th className="th">Early warning</th><th className="th">Monitoring status</th><th className="th">Open alerts</th>
              </tr></thead>
              <tbody>
                {rows.map((r: any) => {
                  const l = r.latest
                  const stale = r.missing?.is_missing
                  return (
                    <tr key={r.patient_id} className="hover:bg-slate-50">
                      <td className="td"><Link to={`/patients/${r.patient_id}`} className="font-medium text-navy hover:text-teal-700 hover:underline">{r.name}</Link>
                        <div className="text-[11px] text-slate-400 font-mono">{r.code} · {r.monitoring_frequency}</div></td>
                      <td className="td text-xs whitespace-nowrap">{l ? (<span className="inline-flex gap-2 flex-wrap">
                          <span>HR <b>{l.hr ?? '—'}</b></span><span>SpO₂ <b>{l.spo2 ?? '—'}</b></span><span>BP <b>{l.sbp ?? '—'}/{l.dbp ?? '—'}</b></span><span>T <b>{l.temp ?? '—'}</b></span><span>RR <b>{l.rr ?? '—'}</b></span>{l.glucose !== null && l.glucose !== undefined && <span>Glu <b>{l.glucose}</b></span>}
                        </span>) : <span className="text-slate-400">no observation</span>}</td>
                      <td className="td text-xs whitespace-nowrap">{l ? fmtDateTime(l.recorded_at) : '—'}</td>
                      <td className="td">{l ? (r.fresh ? <Badge tone="green">{Math.round(r.freshness_minutes)} min ago</Badge> : <Badge tone="amber">stale · {Math.round(r.freshness_minutes)} min</Badge>) : <Badge tone="slate">no data</Badge>}</td>
                      <td className="td">{l ? <Badge tone={l.source === 'monitoring_record' ? 'slate' : l.source === 'device_stream' ? 'teal' : 'blue'}>{sourceLabel(l.source)}</Badge> : '—'}</td>
                      <td className="td">{r.risk ? <Badge tone={riskTone(r.risk.risk_level)}>{LEVEL_LABEL[r.risk.risk_level] || humanize(r.risk.risk_level)}</Badge> : <span className="text-xs text-slate-400">not assessed</span>}</td>
                      <td className="td">{r.early_warning ? <Badge tone={riskTone(r.early_warning.level)}>{LEVEL_LABEL[r.early_warning.level] || humanize(r.early_warning.level)}</Badge> : '—'}
                        {r.early_warning?.is_stale && <div className="text-[10px] text-amber-600 mt-0.5">reading is stale</div>}</td>
                      <td className="td">{stale ? <Badge tone="amber">missing observations</Badge> : <span className="text-xs text-slate-500">{humanize(r.monitoring_status)}</span>}
                        {r._ws && <div className="text-[10px] text-teal-600 mt-0.5">updated via WebSocket</div>}</td>
                      <td className="td">{r.open_alerts > 0 ? <Badge tone="red">{r.open_alerts} open</Badge> : <span className="text-xs text-slate-400">none</span>}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card title="Live event feed" subtitle="WebSocket messages from the device stream, alert workflow and early-warning engine" actions={<span className="text-[11px] text-slate-400 flex items-center gap-1"><Radio size={12} /> {wsConnected ? 'listening' : 'not connected'}</span>}>
        {feed.length === 0 ? <Empty title="No live events yet" hint="Start the live monitoring session above or record a clinician observation to see events stream in." /> : (
          <div className="space-y-1.5 max-h-72 overflow-y-auto pr-1">
            {feed.map((f) => (
              <div key={f.id} className="flex items-start gap-2 text-xs">
                <span className="text-slate-400 whitespace-nowrap font-mono">{new Date(f.at).toLocaleTimeString()}</span>
                <Badge tone={f.tone}>{humanize(f.kind)}</Badge>
                <span className="text-slate-700 break-words">{f.text}</span>
              </div>
            ))}
          </div>
        )}
      </Card>
      <div className="text-[11px] text-slate-400 text-center">Freshness limit 90 min · old readings are flagged stale and never treated as current · decision-support prototype.</div>
    </div>
  )
}
