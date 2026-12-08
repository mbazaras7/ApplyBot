import { Search } from 'lucide-react'
import { useState } from 'react'

import type { RunSummary } from '@/api/keys'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { STATUS_LABELS } from '@/lib/runStatus'

/** No company yet: the job is still being read, or the posting never named one. */
function companyMissing(status: RunSummary['status']): string {
  return status === 'queued' || status === 'running' ? 'Reading the job…' : 'Company not named'
}

/** Runs, newest first, filtered by a search box (company or role). */
export function HistoryList(props: {
  runs: RunSummary[]
  selected: number | null
  onSelect: (runId: number) => void
}) {
  const [search, setSearch] = useState('')
  const term = search.trim().toLowerCase()
  // An empty search shows every run, including one too new to have a company or title.
  const shown = props.runs.filter(
    (run) => term === '' || [run.company, run.title].some((text) => text?.toLowerCase().includes(term)),
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="relative">
        <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          aria-label="Search runs"
          placeholder="Search company or role"
          className="pl-8"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      {props.runs.length === 0 && (
        <p className="text-sm text-muted-foreground">No runs yet. Start one from New run.</p>
      )}
      {props.runs.length > 0 && shown.length === 0 && (
        <p className="text-sm text-muted-foreground">No runs match “{search}”.</p>
      )}
      <ul className="flex flex-col gap-1" aria-label="Runs">
        {shown.map((run) => (
          <li key={run.id}>
            <button
              type="button"
              onClick={() => props.onSelect(run.id)}
              aria-current={props.selected === run.id ? 'true' : undefined}
              className={cn(
                'flex w-full flex-col gap-1 rounded-md border p-3 text-left text-sm hover:bg-accent/60',
                props.selected === run.id && 'border-primary bg-accent',
              )}
            >
              <span className="font-medium">{run.company ?? companyMissing(run.status)}</span>
              <span className="text-muted-foreground">{run.title ?? `Run ${run.id}`}</span>
              <span className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                {new Date(run.created_at).toLocaleDateString()}
                {run.fit_score !== null && <span>· fit {run.fit_score}</span>}
                <Badge variant="secondary">{STATUS_LABELS[run.status]}</Badge>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
