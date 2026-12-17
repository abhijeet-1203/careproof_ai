import { useEffect, useState } from 'react'
import { KeyRound, Plus, RefreshCw, Save, Wifi } from 'lucide-react'
import { api, errMsg } from '../api'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Note, PageHeader } from '../components/ui'
import { fmtDateTime, humanize } from '../utils'

export default function SettingsPage() {
  const { user, roleIn } = useAuth()
  const isAdmin = roleIn('admin')
  const [settings, setSettings] = useState<any>(null)
  const [ew, setEw] = useState<any>(null)
  const [users, setUsers] = useState<any[]>([])
  const [devices, setDevices] = useState<any[]>([])
  const [logs, setLogs] = useState<any[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const [showUser, setShowUser] = useState(false)
  const [userForm, setUserForm] = useState<any>({ email: '', name: '', role: 'nurse', password: '' })
  const [showDevice, setShowDevice] = useState(false)
  const [deviceForm, setDeviceForm] = useState<any>({ provider: 'rest_api', name: '', endpoint: '', auth_type: 'bearer', device_identifier: '', refresh_interval_s: 30, supported_params: 'hr, spo2' })

  const load = () => {
    setError('')
    const reqs: Promise<any>[] = [api.get('/settings'), api.get('/devices')]
    if (isAdmin) { reqs.push(api.get('/users'), api.get('/audit-logs?limit=60')) }
    Promise.all(reqs).then(([s, d, u, l]) => {
      setSettings(s.data); setEw(JSON.parse(JSON.stringify(s.data.early_warning))); setDevices(d.data)
      if (u) setUsers(u.data); if (l) setLogs(l.data)
    }).catch((e) => setError(errMsg(e))).finally(() => setLoading(false))
  }
  useEffect(() => { setLoading(true); load() }, [])

  const changePw = async () => {
    setBusy('pw'); setMsg('')
    try { await api.post('/auth/change-password', pw); setPw({ current_password: '', new_password: '' }); setMsg('Password changed.') }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const saveEw = async () => {
    setBusy('ew'); setMsg('')
    try { const r = await api.put('/settings', { early_warning: ew }); setSettings({ ...settings, early_warning: r.data.early_warning }); setMsg('Early-warning thresholds saved. New evaluations use the updated configuration.') }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const addUser = async () => {
    setBusy('user')
    try { await api.post('/users', userForm); setShowUser(false); setUserForm({ email: '', name: '', role: 'nurse', password: '' }); setMsg('User created'); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const toggleUser = async (u: any) => {
    try { await api.patch(`/users/${u.id}`, { is_active: !u.is_active }); load() } catch (e) { setMsg(errMsg(e)) }
  }
  const testDevice = async (d: any) => {
    setBusy(`dev-${d.id}`)
    try { const r = await api.post(`/devices/${d.id}/test`); setMsg(`Adapter "${d.name}": ${r.data.status} — ${r.data.message}`); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const addDevice = async () => {
    setBusy('device')
    try {
      await api.post('/devices', { ...deviceForm, refresh_interval_s: Number(deviceForm.refresh_interval_s), supported_params: deviceForm.supported_params.split(',').map((s: string) => s.trim()).filter(Boolean) })
      setShowDevice(false); setMsg('Device adapter registered'); load()
    } catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }
  const resetDemo = async () => {
    if (!window.confirm('Reset the monitoring dataset? This regenerates all patient records, observations, assessments and reports (users and settings are kept) and retrains the models. It can take ~1 minute.')) return
    setBusy('reset'); setMsg('Resetting monitoring data and retraining models…')
    try { const r = await api.post('/admin/reset-data'); setMsg(r.data.message); load() }
    catch (e) { setMsg(errMsg(e)) } finally { setBusy('') }
  }

  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={load} />

  return (
    <div className="space-y-4">
      <PageHeader title="Settings" subtitle="Profile, role-based user administration, configurable early-warning thresholds, device adapters, audit trail and data controls." />
      {msg && <Note tone="teal">{msg}</Note>}

      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="My profile">
          <div className="text-sm"><div className="font-semibold text-navy">{user?.name}</div><div className="text-xs text-slate-500">{user?.email}</div>
            <Badge tone="navy" className="mt-2 capitalize">{user?.role}</Badge>
            <div className="mt-2 flex flex-wrap gap-1">{(user?.capabilities || []).slice(0, 8).map((c) => <span key={c} className="text-[10px] rounded bg-slate-100 px-1.5 py-0.5 text-slate-500">{humanize(c)}</span>)}</div></div>
          <div className="mt-4 border-t border-slate-100 pt-3 space-y-2">
            <div className="text-sm font-medium text-navy flex items-center gap-1.5"><KeyRound size={14} /> Change password</div>
            <Field label="Current password"><input className="input" type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label="New password (min 8 chars)"><input className="input" type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Button size="sm" onClick={changePw} disabled={busy === 'pw' || !pw.current_password || pw.new_password.length < 8}>Update password</Button>
          </div>
        </Card>

        <Card title="Dataset & data sources" className="lg:col-span-2">
          <div className="grid sm:grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div className="text-[10px] uppercase tracking-wide text-slate-400">Dataset notice</div>
              <div className="text-slate-700 mt-1">{settings?.dataset_info?.notice || settings?.notice}</div>
              <div className="text-slate-400 mt-1">Generated {fmtDateTime(settings?.dataset_info?.generated_at)} · {settings?.dataset_info?.source}</div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div className="text-[10px] uppercase tracking-wide text-slate-400">Monitoring dataset contents</div>
              <div className="text-slate-700 mt-1">{settings?.seed_stats ? `${settings.seed_stats.patients} patients · ${settings.seed_stats.vital_readings} readings · ${settings.seed_stats.caregivers} caregivers · ${settings.seed_stats.equipment} equipment · ${settings.seed_stats.incidents} incidents` : '—'}</div>
              <div className="text-slate-400 mt-1">Methodology {settings?.methodology_version} · model {settings?.model_version}</div>
            </div>
          </div>
          {isAdmin && (
            <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl bg-amber-50 border border-amber-200 p-3">
              <div className="text-xs text-amber-900 flex-1 min-w-[220px]">Reset Monitoring Data regenerates the full monitoring dataset, retrains the ML models and recomputes baseline assessments. Users, standards and settings are preserved.</div>
              <Button variant="outline" onClick={resetDemo} disabled={busy === 'reset'}><RefreshCw size={14} className={busy === 'reset' ? 'animate-spin' : ''} /> {busy === 'reset' ? 'Resetting…' : 'Reset Monitoring Data'}</Button>
            </div>
          )}
          <div className="mt-3 text-xs text-slate-500">External ingestion webhook: <code className="bg-slate-100 px-1.5 py-0.5 rounded">POST /api/ingest/observations</code> with header <code className="bg-slate-100 px-1.5 py-0.5 rounded">X-Device-Key</code> · key: <code className="bg-slate-100 px-1.5 py-0.5 rounded">{settings?.device_ingest_key}</code> (send a patient_code and parameters; source is recorded as device_api).</div>
        </Card>
      </div>

      <Card title="Home-adapted early-warning thresholds" subtitle={settings?.early_warning_note}
        actions={isAdmin && ew && <Button onClick={saveEw} disabled={busy === 'ew'}><Save size={15} /> {busy === 'ew' ? 'Saving…' : 'Save thresholds'}</Button>}>
        {ew && (
          <>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <Field label="Freshness limit (minutes)"><input className="input" type="number" disabled={!isAdmin} value={ew.freshness_minutes} onChange={(e) => setEw({ ...ew, freshness_minutes: Number(e.target.value) })} /></Field>
              <Field label="Missing observation multiplier"><input className="input" type="number" step="0.1" disabled={!isAdmin} value={ew.missing_observation_multiplier} onChange={(e) => setEw({ ...ew, missing_observation_multiplier: Number(e.target.value) })} /></Field>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-3">
              {Object.entries(ew.thresholds || {}).map(([param, vals]: any) => (
                <div key={param} className="rounded-xl border border-slate-200 p-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-navy mb-2">{param === 'spo2' ? 'SpO₂' : humanize(param)}</div>
                  <div className="grid grid-cols-2 gap-2">
                    {Object.entries(vals).map(([k, v]: any) => (
                      <label key={k} className="block"><span className="text-[10px] text-slate-500">{humanize(k)}</span>
                        <input className="input py-1 text-xs" type="number" step="0.1" disabled={!isAdmin} value={v} onChange={(e) => setEw({ ...ew, thresholds: { ...ew.thresholds, [param]: { ...vals, [k]: Number(e.target.value) } } })} /></label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div className="text-[11px] text-slate-400 mt-2">{ew.note}</div>
          </>
        )}
      </Card>

      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Device & external API adapters" subtitle="Provider-based adapters. Unconfigured adapters report their status explicitly — nothing is silently faked."
          actions={roleIn('admin', 'doctor') && <Button size="sm" variant="outline" onClick={() => setShowDevice(true)}><Plus size={14} /> Add adapter</Button>}>
          <div className="space-y-2">
            {devices.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-200 p-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-medium text-navy">{d.name}</span>
                  <Badge tone={d.status === 'configured' || d.status === 'mock_ready' ? 'green' : d.status === 'error' ? 'red' : 'amber'}>{humanize(d.status)}</Badge>
                  <span className="text-[11px] text-slate-400">{humanize(d.provider)}</span>
                  <span className="ml-auto">{roleIn('admin', 'doctor') && <Button size="sm" variant="ghost" onClick={() => testDevice(d)} disabled={busy === `dev-${d.id}`}><Wifi size={13} /> {busy === `dev-${d.id}` ? 'Testing…' : 'Test connection'}</Button>}</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-1">{d.status_note}</div>
                <div className="text-[10px] text-slate-400 mt-1">{d.endpoint ? `Endpoint: ${d.endpoint} · ` : ''}{d.auth_type !== 'none' ? `Auth: ${d.auth_type}${d.auth_secret_masked ? ' (' + d.auth_secret_masked + ')' : ''} · ` : ''}{d.supported_params?.length ? `Params: ${d.supported_params.join(', ')} · ` : ''}{d.refresh_interval_s ? `Refresh ${d.refresh_interval_s}s · ` : ''}{d.last_connected_at ? `Last tested ${fmtDateTime(d.last_connected_at)}` : 'Never tested'}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Role-based access control" subtitle="Permissions are enforced server-side on every endpoint">
          <div className="space-y-1.5 text-xs">
            {[['Administrator', 'All access: users, standards configuration, settings, reset, clinical actions, analytics, reports.'],
              ['Doctor / Clinical Supervisor', 'All clinical data, care plans, analyses, alerts, incidents, devices, reports.'],
              ['Nurse', 'Assigned patients only: observations, care documentation, acknowledge alerts, report incidents, assigned-patient reports.'],
              ['Caregiver', 'Assigned patients only: care documentation, report incidents, assigned-patient reports.'],
              ['Researcher / Auditor', 'Read-only de-identified analytics, CareProof, research workspace, exports.']].map(([r, d]) => (
              <div key={r} className="flex gap-2 border-b border-slate-100 pb-1.5"><span className="font-semibold text-navy w-44 shrink-0">{r}</span><span className="text-slate-600">{d}</span></div>
            ))}
          </div>
        </Card>
      </div>

      {isAdmin && (
        <>
          <Card title="User management" subtitle={`${users.length} users`} actions={<Button size="sm" onClick={() => setShowUser(true)}><Plus size={14} /> Add user</Button>} pad={false}>
            <div className="overflow-x-auto"><table className="w-full min-w-[720px]">
              <thead><tr><th className="th">Name</th><th className="th">Email</th><th className="th">Role</th><th className="th">Status</th><th className="th">Created</th><th className="th"></th></tr></thead>
              <tbody>{users.map((u) => (
                <tr key={u.id}><td className="td text-sm">{u.name}</td><td className="td text-xs">{u.email}</td><td className="td"><Badge tone="navy" className="capitalize">{u.role}</Badge></td>
                  <td className="td">{u.is_active ? <Badge tone="green">active</Badge> : <Badge tone="slate">inactive</Badge>}</td><td className="td text-xs">{fmtDateTime(u.created_at)}</td>
                  <td className="td text-right">{u.id !== user?.id && <Button size="sm" variant="outline" onClick={() => toggleUser(u)}>{u.is_active ? 'Deactivate' : 'Activate'}</Button>}</td></tr>))}
              </tbody></table></div>
          </Card>

          <Card title="Audit log" subtitle="Latest 60 security-relevant actions" pad={false}>
            {logs.length === 0 ? <Empty title="No audit entries" /> : (
              <div className="overflow-x-auto max-h-[420px]"><table className="w-full min-w-[820px]">
                <thead className="sticky top-0"><tr><th className="th">When</th><th className="th">User</th><th className="th">Role</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Detail</th><th className="th">IP</th></tr></thead>
                <tbody>{logs.map((l) => (
                  <tr key={l.id}><td className="td text-xs whitespace-nowrap">{fmtDateTime(l.at)}</td><td className="td text-xs">{l.user_email}</td><td className="td text-xs">{l.user_role}</td>
                    <td className="td text-xs font-medium">{humanize(l.action)}</td><td className="td text-xs">{l.entity} {l.entity_id || ''}</td><td className="td text-[11px] text-slate-500 max-w-[300px]">{l.detail || '—'}</td><td className="td text-[11px]">{l.ip_address || '—'}</td></tr>))}
                </tbody></table></div>
            )}
          </Card>
        </>
      )}

      <Modal open={showUser} title="Add user" onClose={() => setShowUser(false)}>
        <div className="space-y-3">
          <Field label="Name"><input className="input" value={userForm.name} onChange={(e) => setUserForm({ ...userForm, name: e.target.value })} /></Field>
          <Field label="Email"><input className="input" type="email" value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}>{['admin', 'doctor', 'nurse', 'caregiver', 'researcher'].map((r) => <option key={r} value={r}>{humanize(r)}</option>)}</select></Field>
          <Field label="Temporary password (min 6 chars)"><input className="input" type="text" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowUser(false)}>Cancel</Button><Button onClick={addUser} disabled={busy === 'user' || userForm.name.length < 2 || userForm.password.length < 6}>Create user</Button></div>
      </Modal>

      <Modal open={showDevice} title="Register device adapter" onClose={() => setShowDevice(false)}>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Provider"><select className="input" value={deviceForm.provider} onChange={(e) => setDeviceForm({ ...deviceForm, provider: e.target.value })}><option value="rest_api">REST API</option><option value="mock">Mock (test stream)</option><option value="webhook">Webhook</option><option value="mqtt">MQTT (optional)</option></select></Field>
          <Field label="Name"><input className="input" value={deviceForm.name} onChange={(e) => setDeviceForm({ ...deviceForm, name: e.target.value })} /></Field>
          <div className="col-span-2"><Field label="Endpoint (for REST API / webhook)"><input className="input" value={deviceForm.endpoint} onChange={(e) => setDeviceForm({ ...deviceForm, endpoint: e.target.value })} placeholder="https://…" /></Field></div>
          <Field label="Auth type"><select className="input" value={deviceForm.auth_type} onChange={(e) => setDeviceForm({ ...deviceForm, auth_type: e.target.value })}><option value="none">none</option><option value="bearer">bearer</option><option value="api_key">api_key</option></select></Field>
          <Field label="Device identifier"><input className="input" value={deviceForm.device_identifier} onChange={(e) => setDeviceForm({ ...deviceForm, device_identifier: e.target.value })} /></Field>
          <Field label="Refresh interval (s)"><input className="input" type="number" value={deviceForm.refresh_interval_s} onChange={(e) => setDeviceForm({ ...deviceForm, refresh_interval_s: e.target.value })} /></Field>
          <Field label="Supported params (comma separated)"><input className="input" value={deviceForm.supported_params} onChange={(e) => setDeviceForm({ ...deviceForm, supported_params: e.target.value })} /></Field>
        </div>
        <Note tone="amber">Never enter credentials for a service you have not verified. A REST/MQTT adapter only becomes active after a successful connection test; no external credentials are invented.</Note>
        <div className="flex justify-end gap-2 mt-4"><Button variant="outline" onClick={() => setShowDevice(false)}>Cancel</Button><Button onClick={addDevice} disabled={busy === 'device' || deviceForm.name.trim().length < 2}>Register adapter</Button></div>
      </Modal>
    </div>
  )
}
