import { RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'

import type { ApiError } from '@/api/client'
import type { EditPlan, Problem } from '@/api/keys'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { usePreview } from '@/hooks/runs'

/** The CV as it would look with the current drafts, compiled when you ask. */
export function PreviewPane({ runId, plan }: { runId: number; plan: EditPlan }) {
  const preview = usePreview(runId)
  const [url, setUrl] = useState<string | null>(null)
  const [shownPlan, setShownPlan] = useState<string | null>(null)
  const current = JSON.stringify(plan)
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url) // free the previous PDF when a new one replaces it
  }, [url])

  const update = () =>
    preview.mutate(plan, {
      onSuccess: (pdf) => {
        setUrl(URL.createObjectURL(pdf))
        setShownPlan(current)
      },
    })
  const problems = ((preview.error as ApiError | null)?.body as { problems?: Problem[] } | undefined)
    ?.problems

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <Button onClick={update} disabled={preview.isPending}>
          <RefreshCw className={preview.isPending ? 'size-4 animate-spin' : 'size-4'} />
          {preview.isPending ? 'Compiling…' : 'Update preview'}
        </Button>
        {url && shownPlan !== current && (
          <span className="text-sm text-muted-foreground">Out of date: you've changed the text since</span>
        )}
      </div>
      {preview.isError && (
        <Alert variant="destructive">
          <AlertTitle>{preview.error.message}</AlertTitle>
          {problems && problems.length > 0 && (
            <AlertDescription>
              <ul className="list-disc pl-4">
                {problems.map((problem) => (
                  <li key={(problem.block_id ?? '') + problem.message}>
                    {problem.block_id ?? 'Whole CV'}: {problem.message}
                  </li>
                ))}
              </ul>
            </AlertDescription>
          )}
        </Alert>
      )}
      {url ? (
        <iframe title="Preview" src={url} className="h-[75vh] w-full rounded-lg border" />
      ) : (
        <p className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
          Click “Update preview” to see the CV with these edits.
        </p>
      )}
    </div>
  )
}
