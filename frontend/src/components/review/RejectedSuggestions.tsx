import { ShieldAlert } from 'lucide-react'

import type { ReviewRequest } from '@/api/keys'
import { Button } from '@/components/ui/button'
import type { Drafts } from '@/lib/reviewPlan'

import { WordDiff } from './WordDiff'

/** Edits the model suggested that the validators rejected (and so dropped). "Use anyway"
 * makes one your own edit: it then goes through "Check my edits" like anything you write,
 * where truthfulness checks only warn but broken LaTeX still blocks. */
export function RejectedSuggestions(props: {
  review: ReviewRequest
  drafts: Drafts
  onUse: (blockId: string, text: string) => void
}) {
  const blocks = new Map(props.review.blocks.map((block) => [block.block_id, block]))
  const waiting = props.review.dropped.filter(
    (dropped) => props.drafts[dropped.edit.block_id] !== dropped.edit.new_text,
  )
  if (props.review.dropped.length === 0) return null

  return (
    <section className="flex flex-col gap-2" aria-label="Rejected suggestions">
      <h3 className="flex items-center gap-2 text-base font-semibold">
        <ShieldAlert className="size-4" />
        Rejected suggestions <span className="text-muted-foreground">({waiting.length})</span>
      </h3>
      <p className="text-sm text-muted-foreground">
        The checks rejected these. If one is true, you can use it anyway: it becomes your
        edit, and the report notes that you overrode the check.
      </p>
      {waiting.length === 0 && <p className="text-sm text-muted-foreground">All in use.</p>}
      {waiting.map(({ edit, reasons }) => {
        const block = blocks.get(edit.block_id)
        return (
          <article
            key={edit.block_id}
            aria-label={`Rejected ${edit.block_id}`}
            className="rounded-lg border border-dashed p-3"
          >
            <div className="mb-2 flex items-center gap-2">
              <span className="text-xs text-muted-foreground">{block?.where ?? edit.block_id}</span>
              <Button
                size="sm"
                variant="outline"
                className="ml-auto"
                onClick={() => props.onUse(edit.block_id, edit.new_text)}
              >
                Use anyway
              </Button>
            </div>
            {block ? (
              <WordDiff old={block.text} new={edit.new_text} />
            ) : (
              <p className="text-sm">{edit.new_text}</p>
            )}
            <p className="mt-2 text-xs text-muted-foreground">Why: {edit.rationale}</p>
            <ul className="mt-2 list-disc pl-5 text-xs text-destructive">
              {reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          </article>
        )
      })}
    </section>
  )
}
