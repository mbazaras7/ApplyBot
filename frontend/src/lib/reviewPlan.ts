// Turning the reviewer's drafts into the plan the API expects. Plain functions, no React:
// shared with the phone app and easy to test.

import type { EditPlan, ReviewRequest } from '@/api/keys'

/** Each block's current text, by block id. Blocks not in here are unchanged. */
export type Drafts = Record<string, string>

/** The text the last checked plan gives each block it changes. */
export function plannedTexts(review: ReviewRequest): Drafts {
  return Object.fromEntries(review.plan.edits.map((edit) => [edit.block_id, edit.new_text]))
}

/** The plan to send: one edit per block whose text differs from the original CV. A block
 * still holding the model's suggestion keeps the model's reason; anything else is yours. */
export function planFromDrafts(review: ReviewRequest, drafts: Drafts): EditPlan {
  const suggestions = new Map(review.entries.map((entry) => [entry.block_id, entry]))
  const edits = review.blocks.flatMap((block) => {
    const text = drafts[block.block_id] ?? block.text
    if (text === block.text) return []
    const suggestion = suggestions.get(block.block_id)
    const rationale =
      suggestion && suggestion.new === text ? suggestion.rationale : 'Edited by you'
    return [{ block_id: block.block_id, new_text: text, rationale }]
  })
  return { edits }
}

/** True when any block's draft differs from what the last checked plan says. */
export function hasUncheckedChanges(review: ReviewRequest, drafts: Drafts): boolean {
  const planned = plannedTexts(review)
  return review.blocks.some((block) => {
    const text = drafts[block.block_id] ?? block.text
    return text !== (planned[block.block_id] ?? block.text)
  })
}

/** Reviews saved before Milestone 11 have no `blocks`: fall back to the edited ones. */
export function reviewBlocks(review: ReviewRequest): ReviewRequest['blocks'] {
  if (review.blocks.length > 0) return review.blocks
  return review.entries.map((entry) => ({
    block_id: entry.block_id,
    where: entry.where,
    kind: 'item' as const,
    text: entry.old,
  }))
}
