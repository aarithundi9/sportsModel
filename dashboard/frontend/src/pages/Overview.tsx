import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { useApi, type Overview as O } from '../lib/api'
import { ago, bytes, dateTime, money, pct, time, tone } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, LiveDot, Page, Skeleton, Stat, Table, td } from '../components/ui'
import { EquityChart, Spark, StrategyCard } from '../components/strategy'

export default function Overview() {
  const { data, error, isLoading } = useApi<O>('overview', { refetch: 60_000 })
  if (error) return <Page title="Overview"><ErrorBox error={error} /></Page>
  if (isLoading || !data) return <Page title="Overview"><div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">{[0, 1, 2, 3].map(i => <Skeleton key={i} className="h-28" />)}</div><Skeleton className="h-80" /></Page>

  const roi = data.paid_total ? data.pnl_total / data.paid_total : null
  const recorder = data.system.find(s => s.stream === 'pm_quotes')
  const totalBytes = data.system.reduce((a, s) => a + s.bytes, 0)
  const stale = recorder?.last ? Date.now() - new Date(recorder.last).getTime() > 3 * 3600e3 : true

  return (
    <Page title="Overview" subtitle="Paper trading, live games and the recorder at a glance.">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card px-5 pt-4">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">Paper P&L, all strategies</div>
          <div className={`mt-2 text-2xl font-semibold tracking-tight ${tone(data.pnl_total)}`}>{money(data.pnl_total)}</div>
          <div className="text-xs text-zinc-400">{pct(roi)} on {money(data.paid_total).replace('+', '')} staked</div>
          <div className="-mx-5 mt-1"><Spark data={data.equity} /></div>
        </div>
        <Stat label="Games recorded" value={data.games_recorded} sub={`${data.games_finished} finished · ${data.live.length} live now`} />
        <Stat label="Live data stored" value={bytes(totalBytes)} sub={`${(data.system.reduce((a, s) => a + s.rows, 0) / 1e6).toFixed(1)}M rows across ${data.system.filter(s => s.rows).length} streams`} />
        <Stat label="Recorder" value={<span className="flex items-center gap-2">{stale ? <Badge kind="fail">Stale</Badge> : <Badge kind="pass">Recording</Badge>}</span>}
          sub={<>Latest data {ago(recorder?.last)} · <Link className="text-zinc-300 underline-offset-2 hover:underline" to="/system">details</Link></>}
          hint="Based on the newest Polymarket quote in the local copy. Sync the bucket to refresh." />
      </div>

      {data.live.length > 0 && (
        <Card title={<span className="flex items-center gap-2"><LiveDot /> Live now</span>} pad={false}>
          <div className="grid gap-px bg-zinc-800/60 sm:grid-cols-2 lg:grid-cols-4">
            {data.live.map(g => (
              <Link key={g.event} to={`/games/${g.event}`} className="bg-zinc-900/80 px-5 py-4 transition hover:bg-zinc-900">
                <div className="flex items-center justify-between"><Badge kind={g.league}>{g.league.toUpperCase()}</Badge><span className="text-xs text-zinc-500">{g.period}</span></div>
                <div className="mt-2 font-medium text-zinc-100">{g.matchup}</div>
                <div className="text-sm text-zinc-400">{g.score ?? '—'}</div>
              </Link>
            ))}
          </div>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.strategies.map(s => <StrategyCard key={s.strat} s={s} />)}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2" title="Cumulative paper P&L" subtitle="Settled games, in order of tip-off"
          right={<Link to="/paper" className="flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200">Details <ArrowRight className="h-3 w-3" /></Link>}>
          {data.equity.length ? <EquityChart data={data.equity} strategies={['S1', 'S1b', 'S1s', 'S2', 'S2m', 'S3', 'S4', 'S4p']} /> : <Empty>No settled trades yet.</Empty>}
        </Card>
        <Card title="Coming up" subtitle="Tracked from 3 h before start" pad={false}>
          {data.upcoming.length ? (
            <ul className="divide-y divide-zinc-800/70">
              {data.upcoming.map(g => (
                <li key={g.event}><Link to={`/games/${g.event}`} className="flex items-center justify-between px-5 py-2.5 text-sm hover:bg-zinc-900">
                  <span className="flex items-center gap-2"><Badge kind={g.league}>{g.league.toUpperCase()}</Badge>{g.matchup}</span>
                  <span className="text-xs text-zinc-500">{time(g.start)}</span>
                </Link></li>
              ))}
            </ul>
          ) : <div className="p-5"><Empty>Nothing scheduled in the recorded window.</Empty></div>}
        </Card>
      </div>

      <Card title="Latest games traded" pad={false} right={<Link to="/games" className="flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200">All games <ArrowRight className="h-3 w-3" /></Link>}>
        <Table head={['Game', 'Tip-off', 'Final', 'Staked', 'P&L', '']}>
          {data.recent.map(r => (
            <tr key={r.event} className="hover:bg-zinc-900/60">
              <td className={td}><Link to={`/games/${r.event}`} className="flex items-center gap-2 font-medium text-zinc-100 hover:underline"><Badge kind={r.league}>{r.league.toUpperCase()}</Badge>{r.matchup}</Link></td>
              <td className={`${td} text-zinc-400`}>{dateTime(r.start)}</td>
              <td className={`${td} text-zinc-300`}>{r.score ?? '—'}</td>
              <td className={`${td} text-zinc-400`}>{money(r.paid_total).replace('+', '')}</td>
              <td className={`${td} font-medium ${tone(r.pnl_total)}`}>{money(r.pnl_total)}</td>
              <td className={td}>{!r.settled && <Badge>unsettled</Badge>}</td>
            </tr>
          ))}
        </Table>
      </Card>
    </Page>
  )
}
