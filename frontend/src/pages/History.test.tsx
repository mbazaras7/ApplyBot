import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { RunSummary } from '@/api/keys'
import { fakeApi, renderWithClient } from '@/test/fakeApi'
import { REVIEW } from '@/test/review'

import { History } from './History'

const REPORT = `# Tailoring report: Graduate Engineer at Ryanair

## Fit: 78/100

| Requirement | Finding |
|---|---|
| Python | strength |
`

function summary(id: number, company: string, status: RunSummary['status']): RunSummary {
  return {
    id, thread_id: `t${id}`, created_at: '2026-12-04T10:00:00Z', status, step: null,
    company, title: 'Graduate Engineer', fit_score: 78,
  }
}

function detail(id: number, status: RunSummary['status'], done = false) {
  return {
    id, status, step: null, error: null, company: 'Ryanair', title: 'Graduate Engineer',
    fit_score: 78, created_at: '2026-12-04T10:00:00Z', updated_at: '2026-12-04T10:00:00Z',
    original_pages: 1, tailored_pages: done ? 1 : null, has_pdf: done, has_report: done,
  }
}

let runs: RunSummary[]
function serve() {
  runs = [summary(2, 'Ryanair', 'completed'), summary(1, 'Vhi', 'awaiting_review')]
  return fakeApi({
    'GET /runs': () => ({ json: runs }),
    'GET /runs/2': { json: detail(2, 'completed', true) },
    'GET /runs/2/report': { bytes: REPORT, type: 'text/markdown' },
    'GET /runs/1': { json: detail(1, 'awaiting_review') },
    'GET /runs/1/review': { json: REVIEW },
    'DELETE /runs/2': () => {
      runs = runs.filter((run) => run.id !== 2)
      return { status: 204 }
    },
    'POST /runs/2/export': {
      json: {
        files: [
          'C:\\Exports\\Ryanair - Graduate Engineer.pdf',
          'C:\\Exports\\Ryanair - Graduate Engineer.tex',
        ],
      },
    },
  })
}

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:pdf')
  URL.revokeObjectURL = vi.fn()
})
afterEach(() => {
  vi.unstubAllGlobals()
  delete window.pywebview
})

it('lists runs and filters them by company or role', async () => {
  serve()
  renderWithClient(<History />)
  const user = userEvent.setup()
  const list = await screen.findByRole('list', { name: 'Runs' })
  expect(within(list).getAllByRole('button')).toHaveLength(2)

  await user.type(screen.getByLabelText('Search runs'), 'vhi')
  expect(within(list).getAllByRole('button')).toHaveLength(1)
  expect(within(list).getByText('Vhi')).toBeInTheDocument()

  await user.clear(screen.getByLabelText('Search runs'))
  await user.type(screen.getByLabelText('Search runs'), 'nothing like this')
  expect(screen.getByText(/No runs match/)).toBeInTheDocument()
})

it('shows a finished run with its PDF button and rendered report', async () => {
  serve()
  renderWithClient(<History />)
  await userEvent.setup().click(await screen.findByRole('button', { name: /Ryanair/ }))
  expect(await screen.findByRole('button', { name: 'Show the tailored CV' })).toBeInTheDocument()
  const report = await screen.findByRole('article', { name: 'Report' })
  expect(within(report).getByRole('heading', { name: 'Fit: 78/100' })).toBeInTheDocument()
  expect(within(report).getByRole('table')).toHaveTextContent('Python')
})

it('opens the review for a run that is still waiting for it', async () => {
  serve()
  renderWithClient(<History />)
  await userEvent.setup().click(await screen.findByRole('button', { name: /Vhi/ }))
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeInTheDocument()
})

it('deletes a run after asking, and the list updates', async () => {
  const calls = serve()
  renderWithClient(<History />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /Ryanair/ }))
  await user.click(await screen.findByRole('button', { name: 'Delete run' }))
  expect(screen.getByText(/can't be undone/)).toBeInTheDocument()
  expect(calls.some((call) => call.method === 'DELETE')).toBe(false) // nothing yet

  await user.click(screen.getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(calls.some((call) => call.method === 'DELETE')).toBe(true))
  await waitFor(() =>
    expect(within(screen.getByRole('list', { name: 'Runs' })).getAllByRole('button')).toHaveLength(1),
  )
  expect(screen.getByText('Choose a run to see its CV and report.')).toBeInTheDocument()
})

it('saves the files to a folder picked in the desktop window', async () => {
  const calls = serve()
  window.pywebview = { api: { choose_folder: vi.fn(async () => 'C:\\Exports') } }
  renderWithClient(<History />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /Ryanair/ }))
  await user.click(await screen.findByRole('button', { name: 'Save files…' }))

  await waitFor(() =>
    expect(calls.find((call) => call.path === '/runs/2/export')?.body).toEqual({ folder: 'C:\\Exports' }),
  )
  expect(await screen.findByText(/Saved 2 files: Ryanair - Graduate Engineer.pdf/)).toBeInTheDocument()
})

it('has no Save button outside the desktop window', async () => {
  serve()
  renderWithClient(<History />)
  await userEvent.setup().click(await screen.findByRole('button', { name: /Ryanair/ }))
  await screen.findByRole('button', { name: 'Delete run' })
  expect(screen.queryByRole('button', { name: 'Save files…' })).toBeNull()
})

it('says the company is missing only while the job is still being read', async () => {
  fakeApi({
    'GET /runs': {
      json: [
        { ...summary(2, 'x', 'running'), company: null, title: null },
        { ...summary(1, 'x', 'awaiting_review'), company: null },
      ],
    },
  })
  renderWithClient(<History />)
  const list = await screen.findByRole('list', { name: 'Runs' })
  expect(within(list).getByText('Reading the job…')).toBeInTheDocument()
  expect(within(list).getByText('Company not named')).toBeInTheDocument()
})
