// The data hooks on their own, with no component: how the phone app will use them.

import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ApiError } from '@/api/client'
import { keys, type EditPlan, type RunSummary } from '@/api/keys'
import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useDecide, usePreview, useRun, useRuns, type RunDetail, type RunStatus } from './runs'

afterEach(() => vi.unstubAllGlobals())

const gets = (calls: { method: string; path: string }[], path: string) =>
  calls.filter((c) => c.method === 'GET' && c.path === path).length

// --- useRun --------------------------------------------------------------------------

const FAST = 20 // poll every 20 ms in tests, instead of every second

function run(status: RunStatus, step: string | null = null): RunDetail {
  return {
    id: 7, status, step, error: null, company: 'Initech', title: 'Backend Engineer',
    fit_score: null, fit_threshold: null, created_at: '2026-11-29T10:00:00Z', updated_at: '2026-11-29T10:00:00Z',
    original_pages: null, tailored_pages: null, has_pdf: false, has_report: false,
  }
}

/** A fake server: each GET /runs/{id} answers with the next response, then repeats the last. */
function serve(...responses: (RunDetail | { status: number; detail: string })[]) {
  const urls: string[] = []
  const fetch = vi.fn(async (request: Request) => {
    urls.push(request.url)
    const next = responses[Math.min(urls.length - 1, responses.length - 1)]
    if ('detail' in next) {
      return new Response(JSON.stringify({ detail: next.detail }), { status: next.status })
    }
    return new Response(JSON.stringify(next), { headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetch)
  return { fetch, urls }
}

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

describe('useRun', () => {
  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  it('fetches nothing without a run', async () => {
    const { fetch } = serve(run('queued'))
    const { result } = renderHook(() => useRun(null, FAST), { wrapper })
    await pause(FAST * 5)
    expect(fetch).not.toHaveBeenCalled()
    expect(result.current.data).toBeUndefined()
  })

  it('polls while the run works, and stops when it waits for review', async () => {
    const { fetch, urls } = serve(
      run('queued'),
      run('running', 'Reading the job'),
      run('running', 'Analysing the fit'),
      run('awaiting_review', 'Waiting for review'),
    )
    const { result } = renderHook(() => useRun(7, FAST), { wrapper })

    await waitFor(() => expect(result.current.data?.status).toBe('awaiting_review'))
    expect(result.current.data?.step).toBe('Waiting for review')
    expect(urls.every((url) => url.endsWith('/runs/7'))).toBe(true)

    const calls = fetch.mock.calls.length
    await pause(FAST * 10)
    expect(fetch.mock.calls.length).toBe(calls) // no more requests once it's waiting
  })

  it.each(['completed', 'compile_failed', 'failed'] as const)(
    'stops polling when the run has %s',
    async (status) => {
      const { fetch } = serve(run('running'), run(status))
      const { result } = renderHook(() => useRun(7, FAST), { wrapper })
      await waitFor(() => expect(result.current.data?.status).toBe(status))
      const calls = fetch.mock.calls.length
      await pause(FAST * 10)
      expect(fetch.mock.calls.length).toBe(calls)
    },
  )

  it('shows the server error', async () => {
    serve({ status: 404, detail: 'No run 7.' })
    const { result } = renderHook(() => useRun(7, FAST), { wrapper })
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.error?.message).toBe('No run 7.')
  })

  it('follows a different run when the id changes', async () => {
    const { urls } = serve(run('awaiting_review'))
    const { rerender } = renderHook(({ id }) => useRun(id, FAST), {
      wrapper,
      initialProps: { id: 7 },
    })
    await waitFor(() => expect(urls.length).toBe(1))
    rerender({ id: 8 })
    await waitFor(() => expect(urls.at(-1)).toMatch(/\/runs\/8$/))
  })
})

it('a review decision restarts polling of the run', async () => {
  let status = 'awaiting_review'
  const calls = fakeApi({
    'GET /runs/4': () => ({
      json: {
        id: 4, status, step: null, error: null, company: null, title: null, fit_score: null,
        created_at: '2026-11-29T10:00:00Z', updated_at: '2026-11-29T10:00:00Z',
        original_pages: null, tailored_pages: null, has_pdf: false, has_report: false,
      },
    }),
    'POST /runs/4/decision': () => {
      status = 'queued'
      return { status: 202, json: { id: 4, status: 'queued' } }
    },
  })
  const { result } = renderHook(() => ({ run: useRun(4, 20), decide: useDecide(4) }), {
    wrapper: queryWrapper(),
  })
  await waitFor(() => expect(result.current.run.data?.status).toBe('awaiting_review'))
  const before = gets(calls, '/runs/4')

  await act(() => result.current.decide.mutateAsync({ action: 'approve', comment: '' }))

  // useDecide invalidated the run; it's queued again, so useRun keeps polling.
  await waitFor(() => expect(gets(calls, '/runs/4')).toBeGreaterThan(before + 2))
})

// --- useRuns -------------------------------------------------------------------------

const summary = (id: number, company: string): RunSummary => ({
  id, thread_id: `t${id}`, created_at: '2026-12-04T10:00:00Z', status: 'completed',
  step: null, company, title: 'Graduate Engineer', fit_score: 70,
})

it('loads the history list', async () => {
  const calls = fakeApi({ 'GET /runs': { json: [summary(2, 'Ryanair'), summary(1, 'Vhi')] } })
  const { result } = renderHook(() => useRuns(), { wrapper: queryWrapper() })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  expect(result.current.data?.map((run) => run.company)).toEqual(['Ryanair', 'Vhi'])
  expect(calls[0]).toMatchObject({ method: 'GET', path: '/runs' })
})

it("shows the server's error", async () => {
  fakeApi({ 'GET /runs': { status: 503, json: { detail: 'Database is busy.' } } })
  const { result } = renderHook(() => useRuns(), { wrapper: queryWrapper() })
  await waitFor(() => expect(result.current.error?.message).toBe('Database is busy.'))
})

it('refreshes when the runs key is invalidated', async () => {
  let runs = [summary(1, 'Vhi')]
  const calls = fakeApi({ 'GET /runs': () => ({ json: runs }) })
  const { result } = renderHook(() => ({ runs: useRuns(), client: useQueryClient() }), {
    wrapper: queryWrapper(),
  })
  await waitFor(() => expect(result.current.runs.data).toHaveLength(1))

  runs = [summary(2, 'Ryanair'), ...runs] // e.g. a new run was started
  await act(() => result.current.client.invalidateQueries({ queryKey: keys.runs }))

  await waitFor(() => expect(result.current.runs.data).toHaveLength(2))
  expect(calls).toHaveLength(2)
})

// --- usePreview ----------------------------------------------------------------------

const PLAN: EditPlan = {
  edits: [{ block_id: 'exp.acme.1', new_text: 'Built a Python service.', rationale: 'Edited by you' }],
}

it('sends the plan and returns the PDF', async () => {
  const calls = fakeApi({
    'POST /runs/3/preview': { bytes: '%PDF-1.7 preview', type: 'application/pdf' },
  })
  const { result } = renderHook(() => usePreview(3), { wrapper: queryWrapper() })

  let pdf: Blob | undefined
  await act(async () => {
    pdf = await result.current.mutateAsync(PLAN)
  })

  expect(calls).toHaveLength(1)
  expect(calls[0]).toMatchObject({ method: 'POST', path: '/runs/3/preview', body: PLAN })
  expect(pdf?.type).toBe('application/pdf')
  expect(await pdf!.text()).toBe('%PDF-1.7 preview')
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
})

it('keeps the problems when the edits have errors', async () => {
  const problems = [
    { block_id: 'exp.acme.1', rule: 'braces', message: 'Unbalanced braces', severity: 'error' },
  ]
  fakeApi({
    'POST /runs/3/preview': { status: 422, json: { detail: 'The edits have errors.', problems } },
  })
  const { result } = renderHook(() => usePreview(3), { wrapper: queryWrapper() })

  act(() => result.current.mutate(PLAN))

  await waitFor(() => expect(result.current.isError).toBe(true))
  expect(result.current.error?.message).toBe('The edits have errors.')
  expect((result.current.error as ApiError).body).toEqual({ detail: 'The edits have errors.', problems })
})

it("shows the server's message for other errors", async () => {
  fakeApi({
    'POST /runs/3/preview': { status: 409, json: { detail: "Run 3 isn't waiting for review." } },
  })
  const { result } = renderHook(() => usePreview(3), { wrapper: queryWrapper() })
  act(() => result.current.mutate(PLAN))
  await waitFor(() => expect(result.current.error?.message).toBe("Run 3 isn't waiting for review."))
})
