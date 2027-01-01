import clsx from 'clsx'
import type { ReactNode } from 'react'
import { Info } from 'lucide-react'

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-8 sm:py-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="bg-gradient-to-r from-zinc-50 via-zinc-200 to-zinc-400 bg-clip-text text-3xl font-semibold tracking-tight text-transparent">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-zinc-400">{subtitle}</p>}
        </div>
        {actions}
      </div>
      <div className="space-y-6">{children}</div>
    </div>
  )
}

export function Card({ title, subtitle, right, className, children, pad = true, id }: {
  title?: ReactNode; subtitle?: ReactNode; right?: ReactNode; className?: string; children: ReactNode; pad?: boolean; id?: string
}) {
  return (
    <section id={id} className={clsx('rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card', className)}>
      {(title || right) && (
        <header className="flex items-start justify-between gap-3 border-b border-zinc-800/80 px-5 py-3.5">
          <div>
            <h2 className="text-sm font-medium text-zinc-100">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-zinc-500">{subtitle}</p>}
          </div>
          {right}
        </header>
      )}
      <div className={clsx(pad && 'p-5')}>{children}</div>
    </section>
  )
}

export function Stat({ label, value, sub, valueClass, hint }: { label: string; value: ReactNode; sub?: ReactNode; valueClass?: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card px-5 py-4">
      <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-zinc-500">
        {label}
        {hint && <span title={hint}><Info className="h-3.5 w-3.5 text-zinc-600" /></span>}
      </div>
      <div className={clsx('mt-2 text-2xl font-semibold tracking-tight text-zinc-50', valueClass)}>{value}</div>
      {sub && <div className="mt-1 text-xs text-zinc-400">{sub}</div>}
    </div>
  )
}

const BADGE: Record<string, string> = {
  pass: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30',
  fail: 'bg-rose-500/10 text-rose-300 ring-rose-500/25',
  live: 'bg-sky-500/15 text-sky-300 ring-sky-500/30',
  mixed: 'bg-amber-500/15 text-amber-300 ring-amber-500/30',
  info: 'bg-violet-500/15 text-violet-300 ring-violet-500/30',
  neutral: 'bg-zinc-800 text-zinc-300 ring-zinc-700',
  nba: 'bg-orange-500/15 text-orange-300 ring-orange-500/30',
  nfl: 'bg-indigo-500/15 text-indigo-300 ring-indigo-500/30',
}

export function Badge({ kind = 'neutral', children, className }: { kind?: string; children: ReactNode; className?: string }) {
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset', BADGE[kind] ?? BADGE.neutral, className)}>
      {children}
    </span>
  )
}

export function LiveDot() {
  return (
    <span className="relative inline-flex h-2 w-2">
      <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-60" />
      <span className="relative inline-flex h-2 w-2 rounded-full bg-rose-500" />
    </span>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-xl bg-zinc-800/60', className)} />
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="flex min-h-24 items-center justify-center rounded-xl border border-dashed border-zinc-800 p-6 text-center text-sm text-zinc-500">{children}</div>
}

export function ErrorBox({ error }: { error: unknown }) {
  return <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">Couldn’t load this: {String((error as Error)?.message ?? error)}</div>
}

export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  return (
    <div className="inline-flex rounded-xl border border-zinc-800 bg-zinc-900/60 p-1">
      {options.map(o => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={clsx('rounded-lg px-3 py-1.5 text-sm transition', value === o.value ? 'bg-zinc-800 text-zinc-50 shadow' : 'text-zinc-400 hover:text-zinc-200')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Progress({ value, max, className }: { value: number; max: number; className?: string }) {
  const p = Math.min(100, (value / max) * 100)
  return (
    <div className={clsx('h-1.5 w-full overflow-hidden rounded-full bg-zinc-800', className)}>
      <div className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-400 transition-all" style={{ width: `${p}%` }} />
    </div>
  )
}

export function Table({ head, children, className }: { head: ReactNode[]; children: ReactNode; className?: string }) {
  return (
    <div className={clsx('scroll-thin overflow-x-auto', className)}>
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-zinc-800 text-xs uppercase tracking-wider text-zinc-500">
            {head.map((h, i) => <th key={i} className="whitespace-nowrap px-3 py-2.5 font-medium first:pl-5 last:pr-5">{h}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-800/70">{children}</tbody>
      </table>
    </div>
  )
}

export const td = 'whitespace-nowrap px-3 py-2.5 first:pl-5 last:pr-5'

export function Select({ value, onChange, children, className }: { value: string; onChange: (v: string) => void; children: ReactNode; className?: string }) {
  return (
    <select value={value} onChange={e => onChange(e.target.value)}
      className={clsx('rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-emerald-500/60', className)}>
      {children}
    </select>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={clsx('rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 outline-none focus:border-emerald-500/60', props.className)} />
}
