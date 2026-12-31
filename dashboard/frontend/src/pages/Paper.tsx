import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi, type EquityPoint, type Fill, type GameRow, type Strategy } from '../lib/api'
import { STRAT_COLORS, cents, dateTime, marketName, money, tone } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, Page, Select, Skeleton, Table, Tabs, td } from '../components/ui'
import { EquityChart, StrategyCard } from '../components/strategy'

const STRATS = ['S1', 'S1b', 'S1s', 'S2', 'S2m', 'S3', 'S4', 'S4p']

export default function Paper() {
  const sum = useApi<Strategy[]>('paper/summary', { refetch: 60_000 })
  const eq = useApi<EquityPoint[]>('paper/equity')
  const games = useApi<GameRow[]>('paper/games')
  const [strat, setStrat] = useState('')
  const fills = useApi<Fill[]>(`paper/fills?limit=400${strat ? `&strat=${strat}` : ''}`)
  const [view, setView] = useState<'games' | 'fills'>('games')

  return (
    <Page title="Paper trading" subtitle="Every strategy is pre-registered in reports/PREREG_PAPER.md. Simulated fills against recorded order books; settled on Polymarket’s results.">
      {sum.error && <ErrorBox error={sum.error} />}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {sum.data ? sum.data.map(s => <StrategyCard key={s.strat} s={s} />) : [0, 1, 2, 3].map(i => <Skeleton key={i} className="h-72" />)}
      </div>

      <Card title="Cumulative P&L" subtitle="One step per settled game">
        {eq.data?.length ? <EquityChart data={eq.data} strategies={STRATS} height={320} /> : eq.isLoading ? <Skeleton className="h-80" /> : <Empty>No settled trades yet.</Empty>}
      </Card>

      <HowToRead />

      <Card pad={false} title={view === 'games' ? 'By game' : 'Fills'}
        right={<div className="flex items-center gap-2">
          {view === 'fills' && <Select value={strat} onChange={setStrat}><option value="">All strategies</option>{STRATS.map(s => <option key={s} value={s}>{s}</option>)}</Select>}
          <Tabs value={view} onChange={setView} options={[{ value: 'games', label: 'By game' }, { value: 'fills', label: 'Fills' }]} />
        </div>}>
        {view === 'games' ? <GamesTable rows={games.data ?? []} /> : <FillsTable rows={fills.data ?? []} />}
      </Card>
    </Page>
  )
}

function GamesTable({ rows }: { rows: GameRow[] }) {
  if (!rows.length) return <div className="p-5"><Empty>No games traded yet.</Empty></div>
  return (
    <Table head={['Game', 'Tip-off', 'Final', ...STRATS, 'Total']}>
      {rows.map(r => (
        <tr key={r.event} className="hover:bg-zinc-900/60">
          <td className={td}><Link to={`/games/${r.event}`} className="flex items-center gap-2 font-medium text-zinc-100 hover:underline"><Badge kind={r.league}>{r.league.toUpperCase()}</Badge>{r.matchup}</Link></td>
          <td className={`${td} text-zinc-400`}>{dateTime(r.start)}</td>
          <td className={`${td} text-zinc-300`}>{r.score ?? '—'}</td>
          {STRATS.map(s => {
            const v = r[`pnl_${s}`] as number | undefined, n = r[`fills_${s}`] as number | undefined
            return <td key={s} className={`${td} ${tone(v)}`}>{v == null ? <span className="text-zinc-700">·</span> : <>{money(v)} <span className="text-xs text-zinc-600">({n})</span></>}</td>
          })}
          <td className={`${td} font-medium ${tone(r.pnl_total)}`}>{r.settled ? money(r.pnl_total) : <Badge>unsettled</Badge>}</td>
        </tr>
      ))}
    </Table>
  )
}

function FillsTable({ rows }: { rows: Fill[] }) {
  const sorted = useMemo(() => rows, [rows])
  if (!sorted.length) return <div className="p-5"><Empty>No fills.</Empty></div>
  return (
    <Table head={['Time', 'Strat', 'Game', 'Market', 'Side', 'Price', 'Shares', 'How', 'Result', 'P&L']}>
      {sorted.map((f, i) => (
        <tr key={i} className="hover:bg-zinc-900/60">
          <td className={`${td} text-zinc-400`}>{dateTime(f.ts)}</td>
          <td className={td}><span className="font-semibold" style={{ color: STRAT_COLORS[f.strat] }}>{f.strat}</span></td>
          <td className={td}><Link to={`/games/${f.event}`} className="hover:underline">{f.matchup}</Link></td>
          <td className={`${td} max-w-64 truncate text-xs text-zinc-500`} title={f.market}>{marketName(f.market, f.event)}</td>
          <td className={td}>{f.side === 'buy' ? 'Buy YES' : 'Sell YES'}</td>
          <td className={td}>{cents(f.px)}</td>
          <td className={`${td} text-zinc-400`}>{f.qty < 1 ? f.qty.toFixed(2) : f.qty.toFixed(0)}</td>
          <td className={`${td} text-xs text-zinc-500`}>{f.how}</td>
          <td className={td}>{f.y == null ? <Badge>open</Badge> : f.y === 1 ? <Badge kind="nba">YES</Badge> : <Badge kind="nfl">NO</Badge>}</td>
          <td className={`${td} font-medium ${tone(f.pnl)}`}>{money(f.pnl, 2)}</td>
        </tr>
      ))}
    </Table>
  )
}

function HowToRead() {
  return (
    <details className="group rounded-2xl border border-zinc-800/80 bg-zinc-900/30 px-5 py-3 text-sm text-zinc-400">
      <summary className="cursor-pointer select-none text-zinc-300">How to read these numbers</summary>
      <ul className="mt-3 list-disc space-y-1.5 pl-5">
        <li><b className="text-zinc-200">Return</b> = profit ÷ dollars staked. Staked is the sum of every bet, so money is reused across games.</li>
        <li><b className="text-zinc-200">95% range</b> comes from resampling whole games (a game’s bets share one result), so it is honest about streaks.</li>
        <li><b className="text-zinc-200">t-stat</b> = average return per game ÷ its standard error. Around 2 or more starts to mean something; about 1 is noise.</li>
        <li><b className="text-zinc-200">After fills</b>: where the price went 1/5/15 min after our maker orders filled. Negative would mean better-informed traders are picking us off.</li>
        <li>Each strategy is judged once it reaches 150 settled games, the pre-registered decision point. Until then the numbers are a progress report, not a verdict.</li>
      </ul>
    </details>
  )
}
