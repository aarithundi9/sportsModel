import { useQuery } from '@tanstack/react-query'

export async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(`/api/${path}`)
  if (r.status === 401) { window.location.href = "/login"; throw new Error("signed out") }
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  const ct = r.headers.get('content-type') ?? ''
  return (ct.includes('json') ? r.json() : r.text()) as Promise<T>
}

export function useApi<T>(path: string | null, opts: { refetch?: number } = {}) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => getJSON<T>(path!),
    enabled: path !== null,
    refetchInterval: opts.refetch,
    staleTime: 20_000,
  })
}

export type Strategy = {
  strat: string; name: string; desc: string; placed: number; fills: number; settled_fills: number
  games: number; target_games: number; paid: number; pnl: number; roi: number | null
  ci_lo: number | null; ci_hi: number | null; t: number | null; open_pnl_fills: number
  win_rate: number | null; adverse: Record<string, number | null>
  origin?: { id: string; title: string; report: string }
}

export type Game = {
  event: string; league: string; away: string; home: string; matchup: string; start: string
  period: string | null; finished: boolean; live: boolean; score: string | null
  home_score: number | null; away_score: number | null; pnl?: number | null; fills?: number
}

export type GameRow = {
  event: string; matchup: string; start: string; score: string | null; league: string; settled: boolean
  pnl_total: number; paid_total: number; [k: string]: unknown
}

export type EquityPoint = { start: string; event: string; matchup: string; total: number; [k: string]: unknown }

export type StreamInfo = { stream: string; files: number; bytes: number; rows: number; last: string | null; days: { day: string; bytes: number }[] }

export type Overview = {
  strategies: Strategy[]; pnl_total: number; paid_total: number; games_recorded: number; games_finished: number
  live: Game[]; upcoming: Game[]; recent: GameRow[]; equity: EquityPoint[]; system: StreamInfo[]
}

export type Fill = {
  ts: string; strat: string; event: string; matchup?: string; market: string; side: string; px: number
  qty: number; cost: number; fee?: number; how: string; y: number | null; pnl: number | null
}

export type Research = {
  id: string; title: string; area: string; venue: string; hypothesis: string
  status: 'pass' | 'fail' | 'live' | 'mixed'; prereg: boolean; key: string; report: string; updated: string | null
  paper: string[]
}
