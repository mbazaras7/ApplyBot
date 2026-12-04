import { describe, expect, it } from 'vitest'

import { REVIEW, SUGGESTED } from '@/test/review'

import { hasUncheckedChanges, planFromDrafts, plannedTexts, reviewBlocks } from './reviewPlan'

describe('planFromDrafts', () => {
  it("keeps the model's edit and reason while the suggestion is unchanged", () => {
    expect(planFromDrafts(REVIEW, plannedTexts(REVIEW))).toEqual(REVIEW.plan)
  })

  it('adds your own edits, and leaves out reverted blocks', () => {
    const drafts = {
      'exp.acme.1': REVIEW.blocks[1].text, // reverted to the original
      'exp.acme.2': 'Wrote integration tests in pytest.',
    }
    expect(planFromDrafts(REVIEW, drafts)).toEqual({
      edits: [
        { block_id: 'exp.acme.2', new_text: 'Wrote integration tests in pytest.', rationale: 'Edited by you' },
      ],
    })
  })

  it("marks a reworded suggestion as yours", () => {
    const plan = planFromDrafts(REVIEW, { 'exp.acme.1': `${SUGGESTED} Daily.` })
    expect(plan.edits[0].rationale).toBe('Edited by you')
  })
})

describe('hasUncheckedChanges', () => {
  it('is false for the plan as checked', () => {
    expect(hasUncheckedChanges(REVIEW, plannedTexts(REVIEW))).toBe(false)
  })

  it('is true after a change, and false again after undoing it', () => {
    const checked = plannedTexts(REVIEW)
    expect(hasUncheckedChanges(REVIEW, { ...checked, 'exp.acme.2': 'New text' })).toBe(true)
    expect(hasUncheckedChanges(REVIEW, { ...checked, 'exp.acme.2': REVIEW.blocks[2].text })).toBe(false)
  })
})

it('falls back to the edited blocks for reviews without a block list', () => {
  const old = reviewBlocks({ ...REVIEW, blocks: [] })
  expect(old.map((block) => block.block_id)).toEqual(['exp.acme.1'])
  expect(old[0].text).toBe(REVIEW.entries[0].old)
})

it('records why a rejected suggestion you used was rejected', () => {
  const [rejected] = REVIEW.dropped
  const plan = planFromDrafts(REVIEW, { ...plannedTexts(REVIEW), 'exp.acme.2': rejected.edit.new_text })
  expect(plan.edits.find((edit) => edit.block_id === 'exp.acme.2')?.rationale).toBe(
    'Mirrors the Kubernetes requirement. (used despite: new skill not in your CV: Kubernetes)',
  )
})
