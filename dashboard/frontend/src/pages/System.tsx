import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi, type StreamInfo } from '../lib/api'
import { ago, bytes, dateTime, dayYear } from '../lib/format'
import { Badge, Card, ErrorBox, Page, Skeleton, Stat, Table, td } from '../components/ui'
import { TooltipBox, axis, grid } from '../components/chart'

type Sys = { streams: StreamInfo[]; box: Record<string, { rows: number; games: number; first: string; last: string }>; history_bytes: number; live_dir: string }

const ABOUT: Record<string, string> = {
  pm_quotes: 'Polymarket best bid/ask for every market in tracked games (incl. player props)',
  pm_book: 'Polymarket order book depth, moneylines and markets we have orders on',
  pm_events: 'Polymarket game state: period, clock, open/closed',
  kalshi: 'Kalshi moneyline / spread / total quotes',
  espn: 'ESPN score and clock, every 3 s during games',
  nba_pbp: 'NBA play-by-play from cdn.nba.com (blocked from cloud IPs so far)',
  nba_box: 'NBA live box scores from cdn.nba.com',
  paper_orders: 'Paper strategy order placements and cancels',
  paper_fills: 'Simulated fills',
  paper_signals: 'Signals that are logged but not traded (L1 ladder)',
  paper_skips: 'Trades a strategy wanted but skipped, and why',
}

export default function System() {
  const { data, error, isLoading } = useApi<Sys>('system', { refetch: 60_000 })
  if (error) return <Page title="System"><ErrorBox error={error} /></Page>
  if (isLoading || !data) return <Page title="System"><Skeleton className="h-96" /></Page>

  const total = data.streams.reduce((a, s) => a + s.bytes, 0)
  const days = new Map<string, number>()
  data.streams.forEach(s => s.days.forEach(d => days.set(d.day, (days.get(d.day) ?? 0) + d.bytes)))
  const perDay = [...days.entries()].sort().map(([day, b]) => ({ day, mb: b / 2 ** 20 }))
  const freshest = data.streams.map(s => s.last).filter(Boolean).sort().at(-1) ?? null

  return (
    <Page title="System" subtitle={<>Recorder runs on a Google Cloud VM and uploads to a storage bucket; this dashboard reads a local copy at <code className="text-zinc-300">{data.live_dir}</code>.</>}>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat label="Newest data" value={ago(freshest)} sub={dateTime(freshest)} />
        <Stat label="Live recording" value={bytes(total)} sub={`${data.streams.reduce((a, s) => a + s.files, 0).toLocaleString()} parquet files`} />
        <Stat label="Historical trades" value={bytes(data.history_bytes)} sub="Kalshi prints used for backtests" />
        <Stat label="Box scores" value={Object.values(data.box).reduce((a, b) => a + b.games, 0).toLocaleString()} sub={Object.entries(data.box).map(([k, v]) => `${k.toUpperCase()} ${v.games.toLocaleString()} games`).join(' · ') || 'collection not run yet'} />
      </div>

      <Card title="Data recorded per day" subtitle="All live streams, MB">
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={perDay} margin={{ top: 5, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid {...grid} />
            <XAxis dataKey="day" {...axis} />
            <YAxis {...axis} width={44} />
            <Tooltip cursor={{ fill: 'rgba(148,163,184,0.15)' }} content={({ active, payload }) => active && payload?.length ? <TooltipBox title={payload[0].payload.day} rows={[{ label: 'Recorded', value: `${payload[0].payload.mb.toFixed(1)} MB` }]} /> : null} />
            <Bar dataKey="mb" fill="#34d399" radius={[6, 6, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <Card title="Streams" pad={false}>
        <Table head={['Stream', 'What it holds', 'Rows', 'Size', 'Last write', 'Status']}>
          {data.streams.map(s => {
            const age = s.last ? (Date.now() - new Date(s.last).getTime()) / 3600e3 : Infinity
            const st = !s.rows ? { k: 'neutral', t: 'empty' } : age < 3 ? { k: 'pass', t: 'fresh' } : age < 24 ? { k: 'mixed', t: 'idle' } : { k: 'fail', t: 'stale' }
            return (
              <tr key={s.stream} className="hover:bg-zinc-900/60">
                <td className={`${td} font-mono text-xs text-zinc-200`}>{s.stream}</td>
                <td className={`${td} whitespace-normal text-xs text-zinc-400`}>{ABOUT[s.stream]}</td>
                <td className={`${td} tabular-nums`}>{s.rows.toLocaleString()}</td>
                <td className={`${td} text-zinc-400`}>{bytes(s.bytes)}</td>
                <td className={`${td} text-zinc-400`}>{ago(s.last)}</td>
                <td className={td}><Badge kind={st.k}>{st.t}</Badge></td>
              </tr>
            )
          })}
        </Table>
      </Card>

      {Object.keys(data.box).length > 0 && (
        <Card title="Box-score history" subtitle="ESPN player box scores, powering Matchups" pad={false}>
          <Table head={['League', 'Games', 'Player rows', 'From', 'To']}>
            {Object.entries(data.box).map(([k, v]) => (
              <tr key={k}><td className={`${td} uppercase`}>{k}</td><td className={td}>{v.games.toLocaleString()}</td><td className={td}>{v.rows.toLocaleString()}</td>
                <td className={td}>{dayYear(v.first)}</td><td className={td}>{dayYear(v.last)}</td></tr>
            ))}
          </Table>
        </Card>
      )}
    </Page>
  )
}
