import { useState } from 'react'

import { HistoryList } from '@/components/history/HistoryList'
import { ReportView } from '@/components/history/ReportView'
import { RunActions } from '@/components/history/RunActions'
import { RunPanel } from '@/components/RunPanel'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { useRuns } from '@/hooks/runs'
import { useRun } from '@/hooks/useRun'

/** One run from the history: its progress, review or result (the same panel as a new run,
 * so a run waiting for review can be finished here), then its actions and report. */
function RunDetail({ runId, onDeleted }: { runId: number; onDeleted: () => void }) {
  const run = useRun(runId) // shares RunPanel's cached copy: no extra requests
  const finished = run.data?.status === 'completed' || run.data?.status === 'compile_failed'
  const working = run.data?.status === 'queued' || run.data?.status === 'running'

  return (
    <div className="flex flex-col gap-4">
      <RunPanel key={runId} runId={runId} />
      {run.data && !working && (
        <RunActions runId={runId} canExport={finished} onDeleted={onDeleted} />
      )}
      {run.data?.has_report && <ReportView runId={runId} />}
    </div>
  )
}

export function History() {
  const runs = useRuns()
  const [selected, setSelected] = useState<number | null>(null)

  if (runs.isPending) return <p className="text-sm text-muted-foreground">Loading…</p>
  if (runs.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{runs.error.message}</AlertDescription>
      </Alert>
    )
  }
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(16rem,1fr)_3fr]">
      <HistoryList runs={runs.data} selected={selected} onSelect={setSelected} />
      {selected === null ? (
        <p className="text-sm text-muted-foreground">Choose a run to see its CV and report.</p>
      ) : (
        <RunDetail runId={selected} onDeleted={() => setSelected(null)} />
      )}
    </div>
  )
}
