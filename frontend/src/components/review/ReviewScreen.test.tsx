import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { fakeApi, renderWithClient } from '@/test/fakeApi'
import { REVIEW, SUGGESTED } from '@/test/review'

import { ReviewScreen } from './ReviewScreen'

beforeEach(() => {
  // jsdom has no object URLs: the preview's PDF gets a fake one.
  URL.createObjectURL = vi.fn(() => 'blob:preview')
  URL.revokeObjectURL = vi.fn()
})
afterEach(() => vi.unstubAllGlobals())

function serve(review = REVIEW) {
  return fakeApi({
    'GET /runs/3/review': { json: review },
    'POST /runs/3/decision': { status: 202, json: { id: 3, status: 'queued' } },
    'POST /runs/3/preview': { bytes: '%PDF', type: 'application/pdf' },
  })
}
/** All the words marked as added in a block. */
const added = (block: HTMLElement) =>
  within(block).getAllByLabelText('added').map((el) => el.textContent).join('')
const decision = (calls: ReturnType<typeof fakeApi>) =>
  calls.find((call) => call.path === '/runs/3/decision')?.body

it('shows the fit and counts, with each section opening on click', async () => {
  serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const user = userEvent.setup()
  expect(await screen.findByText('Fit 72/100')).toBeInTheDocument()
  expect(screen.getByText('1 strengths')).toBeInTheDocument()
  expect(screen.getByText('1 gaps')).toBeInTheDocument()
  expect(screen.queryByText('Strong Python, no Kubernetes.')).toBeNull() // closed at first

  await user.click(screen.getByRole('button', { name: 'Reasoning' }))
  expect(screen.getByText('Strong Python, no Kubernetes.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /^Gaps/ }))
  expect(within(screen.getByRole('list', { name: 'Gaps' })).getByText('Kubernetes')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /^Strengths/ }))
  expect(within(screen.getByRole('list', { name: 'Strengths' })).getByText('Python')).toBeInTheDocument()
})

it('lists every editable block, with a word diff for the changed one', async () => {
  serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const changed = await screen.findByLabelText('Bullet exp.acme.1')
  expect(added(changed)).toContain('Python')
  expect(within(changed).getByText('Grew by 12%')).toBeInTheDocument()
  expect(within(changed).getByText('Why: Mirrors Python.')).toBeInTheDocument()
  expect(screen.getByLabelText('Summary summary.1')).toHaveTextContent('Recent CS graduate.')
  expect(screen.getByLabelText('Bullet exp.acme.2')).toHaveTextContent('Wrote integration tests.')
  expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled()
})

it('sends your own edits to be checked before approving', async () => {
  const calls = serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const user = userEvent.setup()
  const untouched = await screen.findByLabelText('Bullet exp.acme.2')
  await user.click(within(untouched).getByRole('button', { name: 'Edit' }))
  await user.type(within(untouched).getByLabelText('Text of exp.acme.2'), ' in pytest')

  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Check my edits' }))
  await waitFor(() =>
    expect(decision(calls)).toEqual({
      action: 'edit',
      comment: '',
      plan: {
        edits: [
          { block_id: 'exp.acme.1', new_text: SUGGESTED, rationale: 'Mirrors Python.' },
          { block_id: 'exp.acme.2', new_text: 'Wrote integration tests. in pytest', rationale: 'Edited by you' },
        ],
      },
    }),
  )
})

it('reverts a suggestion, and can bring it back', async () => {
  serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const user = userEvent.setup()
  const block = await screen.findByLabelText('Bullet exp.acme.1')
  await user.click(within(block).getByRole('button', { name: 'Revert' }))
  expect(within(block).queryByLabelText('added')).toBeNull()
  expect(screen.getByRole('button', { name: 'Check my edits' })).toBeInTheDocument()

  await user.click(within(block).getByRole('button', { name: 'Use suggestion' }))
  expect(added(block)).toContain('Python')
  expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument() // nothing unchecked
})

it('approves', async () => {
  const calls = serve()
  renderWithClient(<ReviewScreen runId={3} />)
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Approve' }))
  await waitFor(() => expect(decision(calls)).toEqual({ action: 'approve', comment: '' }))
})

it("can't approve while your edits have errors", async () => {
  serve({ ...REVIEW, can_approve: false })
  renderWithClient(<ReviewScreen runId={3} />)
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeDisabled()
  expect(screen.getByText('Fix the errors in your edits to approve.')).toBeInTheDocument()
})

it('previews the current text on request, and says when it is out of date', async () => {
  const calls = serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Update preview' }))

  expect(await screen.findByTitle('Preview')).toHaveAttribute('src', 'blob:preview')
  expect(calls.find((call) => call.path === '/runs/3/preview')?.body).toEqual(REVIEW.plan)
  expect(screen.queryByText(/Out of date/)).toBeNull()

  await user.click(within(screen.getByLabelText('Bullet exp.acme.1')).getByRole('button', { name: 'Revert' }))
  expect(screen.getByText(/Out of date/)).toBeInTheDocument()
})

it("lists a preview's problems", async () => {
  fakeApi({
    'GET /runs/3/review': { json: REVIEW },
    'POST /runs/3/preview': {
      status: 422,
      json: {
        detail: 'The edits have errors.',
        problems: [{ block_id: 'exp.acme.1', rule: 'braces', message: 'Unbalanced braces', severity: 'error' }],
      },
    },
  })
  renderWithClient(<ReviewScreen runId={3} />)
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Update preview' }))
  expect(await screen.findByText('The edits have errors.')).toBeInTheDocument()
  expect(screen.getByText('exp.acme.1: Unbalanced braces')).toBeInTheDocument()
})

it('shows rejected suggestions, and uses one anyway as your edit', async () => {
  const calls = serve()
  renderWithClient(<ReviewScreen runId={3} />)
  const user = userEvent.setup()
  const rejected = await screen.findByLabelText('Rejected exp.acme.2')
  expect(within(rejected).getByText('new skill not in your CV: Kubernetes')).toBeInTheDocument()
  expect(added(rejected)).toContain('Kubernetes')

  await user.click(within(rejected).getByRole('button', { name: 'Use anyway' }))
  expect(added(screen.getByLabelText('Bullet exp.acme.2'))).toContain('Kubernetes') // now in your CV
  expect(screen.queryByLabelText('Rejected exp.acme.2')).toBeNull()
  expect(screen.getByText('All in use.')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Check my edits' }))
  await waitFor(() => {
    const body = decision(calls) as { plan: { edits: { block_id: string; rationale: string }[] } }
    expect(body.plan.edits.find((edit) => edit.block_id === 'exp.acme.2')?.rationale).toMatch(
      /used despite: new skill not in your CV: Kubernetes/,
    )
  })
})

it('warns when the job looks like a poor fit', async () => {
  serve({ ...REVIEW, low_fit: true, analysis: { ...REVIEW.analysis!, fit_score: 38 } })
  renderWithClient(<ReviewScreen runId={3} />)
  expect(await screen.findByText('This job looks like a poor fit (38/100)')).toBeInTheDocument()
})

it('does not warn for a good fit', async () => {
  serve()
  renderWithClient(<ReviewScreen runId={3} />)
  await screen.findByText('Fit 72/100')
  expect(screen.queryByText(/poor fit/)).toBeNull()
})
