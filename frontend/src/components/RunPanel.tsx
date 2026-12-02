import { FileDown, LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'

import { ReviewScreen } from '@/components/review/ReviewScreen'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useTailoredPdf } from '@/hooks/runs'
import { useRun, type RunDetail } from '@/hooks/useRun'

const STATUS_LABELS: Record<RunDetail['status'], string> = {
  queued: 'Waiting to start',
  running: 'Working',
  awaiting_review: 'Ready for review',
  completed: 'Done',
  compile_failed: "Approved, but the PDF didn't compile",
  failed: 'Failed',
}

/** The finished CV, shown in the window (WebView2 has a PDF viewer built in). */
function TailoredPdf({ runId }: { runId: number }) {
  const [url, setUrl] = useState<string | null>(null)
  const load = useTailoredPdf(runId)
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url) // free the PDF's memory when it's no longer shown
  }, [url])

  if (url) return <iframe title="Tailored CV" src={url} className="h-[70vh] w-full rounded-lg border" />
  return (
    <div className="flex flex-col gap-2">
      <Button className="w-fit" disabled={load.isPending} onClick={() => load.mutate(undefined, { onSuccess: (blob) => setUrl(URL.createObjectURL(blob)) })}>
        <FileDown className="size-4" />
        Show the tailored CV
      </Button>
      {load.isError && (
        <Alert variant="destructive">
          <AlertDescription>{load.error.message}</AlertDescription>
        </Alert>
      )}
    </div>
  )
}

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
