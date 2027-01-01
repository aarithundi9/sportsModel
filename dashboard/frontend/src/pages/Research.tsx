import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ArrowLeft, FileText, ShieldCheck } from 'lucide-react'
import { useApi, type Research as R, type Strategy } from '../lib/api'
import { StratChip } from '../components/strategy'
import { day } from '../lib/format'
import { Badge, Card, ErrorBox, Page, Skeleton, Tabs } from '../components/ui'

const LABEL: Record<string, string> = { pass: 'Passed', fail: 'No edge', live: 'Paper trading', mixed: 'Mixed', info: 'Descriptive' }

export default function Research() {
  const { report } = useParams()
  return report ? <Report name={report} /> : <Registry />
}

function Registry() {
  const { data, error, isLoading } = useApi<R[]>('research')
  const reports = useApi<string[]>('reports')
  const strats = useApi<Strategy[]>('paper/summary')
  const name = (c: string) => strats.data?.find(x => x.strat === c)?.name
  const [f, setF] = useState<'all' | 'live' | 'fail' | 'mixed' | 'info'>('all')
  const items = useMemo(() => (data ?? []).filter(d => f === 'all' || d.status === f), [data, f])
  const counts = (s: string) => (data ?? []).filter(d => d.status === s).length

  return (
    <Page title="Research" subtitle="Every idea tested so far, what it found, and the full write-up. ‘Pre-registered’ means the test was fixed in writing before looking at the holdout data."
      actions={<Tabs value={f} onChange={setF} options={[
        { value: 'all', label: `All ${data?.length ?? ''}` }, { value: 'live', label: `Paper trading ${counts('live')}` },
        { value: 'mixed', label: `Mixed ${counts('mixed')}` }, { value: 'fail', label: `No edge ${counts('fail')}` }, { value: 'info', label: `Descriptive ${counts('info')}` }]} />}>
      {error && <ErrorBox error={error} />}
      {isLoading && <Skeleton className="h-96" />}
      {strats.data && (
        <Card title="Paper strategies: what S1, S2… are" subtitle="Each live paper strategy and the research idea it came from. Tap a row for the write-up.">
          <div className="divide-y divide-zinc-800/80">
            {strats.data.map(x => (
              <Link key={x.strat} to={x.origin ? `/research/${x.origin.report}` : '/paper'}
                className="grid grid-cols-[3.5rem_1fr] gap-3 py-2.5 hover:bg-zinc-800/30 sm:grid-cols-[3.5rem_14rem_1fr]">
                <div className="pt-0.5"><StratChip code={x.strat} /></div>
                <div className="text-sm font-medium text-zinc-100">{x.name}</div>
                <div className="col-start-2 text-xs text-zinc-400 sm:col-start-auto">
                  {x.desc}
                  {x.origin && <span className="mt-0.5 block text-emerald-300/80">From research: {x.origin.title}</span>}
                </div>
              </Link>
            ))}
          </div>
        </Card>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {items.map(r => (
          <Link key={r.id} to={`/research/${r.report}`} className="group flex flex-col rounded-2xl border border-zinc-800/80 bg-zinc-900/75 backdrop-blur-sm card p-5 transition hover:border-zinc-700 hover:bg-zinc-900">
            <div className="flex items-start justify-between gap-3">
              <div className="text-xs text-zinc-500">{r.area} · {r.venue}</div>
              <Badge kind={r.status}>{LABEL[r.status]}</Badge>
            </div>
            <div className="mt-1.5 font-medium text-zinc-100 group-hover:text-white">{r.title}</div>
            <p className="mt-1.5 text-sm text-zinc-400">{r.hypothesis}</p>
            <div className="mt-3 rounded-xl bg-zinc-950/60 px-3 py-2 text-sm text-zinc-200">{r.key}</div>
            {r.paper?.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-zinc-400">
                Paper-traded as {r.paper.map(c => <StratChip key={c} code={c} title={name(c)} />)}
              </div>
            )}
            <div className="mt-3 flex items-center gap-3 text-xs text-zinc-500">
              <span className="flex items-center gap-1"><FileText className="h-3.5 w-3.5" />{r.report}</span>
              {r.prereg && <span className="flex items-center gap-1 text-emerald-400/80"><ShieldCheck className="h-3.5 w-3.5" />Pre-registered</span>}
              <span className="ml-auto">updated {day(r.updated)}</span>
            </div>
          </Link>
        ))}
      </div>
      {reports.data && (
        <Card title="All reports">
          <div className="flex flex-wrap gap-2">
            {reports.data.map(n => <Link key={n} to={`/research/${n}`} className="rounded-lg border border-zinc-800 px-2.5 py-1 text-xs text-zinc-300 hover:border-zinc-600 hover:text-white">{n}</Link>)}
          </div>
        </Card>
      )}
    </Page>
  )
}

function Report({ name }: { name: string }) {
  const { data, error, isLoading } = useApi<string>(`reports/${name}`)
  return (
    <Page title={name.replace('.md', '').replaceAll('_', ' ')}
      actions={<Link to="/research" className="flex items-center gap-1.5 text-sm text-zinc-400 hover:text-zinc-200"><ArrowLeft className="h-4 w-4" />All research</Link>}>
      {error && <ErrorBox error={error} />}
      {isLoading && <Skeleton className="h-96" />}
      {data && (
        <article className="prose prose-invert prose-zinc max-w-none rounded-2xl border border-zinc-800/80 bg-zinc-900/40 px-6 py-6 prose-headings:tracking-tight prose-a:text-emerald-300 prose-code:rounded prose-code:bg-zinc-800 prose-code:px-1 prose-code:py-0.5 prose-code:before:content-none prose-code:after:content-none prose-table:text-sm prose-th:text-zinc-300 sm:px-10">
          <div className="scroll-thin overflow-x-auto"><ReactMarkdown remarkPlugins={[remarkGfm]}
            components={{ a: ({ href, children }) => href && href.endsWith('.md') && !href.includes('/') ? <Link to={`/research/${href}`}>{children}</Link> : <a href={href} target="_blank" rel="noreferrer">{children}</a> }}>
            {data}</ReactMarkdown></div>
        </article>
      )}
    </Page>
  )
}
