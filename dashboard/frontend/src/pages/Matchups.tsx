import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Search, X } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../lib/api'
import { day, dayYear, num, pct } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, Input, Page, Select, Skeleton, Stat, Table, Tabs, td } from '../components/ui'
import { TooltipBox, axis, grid } from '../components/chart'

type Rates = { n: number; avg: number | null; median: number | null; over?: number; rate?: number }
type PlayerHit = { player_id: string; player: string; team: string; games: number; last: string }
type PlayerData = {
  player: string; team: string; pid: string; stat: string; opp: string | null; line: number | null
  summary: Record<'all' | 'last10' | 'last5' | 'this_season', Rates>; vs: Rates | null
  seasons: { season_label: string; avg: number; games: number }[]
  by_opp: { opp: string; avg: number; games: number }[]
  log: ({ date: string; season_label: string; team: string; opp: string; home: number; vs?: boolean } & Record<string, number | string | boolean>)[]
}
type H2H = {
  a: string; b: string; line: number | null
  summary: { meetings: number; a_wins: number; b_wins: number; avg_total: number | null; avg_margin_a: number | null; avg_a: number | null; avg_b: number | null; over?: number; over_rate?: number }
  context: Record<string, { games: number; pts_for: number | null; pts_against: number | null; avg_total: number | null }>
  meetings: { date: string; season_label: string; season_type: number; home: string; away: string; home_score: number; away_score: number; a_score: number; b_score: number; total: number; margin_a: number }[]
}

export default function Matchups() {
  const [sp, setSp] = useSearchParams()
  const mode = (sp.get('mode') as 'player' | 'teams') ?? 'player'
  const league = (sp.get('league') as 'nba' | 'nfl') ?? 'nba'
  const set = (k: Record<string, string | null>) => {
    const n = new URLSearchParams(sp)
    Object.entries(k).forEach(([a, b]) => (b == null || b === '' ? n.delete(a) : n.set(a, b)))
    setSp(n, { replace: true })
  }
  return (
    <Page title="Matchups" subtitle="Look up how a player or matchup has gone before. For your own speculation: past results, not a model."
      actions={<div className="flex gap-2">
        <Tabs value={league} onChange={v => set({ league: v, pid: null, opp: null, a: null, b: null, stat: null, line: null })} options={[{ value: 'nba', label: 'NBA' }, { value: 'nfl', label: 'NFL' }]} />
        <Tabs value={mode} onChange={v => set({ mode: v })} options={[{ value: 'player', label: 'Player vs team' }, { value: 'teams', label: 'Team head-to-head' }]} />
      </div>}>
      {mode === 'player' ? <PlayerView league={league} sp={sp} set={set} /> : <TeamView league={league} sp={sp} set={set} />}
    </Page>
  )
}

type ViewProps = { league: string; sp: URLSearchParams; set: (k: Record<string, string | null>) => void }

function useDebounced<T>(v: T, ms = 250) {
  const [d, setD] = useState(v)
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t) }, [v, ms])
  return d
}

function LineInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  const [v, setV] = useState(value)
  const d = useDebounced(v, 400)
  useEffect(() => { if (d !== value) onChange(d) }, [d]) // eslint-disable-line react-hooks/exhaustive-deps
  return <Input type="number" step="0.5" value={v} onChange={e => setV(e.target.value)} placeholder={placeholder} className="w-28" />
}

