export const money = (v: number | null | undefined, digits = 0) =>
  v == null || Number.isNaN(v)
    ? '—'
    : `${v < 0 ? '−' : v > 0 ? '+' : ''}$${Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })}`

export const usd = (v: number | null | undefined) =>
  v == null ? '—' : `$${Math.round(v).toLocaleString()}`

export const pct = (v: number | null | undefined, digits = 1, sign = true) =>
  v == null || Number.isNaN(v) ? '—' : `${sign && v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v * 100).toFixed(digits)}%`

export const cents = (v: number | null | undefined, digits = 1) =>
  v == null ? '—' : `${(v * 100).toFixed(digits)}¢`

export const num = (v: number | null | undefined, digits = 1) =>
  v == null || Number.isNaN(v) ? '—' : v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits })

export const bytes = (b: number) => {
  const u = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++ }
  return `${b.toFixed(b < 10 && i > 0 ? 1 : 0)} ${u[i]}`
}

const tz = Intl.DateTimeFormat().resolvedOptions().timeZone
export const day = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: tz }) : '—'
export const dayYear = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric', timeZone: tz }) : '—'
export const time = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', timeZone: tz }) : '—'
export const dateTime = (iso: string | null | undefined) =>
  iso ? `${day(iso)}, ${time(iso)}` : '—'

export const ago = (iso: string | null | undefined) => {
  if (!iso) return 'never'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 90) return `${Math.max(0, Math.round(s))}s ago`
  if (s < 5400) return `${Math.round(s / 60)} min ago`
  if (s < 172800) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} days ago`
}

export const tone = (v: number | null | undefined) =>
  v == null || v === 0 ? 'text-zinc-300' : v > 0 ? 'text-up' : 'text-down'

export const STRAT_COLORS: Record<string, string> = { S1: '#34d399', S1b: '#14b8a6', S1s: '#0ea5e9', S2: '#60a5fa', S2m: '#6366f1', S3: '#f59e0b', S4: '#c084fc', S4p: '#e879f9', total: '#64748b' }

/** Polymarket slug -> readable market name, e.g. "asc-nba-tor-orl-2026-12-26-pos-3pt5" -> "Spread +3.5". */
export function marketName(slug: string, _event?: string) {
  const m = slug.match(/^([a-z]+)-(?:nba|nfl)-[a-z]+-[a-z]+-\d{4}-\d{2}-\d{2}-?(.*)$/)
  if (!m) return slug
  const label: Record<string, string> = { aec: 'Moneyline', asc: 'Spread', tsc: 'Total', astatc: 'Prop' }
  const rest = m[2].replace(/-?v\d+$/, '').replace(/(\d+)pt(\d)/g, '$1.$2').replace(/^pos-/, '+').replace(/^neg-/, '−').replaceAll('-', ' ')
  return `${label[m[1]] ?? m[1]}${rest ? ` ${rest}` : ''}`
}
