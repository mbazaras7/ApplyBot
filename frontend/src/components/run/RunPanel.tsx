import { LoaderCircle } from 'lucide-react'

import { ReviewScreen } from '@/components/review/ReviewScreen'
import { TailoredPdf } from '@/components/run/TailoredPdf'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useRun } from '@/hooks/runs'
import { STATUS_LABELS } from '@/lib/runStatus'


export function RunPanel({ runId }: { runId: number }) {
  const run = useRun(runId)

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Run {runId}
          {run.data && <Badge variant="secondary">{STATUS_LABELS[run.data.status]}</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {run.isPending && <p className="text-muted-foreground">Starting…</p>}
        {run.isError && (
          <Alert variant="destructive">
            <AlertDescription>{run.error.message}</AlertDescription>
          </Alert>
        )}
        {run.data && (
          <>
            {(run.data.title || run.data.company) && (
              <p>
                <span className="font-medium">{run.data.title ?? 'Unknown role'}</span> at{' '}
                {run.data.company ?? 'unknown company'}
              </p>
            )}
            {(run.data.status === 'queued' || run.data.status === 'running') && (
              <p className="flex items-center gap-2 text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" />
                {run.data.step ?? 'Waiting to start'}…
              </p>
            )}
            {run.data.status === 'awaiting_review' && <ReviewScreen runId={runId} />}
            {run.data.status === 'failed' && (
              <Alert variant="destructive">
                <AlertTitle>The run failed</AlertTitle>
                <AlertDescription>{run.data.error}</AlertDescription>
              </Alert>
            )}
            {run.data.status === 'compile_failed' && (
              <Alert variant="destructive">
                <AlertDescription>
                  The tailored CV didn't compile. The run folder has the LaTeX log.
                </AlertDescription>
              </Alert>
            )}
            {run.data.status === 'completed' && run.data.has_pdf && <TailoredPdf runId={runId} />}
          </>
        )}
      </CardContent>
    </Card>
  )
}
