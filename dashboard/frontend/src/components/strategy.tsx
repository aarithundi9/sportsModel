import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, ReferenceLine } from 'recharts'
import { Link } from 'react-router-dom'
import { FlaskConical } from 'lucide-react'
import type { EquityPoint, Strategy } from '../lib/api'
import { STRAT_COLORS, cents, day, money, num, pct, tone, usd } from '../lib/format'
import { Badge, Progress } from './ui'
import { Legend, TooltipBox, axis, grid } from './chart'

export function verdict(s: Strategy): { kind: string; text: string } {
  if (s.games === 0) return { kind: 'neutral', text: 'No settled trades yet' }
  if (s.ci_lo != null && s.ci_lo > 0) return { kind: 'pass', text: 'Positive, CI above 0' }
  if (s.ci_hi != null && s.ci_hi < 0) return { kind: 'fail', text: 'Negative, CI below 0' }
  return { kind: 'neutral', text: 'Too early to tell' }
}

export function StrategyCard({ s }: { s: Strategy }) {
  const v = verdict(s)
  return (
    <div className="flex flex-col rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: STRAT_COLORS[s.strat] }} />
            <span className="text-xs font-semibold text-zinc-400">{s.strat}</span>
          </div>
          <div className="mt-1 font-medium text-zinc-100">{s.name}</div>
        </div>
        <Badge kind={v.kind}>{v.text}</Badge>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-zinc-500">{s.desc}</p>
      {s.origin && (
        <Link to={`/research/${s.origin.report}`} className="mt-2 inline-flex items-center gap-1.5 self-start text-xs text-emerald-300/90 hover:text-emerald-200">
          <FlaskConical className="h-3.5 w-3.5" />From research: {s.origin.title}
        </Link>
      )}
      <div className="mt-4 grid grid-cols-3 gap-3">
        <div>
          <div className="text-[11px] uppercase tracking-wider text-zinc-500">P&L</div>
          <div className={`mt-0.5 text-lg font-semibold ${tone(s.pnl)}`}>{money(s.pnl)}</div>
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-wider text-zinc-500">Return</div>
          <div className={`mt-0.5 text-lg font-semibold ${tone(s.roi)}`}>{pct(s.roi)}</div>
        </div>
        <div title="t = average return per game ÷ its standard error. About 2 is where it starts to mean something.">
          <div className="text-[11px] uppercase tracking-wider text-zinc-500">t-stat</div>
          <div className="mt-0.5 text-lg font-semibold text-zinc-100">{num(s.t, 1)}</div>
        </div>
      </div>
      <div className="mt-3 text-xs text-zinc-400">
        95% range {s.ci_lo == null ? '—' : `${pct(s.ci_lo)} to ${pct(s.ci_hi)}`} · {usd(s.paid)} staked · {s.settled_fills} fills
        {s.open_pnl_fills > 0 && <span className="text-zinc-500"> · {s.open_pnl_fills} unsettled</span>}
      </div>
      {Object.keys(s.adverse ?? {}).length > 0 && (
        <div className="mt-2 text-xs text-zinc-400" title="Average price move after our fills; positive = in our favour.">
          After fills: {Object.entries(s.adverse).map(([k, v]) => <span key={k} className={`mr-2 ${tone(v)}`}>{k} {v == null ? '—' : cents(v)}</span>)}
        </div>
      )}
      <div className="mt-auto pt-4">
        <div className="mb-1.5 flex justify-between text-[11px] text-zinc-500">
          <span>Toward decision read</span><span>{s.games} / {s.target_games} games</span>
        </div>
        <Progress value={s.games} max={s.target_games} />
      </div>
    </div>
  )
}

export function EquityChart({ data, strategies, height = 280 }: { data: EquityPoint[]; strategies: string[]; height?: number }) {
  const keys = [...strategies.filter(k => data.some(d => k in d)), 'total']
  return (
    <div>
      <div className="mb-3"><Legend items={keys.map(k => ({ label: k === 'total' ? 'All strategies' : k, color: STRAT_COLORS[k], dashed: k === 'total' }))} /></div>
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 5, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid {...grid} />
          <XAxis dataKey="start" tickFormatter={day} {...axis} minTickGap={30} />
          <YAxis tickFormatter={v => money(v)} {...axis} width={64} />
          <ReferenceLine y={0} stroke="#94a3b8" />
          <Tooltip content={({ active, payload }) => {
            if (!active || !payload?.length) return null
            const p = payload[0].payload as EquityPoint
            return <TooltipBox title={<>{p.matchup} <span className="text-zinc-500">· {day(p.start)}</span></>}
              rows={keys.map(k => ({ label: k === 'total' ? 'All' : k, value: money(p[k] as number), color: STRAT_COLORS[k] }))} />
          }} />
          {keys.map(k => (
            <Line key={k} dataKey={k} type="monotone" stroke={STRAT_COLORS[k]} strokeWidth={k === 'total' ? 2 : 1.6}
              strokeDasharray={k === 'total' ? '5 4' : undefined} dot={false} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function Spark({ data, k = 'total' }: { data: EquityPoint[]; k?: string }) {
  const last = (data.at(-1)?.[k] as number) ?? 0
  const c = last >= 0 ? '#34d399' : '#fb7185'
  return (
    <ResponsiveContainer width="100%" height={56}>
      <AreaChart data={data} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="sp" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={c} stopOpacity={0.35} /><stop offset="100%" stopColor={c} stopOpacity={0} />
          </linearGradient>
        </defs>
        <Area dataKey={k} type="monotone" stroke={c} strokeWidth={1.6} fill="url(#sp)" isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

/** Small coloured chip for a paper strategy code (S1, S2m, ...). */
export function StratChip({ code, title }: { code: string; title?: string }) {
  return (
    <span title={title} className="inline-flex items-center gap-1.5 rounded-full bg-zinc-800/80 px-2 py-0.5 text-[11px] font-semibold text-zinc-200">
      <span className="h-2 w-2 rounded-full" style={{ background: STRAT_COLORS[code] }} />{code}
    </span>
  )
}
