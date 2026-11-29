import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, renderWithClient } from '@/test/fakeApi'

import { SimpleReview } from './SimpleReview'

const REVIEW = {
  plan: { edits: [] },
  attempts: 1,
  can_approve: true,
  dropped: [],
  plan_problems: [],
  analysis: {
    fit_score: 72,
    fit_reasoning: 'Strong Python, no Kubernetes.',
    findings: [
      { requirement: 'Python', kind: 'strength', evidence: ['exp.acme.1'], note: '' },
      { requirement: 'Kubernetes', kind: 'gap', evidence: [], note: '' },
    ],
  },
  entries: [
    {
      block_id: 'exp.acme.1',
      where: 'Experience > Acme Corp',
      old: 'Built an ingestion service.',
      new: 'Built a Python ingestion service.',
      rationale: 'Mirrors the Python requirement.',
      problems: [{ block_id: 'exp.acme.1', rule: 'length', message: 'Grew by 25%', severity: 'warning' }],
    },
  ],
}

afterEach(() => vi.unstubAllGlobals())

it('shows the fit, the gaps and each edit with its warnings', async () => {
  fakeApi({ 'GET /runs/3/review': { json: REVIEW } })
  renderWithClient(<SimpleReview runId={3} />)
  expect(await screen.findByText('Fit 72/100')).toBeInTheDocument()
  expect(screen.getByText('Kubernetes')).toBeInTheDocument()
  expect(screen.getByText('Built an ingestion service.')).toBeInTheDocument()
  expect(screen.getByText('Built a Python ingestion service.')).toBeInTheDocument()
  expect(screen.getByText('Grew by 25%')).toBeInTheDocument()
})

it('approves', async () => {
  const calls = fakeApi({
    'GET /runs/3/review': { json: REVIEW },
    'POST /runs/3/decision': { status: 202, json: { id: 3, status: 'queued' } },
  })
  renderWithClient(<SimpleReview runId={3} />)
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Approve' }))
  await waitFor(() =>
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ action: 'approve', comment: '' }),
  )
})

it('rejects with a comment', async () => {
  const calls = fakeApi({
    'GET /runs/3/review': { json: REVIEW },
    'POST /runs/3/decision': { status: 202, json: { id: 3, status: 'queued' } },
  })
  renderWithClient(<SimpleReview runId={3} />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Reject' }))
  await user.type(screen.getByLabelText('What should change'), 'Focus on backend work')
  await user.click(screen.getByRole('button', { name: 'Reject and try again' }))
  await waitFor(() =>
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({
      action: 'reject',
      comment: 'Focus on backend work',
    }),
  )
})

it("can't approve while hand edits have errors", async () => {
  fakeApi({ 'GET /runs/3/review': { json: { ...REVIEW, can_approve: false } } })
  renderWithClient(<SimpleReview runId={3} />)
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeDisabled()
})
