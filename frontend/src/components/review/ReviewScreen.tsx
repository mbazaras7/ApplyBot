// The review screen: the fit, every editable block (with word diffs), a PDF preview, and
// check / approve / reject. Data comes from hooks; this file only lays it out and keeps
// the drafts (your unsent text) in local state.

import { Check, ShieldCheck, TriangleAlert, X } from 'lucide-react'
import { useState } from 'react'

import type { ReviewRequest } from '@/api/keys'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useDecide, useReview } from '@/hooks/runs'
import {
  hasUncheckedChanges,
  planFromDrafts,
  plannedTexts,
  reviewBlocks,
  type Drafts,
} from '@/lib/reviewPlan'

import { BlockEditor } from './BlockEditor'
import { FitSummary } from './FitSummary'
import { PreviewPane } from './PreviewPane'
import { RejectedSuggestions } from './RejectedSuggestions'

export function ReviewScreen({ runId }: { runId: number }) {
  const review = useReview(runId, true)
  if (review.isPending) return <p className="text-sm text-muted-foreground">Loading the review…</p>
  if (review.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{review.error.message}</AlertDescription>
      </Alert>
    )
  }
  return <ReviewEditor runId={runId} review={{ ...review.data, blocks: reviewBlocks(review.data) }} />
}

function ReviewEditor({ runId, review }: { runId: number; review: ReviewRequest }) {
  const decide = useDecide(runId)
  // Start from the plan as checked; your changes go here until you send them.
  const [drafts, setDrafts] = useState<Drafts>(() => plannedTexts(review))
  const [rejecting, setRejecting] = useState(false)
  const [comment, setComment] = useState('')

  const plan = planFromDrafts(review, drafts)
  const unchecked = hasUncheckedChanges(review, drafts)
  const suggestions = new Map(review.entries.map((entry) => [entry.block_id, entry]))
  const groups = groupByPlace(review.blocks)
  const planProblems = review.plan_problems

  return (
    <div className="flex flex-col gap-6">
      {review.low_fit && review.analysis && (
        <Alert variant="destructive">
          <TriangleAlert className="size-4" />
          <AlertTitle>This job looks like a poor fit ({review.analysis.fit_score}/100)</AlertTitle>
          <AlertDescription>
            The edits can only reword what your CV already shows, so they won't close the gaps.
            You can still review and use them.
          </AlertDescription>
        </Alert>
      )}
      {review.analysis && <FitSummary analysis={review.analysis} />}

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="flex flex-col gap-4" aria-label="Your CV">
          <h3 className="text-base font-semibold">
            Your CV <span className="text-sm font-normal text-muted-foreground">
              ({plan.edits.length} block{plan.edits.length === 1 ? '' : 's'} changed)
            </span>
          </h3>
          {[...groups].map(([where, blocks]) => (
            <div key={where} className="flex flex-col gap-2">
              <h4 className="text-sm font-medium text-muted-foreground">{where}</h4>
              {blocks.map((block) => (
                <BlockEditor
                  key={block.block_id}
                  block={block}
                  text={drafts[block.block_id] ?? block.text}
                  suggestion={suggestions.get(block.block_id)}
                  problems={suggestions.get(block.block_id)?.problems ?? []}
                  onChange={(text) => setDrafts((current) => ({ ...current, [block.block_id]: text }))}
                />
              ))}
            </div>
          ))}
          <RejectedSuggestions
            review={review}
            drafts={drafts}
            onUse={(blockId, text) => setDrafts((current) => ({ ...current, [blockId]: text }))}
          />
        </section>

        <section className="flex flex-col gap-3 xl:sticky xl:top-4 xl:self-start" aria-label="Preview">
          <h3 className="text-base font-semibold">Preview</h3>
          <PreviewPane runId={runId} plan={plan} />
        </section>
      </div>

      {planProblems.length > 0 && (
        <Alert variant="destructive">
          <AlertDescription>
            {planProblems.map((problem) => problem.message).join(' ')}
          </AlertDescription>
        </Alert>
      )}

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
        <div className="flex flex-wrap items-center gap-2">
          {unchecked ? (
            // Your changes go back through the validators first (structure errors block,
            // truthfulness only warns), then the review comes back for approval.
            <Button
              disabled={decide.isPending}
              onClick={() => decide.mutate({ action: 'edit', plan, comment: '' })}
            >
              <ShieldCheck className="size-4" />
              Check my edits
            </Button>
          ) : (
            <Button
              disabled={!review.can_approve || decide.isPending}
              onClick={() => decide.mutate({ action: 'approve', comment: '' })}
            >
              <Check className="size-4" />
              Approve
            </Button>
          )}
          <Button variant="outline" onClick={() => setRejecting(true)}>
            <X className="size-4" />
            Reject
          </Button>
          {unchecked && (
            <span className="text-sm text-muted-foreground">
              Check your edits before approving.
            </span>
          )}
          {!unchecked && !review.can_approve && (
            <span className="text-sm text-destructive">Fix the errors in your edits to approve.</span>
          )}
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

/** Blocks grouped by where they sit ("Experience > Acme Corp"), in CV order. */
function groupByPlace(blocks: ReviewRequest['blocks']): Map<string, ReviewRequest['blocks']> {
  const groups = new Map<string, ReviewRequest['blocks']>()
  for (const block of blocks) groups.set(block.where, [...(groups.get(block.where) ?? []), block])
  return groups
}
