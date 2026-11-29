// A simple review: the proposed edits and approve / reject. Milestone 11 replaces this
// with the full editor and a live PDF preview.

import { Check, X } from 'lucide-react'
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useDecide, useReview } from '@/hooks/runs'

export function SimpleReview({ runId }: { runId: number }) {
  const review = useReview(runId, true)
  const decide = useDecide(runId)
  const [rejecting, setRejecting] = useState(false)
  const [comment, setComment] = useState('')

  if (review.isPending) return <p className="text-sm text-muted-foreground">Loading the review…</p>
  if (review.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{review.error.message}</AlertDescription>
      </Alert>
    )
  }
  const { analysis, entries, can_approve: canApprove } = review.data
  const gaps = analysis?.findings.filter((finding) => finding.kind === 'gap') ?? []

  return (
    <div className="flex flex-col gap-4">
      {analysis && (
        <div className="flex flex-col gap-4">
          <div className="text-base font-semibold">Fit {analysis.fit_score}/100</div>
          <section className="flex flex-col gap-1">
            <h3 className="text-base font-semibold">Reasoning</h3>
            <p className="text-s leading-relaxed text-foreground">{analysis.fit_reasoning}</p>
          </section>
          {gaps.length > 0 && (
            <section className="flex flex-col gap-1">
              <h3 className="text-base font-semibold">Gaps</h3>
              <p className="text-s leading-relaxed text-foreground">
                {gaps.map((gap) => gap.requirement).join(', ')}
              </p>
            </section>
          )}
        </div>
      )}

      <ol className="flex flex-col gap-3">
        {entries.map((entry) => (
          <li key={entry.block_id} className="rounded-lg border p-3 text-sm">
            <div className="mb-2 text-xs text-muted-foreground">{entry.where}</div>
            <p className="text-muted-foreground line-through">{entry.old}</p>
            <p className="mt-1">{entry.new}</p>
            <p className="mt-2 text-xs text-muted-foreground">Why: {entry.rationale}</p>
            {entry.problems.map((problem) => (
              <Badge
                key={problem.rule + problem.message}
                variant={problem.severity === 'error' ? 'destructive' : 'outline'}
                className="mt-2 mr-1"
              >
                {problem.message}
              </Badge>
            ))}
          </li>
        ))}
      </ol>
      {entries.length === 0 && <p className="text-sm">No edits were proposed.</p>}

      {rejecting ? (
        <div className="flex flex-col gap-2">
          <Textarea
            aria-label="What should change"
            placeholder="What should change? (optional)"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
          <div className="flex gap-2">
            <Button
              variant="destructive"
              disabled={decide.isPending}
              onClick={() => decide.mutate({ action: 'reject', comment })}
            >
              Reject and try again
            </Button>
            <Button variant="ghost" onClick={() => setRejecting(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex gap-2">
          <Button
            disabled={!canApprove || decide.isPending}
            onClick={() => decide.mutate({ action: 'approve', comment: '' })}
          >
            <Check className="size-4" />
            Approve
          </Button>
          <Button variant="outline" onClick={() => setRejecting(true)}>
            <X className="size-4" />
            Reject
          </Button>
        </div>
      )}
      {decide.isError && (
        <Alert variant="destructive">
          <AlertDescription>{decide.error.message}</AlertDescription>
        </Alert>
      )}
    </div>
  )
}
