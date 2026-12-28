import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi, type Fill } from '../lib/api'
import { STRAT_COLORS, cents, dateTime, marketName, money, num, time, tone } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, Page, Skeleton, Stat, Table, Tabs, td } from '../components/ui'
import { Legend, TooltipBox, axis, grid } from '../components/chart'

type Point = { ts: string; pm?: number | null; kalshi?: number | null; model?: number | null; margin?: number | null; away_score?: number | null; home_score?: number | null; period?: string | null }
type Detail = {
  meta: { event: string; league: string; matchup: string; start?: string; score?: string | null; period?: string; finished?: boolean; ml_market?: string }
  series: Point[]; fills: Fill[]; orders: { ts: string; strat: string; action: string; market: string; side: string; px: number; reason?: string }[]
}
type Prop = { market: string; title: string; type: string; first: number; last: number; move: number; n: number; result: number | null }

export default function GameDetail() {
  const { event = '' } = useParams()
  const { data, error, isLoading } = useApi<Detail>(`games/${event}`)
  const props = useApi<Prop[]>(`games/${event}/props?limit=30`)
  const [tab, setTab] = useState<'fills' | 'props'>('fills')

  const chart = useMemo(() => {
    if (!data) return { rows: [] as (Point & { t: number })[], marks: [] as { t: number; y: number; strat: string; f: Fill }[] }
    const rows = data.series.map(p => ({ ...p, t: new Date(p.ts).getTime() }))
    const ml = data.meta.ml_market
    const marks = data.fills.filter(f => f.market === ml).map(f => ({ t: new Date(f.ts).getTime(), y: f.px, strat: f.strat, f }))
    return { rows, marks }
  }, [data])

  if (error) return <Page title="Game"><ErrorBox error={error} /></Page>
  if (isLoading || !data) return <Page title="Game"><Skeleton className="h-[480px]" /></Page>

  const m = data.meta
  const [away, home] = m.matchup.split(' @ ')
  const pnl = data.fills.reduce((a, f) => a + (f.pnl ?? 0), 0)
  const settled = data.fills.every(f => f.y != null)
  const byStrat = Object.entries(data.fills.reduce<Record<string, number>>((a, f) => ({ ...a, [f.strat]: (a[f.strat] ?? 0) + (f.pnl ?? 0) }), {}))
  const hasMargin = chart.rows.some(r => r.margin != null)
  const maxAbs = Math.max(5, ...chart.rows.map(r => Math.abs(r.margin ?? 0)))

  return (
    <Page title={m.matchup}
      subtitle={<span className="flex flex-wrap items-center gap-2"><Badge kind={m.league}>{m.league.toUpperCase()}</Badge>{dateTime(m.start)}{m.score && <> · Final {m.score}</>}</span>}
      actions={<Link to="/games" className="flex items-center gap-1.5 text-sm text-zinc-400 hover:text-zinc-200"><ArrowLeft className="h-4 w-4" />All games</Link>}>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat label="Paper P&L" value={money(pnl)} valueClass={tone(pnl)} sub={settled ? 'settled' : 'some fills unsettled'} />
        <Stat label="Fills" value={data.fills.length} sub={byStrat.map(([k, v]) => `${k} ${money(v)}`).join(' · ') || '—'} />
        <Stat label="Orders placed" value={data.orders.filter(o => o.action === 'place').length} sub={`${data.orders.filter(o => o.action === 'cancel').length} cancelled`} />
        <Stat label={`${away} win price`} value={cents(chart.rows.find(r => r.pm != null || r.kalshi != null)?.pm ?? chart.rows[0]?.kalshi)} sub="first recorded, Polymarket" />
      </div>

      <Card title={`Price of ${away} to win`} subtitle={`Polymarket mid vs Kalshi mid vs our fair-value model (score + time + pregame price), 30-second steps. Bars below: ${away} lead (positive) or deficit.`}
        right={<Legend items={[{ label: 'Polymarket', color: '#60a5fa' }, { label: 'Kalshi', color: '#f59e0b' }, ...(chart.rows.some(r => r.model != null) ? [{ label: 'Model', color: '#8b5cf6', dashed: true }] : []), ...Object.keys(STRAT_COLORS).filter(k => chart.marks.some(x => x.strat === k)).map(k => ({ label: `${k} fill`, color: STRAT_COLORS[k] }))]} />}>
        {chart.rows.length ? (
          <div>
            <ResponsiveContainer width="100%" height={340}>
              <ComposedChart data={chart.rows} margin={{ top: 5, right: 8, left: 0, bottom: 0 }} syncId="g">
                <CartesianGrid {...grid} />
                <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} scale="time" tickFormatter={v => time(new Date(v).toISOString())} {...axis} minTickGap={40} />
                <YAxis domain={[0, 1]} tickFormatter={v => `${Math.round(v * 100)}¢`} {...axis} width={44} />
                <ReferenceLine y={0.5} stroke="#94a3b8" strokeDasharray="4 4" />
                <Tooltip content={({ active, payload }) => {
                  if (!active || !payload?.length) return null
                  const p = payload[0].payload as Point & { t: number; f?: Fill }
                  if (p.f) return <TooltipBox title={`${p.f.strat} fill · ${time(p.f.ts)}`} rows={[{ label: 'Side', value: p.f.side }, { label: 'Price', value: cents(p.f.px) }, { label: 'P&L', value: money(p.f.pnl, 2) }]} />
                  return <TooltipBox title={`${time(p.ts)}${p.period ? ` · ${p.period}` : ''}`} rows={[
                    { label: 'Polymarket', value: cents(p.pm), color: '#60a5fa' }, { label: 'Kalshi', value: cents(p.kalshi), color: '#f59e0b' }, ...(p.model != null ? [{ label: 'Model', value: cents(p.model), color: '#8b5cf6' }] : []),
                    ...(p.away_score != null ? [{ label: 'Score', value: `${away} ${p.away_score} – ${p.home_score} ${home}` }] : [])]} />
                }} />
                <Line dataKey="pm" stroke="#60a5fa" strokeWidth={1.8} dot={false} isAnimationActive={false} connectNulls />
                <Line dataKey="model" stroke="#8b5cf6" strokeWidth={1.6} strokeDasharray="4 3" dot={false} isAnimationActive={false} connectNulls />
                <Line dataKey="kalshi" stroke="#f59e0b" strokeWidth={1.3} dot={false} isAnimationActive={false} strokeOpacity={0.85} connectNulls />
                {Object.keys(STRAT_COLORS).map(k => {
                  const pts = chart.marks.filter(x => x.strat === k)
                  return pts.length ? <Scatter key={k} data={pts.map(x => ({ t: x.t, pm: x.y, f: x.f }))} dataKey="pm" fill={STRAT_COLORS[k]} isAnimationActive={false} /> : null
                })}
              </ComposedChart>
            </ResponsiveContainer>
            {hasMargin && (
              <ResponsiveContainer width="100%" height={110}>
                <ComposedChart data={chart.rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} syncId="g">
                  <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} scale="time" hide />
                  <YAxis domain={[-maxAbs, maxAbs]} {...axis} width={44} tickFormatter={v => (v > 0 ? `+${v}` : `${v}`)} />
                  <ReferenceLine y={0} stroke="#94a3b8" />
                  <Tooltip content={({ active, payload }) => active && payload?.length ? <TooltipBox rows={[{ label: `${away} lead`, value: num(payload[0].payload.margin, 0) }]} /> : null} />
                  <Area dataKey="margin" type="stepAfter" stroke="#94a3b8" fill="#94a3b8" fillOpacity={0.15} strokeWidth={1} isAnimationActive={false} connectNulls />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
        ) : <Empty>No moneyline prices recorded for this game.</Empty>}
      </Card>

      <Card pad={false} title={tab === 'fills' ? 'Paper fills' : 'Player props: biggest moves'}
        subtitle={tab === 'props' ? 'First vs last recorded mid on Polymarket, and how it settled' : 'All markets in this game, newest first'}
        right={<Tabs value={tab} onChange={setTab} options={[{ value: 'fills', label: `Fills (${data.fills.length})` }, { value: 'props', label: 'Props' }]} />}>
        {tab === 'fills' ? (
          data.fills.length ? (
            <Table head={['Time', 'Strat', 'Market', 'Side', 'Price', 'Shares', 'Result', 'P&L']}>
              {[...data.fills].reverse().map((f, i) => (
                <tr key={i} className="hover:bg-zinc-900/60">
                  <td className={`${td} text-zinc-400`}>{time(f.ts)}</td>
                  <td className={td}><span className="font-semibold" style={{ color: STRAT_COLORS[f.strat] }}>{f.strat}</span></td>
                  <td className={`${td} max-w-80 truncate text-xs text-zinc-400`} title={f.market}>{marketName(f.market, event)}</td>
                  <td className={td}>{f.side === 'buy' ? 'Buy YES' : 'Sell YES'}</td>
                  <td className={td}>{cents(f.px)}</td>
                  <td className={`${td} text-zinc-400`}>{f.qty < 1 ? f.qty.toFixed(2) : f.qty.toFixed(0)}</td>
                  <td className={td}>{f.y == null ? <Badge>open</Badge> : f.y === 1 ? 'YES' : 'NO'}</td>
                  <td className={`${td} font-medium ${tone(f.pnl)}`}>{money(f.pnl, 2)}</td>
                </tr>
              ))}
            </Table>
          ) : <div className="p-5"><Empty>No paper fills in this game.</Empty></div>
        ) : (
          props.data?.length ? (
            <Table head={['Prop', 'Type', 'First', 'Last', 'Move', 'Settled']}>
              {props.data.map(p => (
                <tr key={p.market} className="hover:bg-zinc-900/60">
                  <td className={`${td} text-zinc-100`}>{p.title}</td>
                  <td className={`${td} text-xs text-zinc-500`}>{p.type.replace('basketball_player_', '').replaceAll('_', ' ')}</td>
                  <td className={td}>{cents(p.first, 0)}</td>
                  <td className={td}>{cents(p.last, 0)}</td>
                  <td className={`${td} ${tone(p.move)}`}>{p.move > 0 ? '+' : ''}{cents(p.move, 0)}</td>
                  <td className={td}>{p.result == null ? '—' : p.result === 1 ? <Badge kind="pass">Hit</Badge> : <Badge kind="fail">Missed</Badge>}</td>
                </tr>
              ))}
            </Table>
          ) : <div className="p-5"><Empty>{props.isLoading ? 'Loading…' : 'No player props recorded for this game.'}</Empty></div>
        )}
      </Card>
    </Page>
  )
}
