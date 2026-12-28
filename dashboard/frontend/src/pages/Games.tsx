import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search } from 'lucide-react'
import { useApi, type Game } from '../lib/api'
import { day, money, time, tone } from '../lib/format'
import { Badge, Empty, ErrorBox, Input, LiveDot, Page, Skeleton, Tabs } from '../components/ui'

export default function Games() {
  const { data, error, isLoading } = useApi<Game[]>('games', { refetch: 60_000 })
  const [lg, setLg] = useState<'all' | 'nba' | 'nfl'>('all')
  const [q, setQ] = useState('')
  const groups = useMemo(() => {
    const out = new Map<string, Game[]>()
    for (const g of data ?? []) {
      if (lg !== 'all' && g.league !== lg) continue
      if (q && !g.matchup.toLowerCase().includes(q.toLowerCase())) continue
      const k = day(g.start)
      out.set(k, [...(out.get(k) ?? []), g])
    }
    return [...out.entries()]
  }, [data, lg, q])

  return (
    <Page title="Games" subtitle="Every game the recorder has tracked. Open one to replay prices on both venues against the score, with our paper trades on top."
      actions={<div className="flex flex-wrap items-center gap-2">
        <div className="relative"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-600" />
          <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Find a team…" className="w-44 pl-9" /></div>
        <Tabs value={lg} onChange={setLg} options={[{ value: 'all', label: 'All' }, { value: 'nba', label: 'NBA' }, { value: 'nfl', label: 'NFL' }]} />
      </div>}>
      {error && <ErrorBox error={error} />}
      {isLoading && <Skeleton className="h-96" />}
      {data && !groups.length && <Empty>No games match.</Empty>}
      {groups.map(([d, gs]) => (
        <section key={d}>
          <h2 className="mb-3 text-xs font-medium uppercase tracking-wider text-zinc-500">{d}</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {gs.map(g => <GameTile key={g.event} g={g} />)}
          </div>
        </section>
      ))}
    </Page>
  )
}

function GameTile({ g }: { g: Game }) {
  const [a, h] = g.matchup.split(' @ ')
  const aw = g.finished && g.away_score != null && g.home_score != null && g.away_score > g.home_score
  const hw = g.finished && g.away_score != null && g.home_score != null && g.home_score > g.away_score
  return (
    <Link to={`/games/${g.event}`} className="group rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card p-4 transition hover:border-zinc-700 hover:bg-zinc-900">
      <div className="flex items-center justify-between text-xs">
        <Badge kind={g.league}>{g.league.toUpperCase()}</Badge>
        {g.live ? <span className="flex items-center gap-1.5 text-rose-300"><LiveDot />{g.period}</span>
          : g.finished ? <span className="text-zinc-500">Final</span> : <span className="text-zinc-500">{time(g.start)}</span>}
      </div>
      <div className="mt-3 space-y-1 text-sm">
        <Row team={a} score={g.away_score} win={aw} dim={hw} />
        <Row team={h} score={g.home_score} win={hw} dim={aw} />
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-zinc-800/70 pt-2.5 text-xs">
        <span className="text-zinc-500">{g.fills ? `${g.fills} paper fills` : 'No paper fills'}</span>
        {g.pnl != null && <span className={`font-medium ${tone(g.pnl)}`}>{money(g.pnl)}</span>}
      </div>
    </Link>
  )
}

function Row({ team, score, win, dim }: { team: string; score: number | null; win: boolean; dim: boolean }) {
  return (
    <div className={`flex items-center justify-between ${dim ? 'text-zinc-500' : 'text-zinc-100'}`}>
      <span className={win ? 'font-semibold' : ''}>{team}</span>
      <span className={`tabular-nums ${win ? 'font-semibold' : ''}`}>{score ?? ''}</span>
    </div>
  )
}
