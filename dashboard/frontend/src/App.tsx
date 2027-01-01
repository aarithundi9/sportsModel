import { useEffect, useState } from 'react'
import { useIsFetching } from '@tanstack/react-query'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import clsx from 'clsx'
import { Activity, BookOpenCheck, Loader2, LayoutDashboard, Menu, NotebookPen, Moon, Radio, Sun, Swords, TrendingUp, X } from 'lucide-react'
import { useApi, type Game } from './lib/api'
import { LiveDot } from './components/ui'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/paper', label: 'Paper trading', icon: TrendingUp },
  { to: '/games', label: 'Games', icon: Radio },
  { to: '/matchups', label: 'Matchups', icon: Swords },
  { to: '/research', label: 'Research', icon: BookOpenCheck },
  { to: '/notes', label: 'Game notes', icon: NotebookPen },
  { to: '/system', label: 'System', icon: Activity },
]

function Nav({ onPick }: { onPick?: () => void }) {
  const games = useApi<Game[]>('games', { refetch: 60_000 })
  const live = (games.data ?? []).filter(g => g.live)
  return (
    <nav className="flex h-full flex-col gap-1 p-3">
      <div className="mb-4 flex items-center gap-2.5 px-2 pt-2">
        <img src="/favicon.svg" className="h-7 w-7" alt="" />
        <div>
          <div className="text-sm font-semibold text-zinc-50">sportsModel</div>
          <div className="text-[11px] text-zinc-500">NBA · NFL · Kalshi · Polymarket</div>
        </div>
      </div>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={onPick}
          className={({ isActive }) => clsx('flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition',
            isActive ? 'bg-gradient-to-r from-emerald-500/15 to-sky-500/10 text-zinc-50 ring-1 ring-inset ring-emerald-500/25 font-medium' : 'text-zinc-400 hover:bg-zinc-900/70 hover:text-zinc-200')}>
          <Icon className="h-4 w-4" />
          {label}
          {to === '/games' && live.length > 0 && (
            <span className="ml-auto flex items-center gap-1.5 text-[11px] text-rose-300"><LiveDot />{live.length}</span>
          )}
        </NavLink>
      ))}
      {live.length > 0 && (
        <div className="mt-4 space-y-1 border-t border-zinc-800/80 pt-4">
          <div className="px-3 pb-1 text-[11px] font-medium uppercase tracking-wider text-zinc-500">Live now</div>
          {live.slice(0, 8).map(g => (
            <NavLink key={g.event} to={`/games/${g.event}`} onClick={onPick}
              className="flex items-center justify-between rounded-lg px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-900">
              <span>{g.matchup}</span><span className="text-zinc-500">{g.score ?? g.period}</span>
            </NavLink>
          ))}
        </div>
      )}
      <div className="mt-auto space-y-3 px-1 pb-1">
        <ThemeToggle />
        <div className="px-2 text-[11px] text-zinc-500">Paper trading only · no real orders</div>
      </div>
    </nav>
  )
}

function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? 'daylight')
  const pick = (t: string) => { document.documentElement.dataset.theme = t; localStorage.setItem('sm-theme', t); setTheme(t) }
  return (
    <div className="grid grid-cols-2 gap-1 rounded-xl border border-zinc-800 bg-zinc-900/60 p-1 text-xs">
      {[['daylight', 'Daylight', Sun], ['midnight', 'Midnight', Moon]].map(([k, label, Icon]) => {
        const I = Icon as typeof Sun
        return (
          <button key={k as string} onClick={() => pick(k as string)}
            className={clsx('flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition', theme === k ? 'bg-zinc-950 text-zinc-100 shadow-sm ring-1 ring-zinc-800' : 'text-zinc-500 hover:text-zinc-300')}>
            <I className="h-3.5 w-3.5" />{label as string}
          </button>
        )
      })}
    </div>
  )
}

/** Shown when a refresh takes more than 2 s: usually the server waking up after a quiet spell. */
function Waking() {
  const n = useIsFetching()
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    if (!n) { setSlow(false); return }
    const t = setTimeout(() => setSlow(true), 2000)
    return () => clearTimeout(t)
  }, [n])
  if (!slow) return null
  return (
    <div className="fixed inset-x-0 bottom-4 z-50 flex justify-center px-4" style={{ marginBottom: 'env(safe-area-inset-bottom)' }}>
      <div className="flex items-center gap-2 rounded-full bg-zinc-900/90 px-4 py-2 text-xs text-zinc-200 shadow-lg ring-1 ring-zinc-700 backdrop-blur">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Updating · the server can take up to a minute to wake up
      </div>
    </div>
  )
}

export default function App() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 border-r border-zinc-800/80 sidebar backdrop-blur-xl lg:block">
        <div className="sticky top-0 h-screen"><Nav /></div>
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-zinc-800 bg-zinc-900"><Nav onPick={() => setOpen(false)} /></aside>
        </div>
      )}
      <main className="min-w-0 flex-1">
        <div className="sticky top-0 z-30 flex items-center gap-3 border-b border-zinc-800/80 bg-zinc-950/80 px-4 py-3 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(!open)} className="rounded-lg p-1.5 text-zinc-300 hover:bg-zinc-900" aria-label="Menu">
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <span className="text-sm font-semibold">sportsModel</span>
        </div>
        <div key={loc.pathname} className="animate-[fadein_.25s_ease]"><Outlet /></div>
      </main>
      <Waking />
    </div>
  )
}
