import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { useApi, type Game } from '../lib/api'
import { dateTime } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, Input, Page, Select, Skeleton } from '../components/ui'

type Note = { id: string; ts: string; game: string; text: string; tags: string[] }

const TAGS = ['injury', 'foul trouble', 'bench', 'fouling', 'timeout', 'wind', 'lineup', 'other']

export default function Notes() {
  const qc = useQueryClient()
  const games = useApi<Game[]>('games', { refetch: 60_000 })
  const notes = useApi<Note[]>('notes', { refetch: 60_000 })
  const live = (games.data ?? []).filter(g => g.live)
  const soon = (games.data ?? []).filter(g => !g.live && !g.finished).slice(0, 10)
  const [game, setGame] = useState('')
  const [text, setText] = useState('')
  const [tags, setTags] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const pick = game || live[0]?.event || ''

  async function save() {
    if (!text.trim()) return
    setBusy(true); setErr(null)
    try {
      const r = await fetch('/api/notes', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ game: pick, text, tags }),
      })
      if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
      setText(''); setTags([])
      await qc.invalidateQueries({ queryKey: ['notes'] })
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }

  return (
    <Page title="Game notes" subtitle="Type what you see while watching. Each note is saved with the exact time, so it can be lined up with the recorded prices to see how fast the market reacted.">
      <Card title="New note">
        <div className="space-y-3">
          <Select value={pick} onChange={setGame} className="w-full">
            <option value="">No specific game</option>
            {live.length > 0 && <optgroup label="Live now">{live.map(g => <option key={g.event} value={g.event}>{g.matchup} · {g.score ?? g.period}</option>)}</optgroup>}
            {soon.length > 0 && <optgroup label="Upcoming">{soon.map(g => <option key={g.event} value={g.event}>{g.matchup} · {dateTime(g.start)}</option>)}</optgroup>}
          </Select>
          <Input value={text} onChange={e => setText(e.target.value)} placeholder="e.g. Embiid limping, grabbing left knee"
            className="w-full" onKeyDown={e => { if (e.key === 'Enter') save() }} />
          <div className="flex flex-wrap gap-1.5">
            {TAGS.map(t => (
              <button key={t} onClick={() => setTags(tags.includes(t) ? tags.filter(x => x !== t) : [...tags, t])}
                className={clsx('rounded-full px-3 py-1 text-xs ring-1 transition', tags.includes(t) ? 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/40' : 'text-zinc-400 ring-zinc-800 hover:text-zinc-200')}>
                {t}
              </button>
            ))}
          </div>
          <button onClick={save} disabled={busy || !text.trim()}
            className="w-full rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white disabled:opacity-40">
            {busy ? 'Saving…' : 'Save note'}
          </button>
          {err && <div className="text-xs text-rose-400">{err}</div>}
        </div>
      </Card>
      <Card title="Your notes" subtitle={notes.data ? `${notes.data.length} so far · about 30 are enough for a first check of market reaction time` : undefined} className="mt-4">
        {notes.error ? <ErrorBox error={notes.error} /> : !notes.data ? <Skeleton className="h-40" /> :
          notes.data.length === 0 ? <Empty>No notes yet.</Empty> : (
            <div className="divide-y divide-zinc-800/80">
              {notes.data.map(n => (
                <div key={n.id} className="py-2.5">
                  <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                    <span>{dateTime(n.ts)}</span>
                    {n.game && <span className="text-zinc-400">{(games.data ?? []).find(g => g.event === n.game)?.matchup ?? n.game}</span>}
                    {n.tags.map(t => <Badge key={t}>{t}</Badge>)}
                  </div>
                  <div className="mt-0.5 text-sm text-zinc-200">{n.text}</div>
                </div>
              ))}
            </div>
          )}
      </Card>
    </Page>
  )
}
