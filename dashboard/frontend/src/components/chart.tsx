import type { ReactNode } from 'react'

export const axis = { stroke: '#94a3b8', fontSize: 11, tickLine: false, axisLine: false } as const
export const grid = { stroke: '#e3e7f0', strokeDasharray: '3 3', vertical: false } as const

export function TooltipBox({ title, rows }: { title?: ReactNode; rows: { label: ReactNode; value: ReactNode; color?: string }[] }) {
  return (
    <div className="min-w-40 rounded-xl border border-zinc-700/80 bg-zinc-900/95 card px-3 py-2 text-xs shadow-xl backdrop-blur">
      {title && <div className="mb-1.5 font-medium text-zinc-200">{title}</div>}
      <div className="space-y-1">
        {rows.map((r, i) => (
          <div key={i} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-zinc-400">
              {r.color && <span className="h-2 w-2 rounded-full" style={{ background: r.color }} />}
              {r.label}
            </span>
            <span className="font-medium text-zinc-100">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-400">
      {items.map(i => (
        <span key={i.label} className="flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded" style={{ background: i.dashed ? `repeating-linear-gradient(90deg, ${i.color} 0 4px, transparent 4px 7px)` : i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  )
}