function PlayerView({ league, sp, set }: ViewProps) {
  const pid = sp.get('pid'), opp = sp.get('opp') ?? '', line = sp.get('line') ?? ''
  const stats = useApi<{ key: string; label: string }[]>(`matchups/stats?league=${league}`)
  const stat = sp.get('stat') ?? (league === 'nba' ? 'pts' : 'receiving_yds')
  const teams = useApi<string[]>(`matchups/teams?league=${league}`)
  const [q, setQ] = useState('')
  const dq = useDebounced(q)
  const hits = useApi<PlayerHit[]>(dq.length >= 2 ? `matchups/players?league=${league}&q=${encodeURIComponent(dq)}` : null)
  const qs = new URLSearchParams({ league, stat, ...(opp ? { opp } : {}), ...(line ? { line } : {}) })
  const p = useApi<PlayerData>(pid ? `matchups/player/${pid}?${qs}` : null)
  const statLabel = stats.data?.find(s => s.key === stat)?.label ?? stat

  return (
    <>
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <div className="relative min-w-64 flex-1">
            <label className="mb-1 block text-xs text-zinc-500">Player</label>
            {pid && p.data ? (
              <div className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm">
                <span><span className="font-medium text-zinc-100">{p.data.player}</span> <span className="text-zinc-500">· {p.data.team}</span></span>
                <button onClick={() => set({ pid: null })} className="text-zinc-500 hover:text-zinc-200"><X className="h-4 w-4" /></button>
              </div>
            ) : (
              <>
                <Search className="pointer-events-none absolute bottom-2.5 left-3 h-4 w-4 text-zinc-600" />
                <Input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Search e.g. Brunson, Jokić…" className="w-full pl-9" />
                {hits.data && q.length >= 2 && (
                  <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 shadow-2xl">
                    {hits.data.length ? hits.data.map(h => (
                      <button key={h.player_id} onClick={() => { set({ pid: h.player_id }); setQ('') }}
                        className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-zinc-800">
                        <span className="text-zinc-100">{h.player} <span className="text-zinc-500">· {h.team}</span></span>
                        <span className="text-xs text-zinc-500">{h.games} games · last {day(h.last)}</span>
                      </button>
                    )) : <div className="px-3 py-2 text-sm text-zinc-500">No players found</div>}
                  </div>
                )}
              </>
            )}
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-500">Stat</label>
            <Select value={stat} onChange={v => set({ stat: v })}>{stats.data?.map(s => <option key={s.key} value={s.key}>{s.label}</option>)}</Select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-500">Against</label>
            <Select value={opp} onChange={v => set({ opp: v })}><option value="">Any opponent</option>{teams.data?.map(t => <option key={t} value={t}>{t}</option>)}</Select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-500">Line (over)</label>
            <LineInput key={`${pid}-${stat}`} value={line} onChange={v => set({ line: v })} placeholder="e.g. 24.5" />
          </div>
        </div>
      </Card>

      {!pid && <Empty>Pick a player to see their game log, averages and how often they clear a line, overall and against one team.</Empty>}
      {p.error && <ErrorBox error={p.error} />}
      {pid && p.isLoading && <Skeleton className="h-96" />}
      {p.data && <PlayerResult d={p.data} statLabel={statLabel} />}
    </>
  )
}

function RateStat({ label, r, line }: { label: string; r: Rates | null | undefined; line: number | null }) {
  if (!r || !r.n) return <Stat label={label} value="—" sub="no games" />
  return <Stat label={label} value={num(r.avg, 1)}
    sub={line != null && r.rate != null ? <><span className={r.rate >= 0.5 ? 'text-up' : 'text-down'}>Over {line} in {r.over}/{r.n}</span> ({pct(r.rate, 0, false)})</> : `median ${num(r.median, 1)} · ${r.n} games`} />
}

