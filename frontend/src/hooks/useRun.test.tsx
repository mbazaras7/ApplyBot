import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useRun, type RunDetail, type RunStatus } from './useRun'

const FAST = 20 // poll every 20 ms in tests, instead of every second

function run(status: RunStatus, step: string | null = null): RunDetail {
  return {
    id: 7, status, step, error: null, company: 'Initech', title: 'Backend Engineer',
    fit_score: null, created_at: '2026-11-29T10:00:00Z', updated_at: '2026-11-29T10:00:00Z',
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
