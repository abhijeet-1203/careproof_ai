export function fmtDate(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return String(iso)
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

export function fmtDateTime(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return String(iso)
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export function round(n: any, digits = 1): string {
  if (n === null || n === undefined || isNaN(Number(n))) return '—'
  return Number(n).toFixed(digits)
}

export function riskTone(level?: string | null): string {
  if (!level) return 'slate'
  if (level === 'urgent' || level === 'urgent_escalation' || level === 'critical' || level === 'high') return 'red'
  if (level === 'review' || level === 'review_required' || level === 'medium') return 'amber'
  if (level === 'normal' || level === 'low' || level === 'informational') return 'green'
  return 'slate'
}

export function gateTone(status?: string | null): string {
  return status === 'blocked' ? 'red' : status === 'pass' ? 'green' : 'slate'
}

export function scoreTone(score?: number | null): string {
  if (score === null || score === undefined) return 'slate'
  if (score >= 85) return 'green'
  if (score >= 70) return 'teal'
  if (score >= 50) return 'amber'
  return 'red'
}

export function equipTone(status?: string | null): string {
  if (status === 'operational') return 'green'
  if (status === 'maintenance_due') return 'amber'
  if (status === 'calibration_expired') return 'orange'
  if (status === 'under_repair') return 'red'
  return 'slate'
}

export const LEVEL_LABEL: Record<string, string> = {
  informational: 'Informational',
  review_required: 'Review required',
  urgent_escalation: 'Urgent clinical escalation',
  normal: 'Normal monitoring',
  review: 'Needs clinical review',
  urgent: 'Urgent escalation review',
}

export function humanize(s?: string | null): string {
  if (!s) return '—'
  return s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

export function downloadUrl(url: string): string {
  // download endpoints require the bearer token, so fetch as blob and trigger a save
  return url
}

export async function downloadWithAuth(api: any, url: string, filename: string) {
  const res = await api.get(url.replace(/^\/api/, ''), { responseType: 'blob' })
  const blob = new Blob([res.data])
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 4000)
}

const SOURCE_LABELS: Record<string, string> = {
  monitoring_record: 'Monitoring record',
  device_stream: 'Device stream',
  manual: 'Clinician entry',
  device_api: 'Device gateway',
  rule_engine: 'Early-warning rules',
  ml_risk_model: 'Risk model',
  ml_risk_model_live: 'Risk model',
}

export function sourceLabel(source?: string | null): string {
  if (!source) return '—'
  return SOURCE_LABELS[source] || humanize(source)
}