function PlayerResult({ d, statLabel }: { d: PlayerData; statLabel: string }) {
  const chart = useMemo(() => [...d.log].slice(0, 40).reverse().map(g => ({ ...g, v: g[d.stat] as number })), [d])
  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        {d.opp && <div className="ring-1 ring-emerald-500/30 rounded-2xl"><RateStat label={`vs ${d.opp}`} r={d.vs} line={d.line} /></div>}
        <RateStat label="Last 5" r={d.summary.last5} line={d.line} />
        <RateStat label="Last 10" r={d.summary.last10} line={d.line} />
        <RateStat label="This season" r={d.summary.this_season} line={d.line} />
        <RateStat label="Since 2023" r={d.summary.all} line={d.line} />
      </div>

      <Card title={`${statLabel}, last ${chart.length} games`} subtitle={d.opp ? `Games against ${d.opp} highlighted` : 'Newest on the right'}>
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={chart} margin={{ top: 5, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid {...grid} />
            <XAxis dataKey="date" tickFormatter={day} {...axis} minTickGap={20} />
            <YAxis {...axis} width={36} />
            {d.line != null && <ReferenceLine y={d.line} stroke="#f59e0b" strokeDasharray="5 4" label={{ value: `${d.line}`, fill: '#f59e0b', fontSize: 11, position: 'right' }} />}
            <Tooltip cursor={{ fill: 'rgba(148,163,184,0.15)' }} content={({ active, payload }) => {
              if (!active || !payload?.length) return null
              const g = payload[0].payload
              return <TooltipBox title={`${g.home ? 'vs' : '@'} ${g.opp} · ${dayYear(g.date)}`} rows={[{ label: statLabel, value: num(g.v, 0) }, ...(g.min != null && d.stat !== 'min' ? [{ label: 'Minutes', value: num(g.min, 0) }] : [])]} />
            }} />
            <Bar dataKey="v" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              {chart.map((g, i) => <Cell key={i} fill={d.opp && g.opp === d.opp ? '#34d399' : d.line != null ? (g.v > d.line ? '#3f9f7f' : '#94a3b8') : '#60a5fa'} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Game log" pad={false} className="lg:col-span-2">
          <div className="max-h-[520px] overflow-y-auto scroll-thin">
            <Table head={['Date', 'Opp', d.stat === 'pts' ? 'PTS' : statLabel, ...Object.keys(d.log[0] ?? {}).filter(k => ['min', 'pts', 'reb', 'ast', 'fg3m'].includes(k) && k !== d.stat).map(k => k.toUpperCase().replace('FG3M', '3PM'))]}>
              {d.log.map((g, i) => (
                <tr key={i} className={g.vs ? 'bg-emerald-500/5' : 'hover:bg-zinc-900/60'}>
                  <td className={`${td} text-zinc-400`}>{dayYear(g.date)}</td>
                  <td className={td}>{g.home ? 'vs' : '@'} {g.opp}</td>
                  <td className={`${td} font-semibold ${d.line != null ? ((g[d.stat] as number) > d.line ? 'text-up' : 'text-zinc-400') : 'text-zinc-100'}`}>{num(g[d.stat] as number, 0)}</td>
                  {Object.keys(g).filter(k => ['min', 'pts', 'reb', 'ast', 'fg3m'].includes(k) && k !== d.stat).map(k => <td key={k} className={`${td} text-zinc-400`}>{num(g[k] as number, 0)}</td>)}
                </tr>
              ))}
            </Table>
          </div>
        </Card>
        <div className="space-y-6">
          <Card title="By season" pad={false}>
            <Table head={['Season', 'Avg', 'Games']}>
              {d.seasons.map(s => <tr key={s.season_label}><td className={td}>{s.season_label}</td><td className={`${td} font-medium`}>{num(s.avg)}</td><td className={`${td} text-zinc-500`}>{s.games}</td></tr>)}
            </Table>
          </Card>
          <Card title="By opponent" subtitle="Average, best first" pad={false}>
            <div className="max-h-80 overflow-y-auto scroll-thin">
              <Table head={['Opp', 'Avg', 'Games']}>
                {d.by_opp.map(s => <tr key={s.opp} className={s.opp === d.opp ? 'bg-emerald-500/5' : ''}><td className={td}>{s.opp}</td><td className={`${td} font-medium`}>{num(s.avg)}</td><td className={`${td} text-zinc-500`}>{s.games}</td></tr>)}
              </Table>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}

function TeamView({ league, sp, set }: ViewProps) {
  const teams = useApi<string[]>(`matchups/teams?league=${league}`)
  const a = sp.get('a') ?? '', b = sp.get('b') ?? '', line = sp.get('line') ?? ''
  const h = useApi<H2H>(a && b ? `matchups/h2h?league=${league}&a=${a}&b=${b}${line ? `&line=${line}` : ''}` : null)
  const chart = useMemo(() => (h.data?.meetings ?? []).slice().reverse(), [h.data])

  return (
    <>
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          {(['a', 'b'] as const).map(k => (
            <div key={k}>
              <label className="mb-1 block text-xs text-zinc-500">{k === 'a' ? 'Team' : 'Opponent'}</label>
              <Select value={k === 'a' ? a : b} onChange={v => set({ [k]: v })} className="w-36">
                <option value="">Choose…</option>{teams.data?.map(t => <option key={t} value={t}>{t}</option>)}
              </Select>
            </div>
          ))}
          <div>
            <label className="mb-1 block text-xs text-zinc-500">Total points line</label>
            <LineInput key={`${a}-${b}`} value={line} onChange={v => set({ line: v })} placeholder={league === 'nba' ? 'e.g. 228.5' : 'e.g. 44.5'} />
          </div>
        </div>
      </Card>
      {!(a && b) && <Empty>Pick two teams to see every meeting since 2023: scores, totals, margins and how often the total went over a line.</Empty>}
      {h.error && <ErrorBox error={h.error} />}
      {a && b && h.isLoading && <Skeleton className="h-96" />}
      {h.data && (h.data.summary.meetings === 0 ? <Empty>No meetings found in the box-score history.</Empty> : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <Stat label="Meetings" value={h.data.summary.meetings} sub={`${a} ${h.data.summary.a_wins}–${h.data.summary.b_wins} ${b}`} />
            <Stat label="Avg total" value={num(h.data.summary.avg_total)} sub={h.data.line != null && h.data.summary.over_rate != null ? <><span className={h.data.summary.over_rate >= 0.5 ? 'text-up' : 'text-down'}>Over {h.data.line} in {h.data.summary.over}/{h.data.summary.meetings}</span></> : 'points per game, both teams'} />
            <Stat label={`Avg score`} value={`${num(h.data.summary.avg_a)} – ${num(h.data.summary.avg_b)}`} sub={`${a} – ${b}`} />
            <Stat label={`Avg ${a} margin`} value={`${(h.data.summary.avg_margin_a ?? 0) > 0 ? '+' : ''}${num(h.data.summary.avg_margin_a)}`} />
          </div>

          <Card title="Total points in each meeting" subtitle="Oldest on the left">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={chart} margin={{ top: 5, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid {...grid} />
                <XAxis dataKey="date" tickFormatter={dayYear} {...axis} minTickGap={30} />
                <YAxis {...axis} width={40} domain={['dataMin - 10', 'dataMax + 5']} />
                {h.data.line != null && <ReferenceLine y={h.data.line} stroke="#f59e0b" strokeDasharray="5 4" />}
                <Tooltip cursor={{ fill: 'rgba(148,163,184,0.15)' }} content={({ active, payload }) => {
                  if (!active || !payload?.length) return null
                  const g = payload[0].payload
                  return <TooltipBox title={`${g.away} @ ${g.home} · ${dayYear(g.date)}`} rows={[{ label: 'Final', value: `${g.away_score}–${g.home_score}` }, { label: 'Total', value: g.total }]} />
                }} />
                <Bar dataKey="total" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                  {chart.map((g, i) => <Cell key={i} fill={h.data!.line != null ? (g.total > h.data!.line ? '#34d399' : '#94a3b8') : '#60a5fa'} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </Card>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Every meeting" pad={false} className="lg:col-span-2">
              <Table head={['Date', 'Season', 'Game', 'Final', 'Total', `${a} margin`]}>
                {h.data.meetings.map((g, i) => (
                  <tr key={i} className="hover:bg-zinc-900/60">
                    <td className={`${td} text-zinc-400`}>{dayYear(g.date)}</td>
                    <td className={`${td} text-zinc-500`}>{g.season_label}{g.season_type === 3 && <Badge className="ml-2">playoffs</Badge>}</td>
                    <td className={td}>{g.away} @ {g.home}</td>
                    <td className={td}>{g.away_score}–{g.home_score}</td>
                    <td className={`${td} font-medium ${h.data!.line != null ? (g.total > h.data!.line ? 'text-up' : 'text-zinc-400') : ''}`}>{g.total}</td>
                    <td className={`${td} ${g.margin_a > 0 ? 'text-up' : 'text-down'}`}>{g.margin_a > 0 ? '+' : ''}{g.margin_a}</td>
                  </tr>
                ))}
              </Table>
            </Card>
            <Card title="This season" subtitle="Per-game averages, all opponents" pad={false}>
              <Table head={['', a, b]}>
                {(['pts_for', 'pts_against', 'avg_total', 'games'] as const).map(k => (
                  <tr key={k}><td className={`${td} text-zinc-500`}>{{ pts_for: 'Points for', pts_against: 'Points against', avg_total: 'Game total', games: 'Games' }[k]}</td>
                    <td className={`${td} font-medium`}>{num(h.data!.context[a]?.[k] as number, k === 'games' ? 0 : 1)}</td>
                    <td className={`${td} font-medium`}>{num(h.data!.context[b]?.[k] as number, k === 'games' ? 0 : 1)}</td></tr>
                ))}
              </Table>
            </Card>
          </div>
        </>
      ))}
    </>
  )
}
