import { useQueryClient } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { keys, type RunSummary } from '@/api/keys'
import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useRuns } from './runs'

const summary = (id: number, company: string): RunSummary => ({
  id, thread_id: `t${id}`, created_at: '2026-12-04T10:00:00Z', status: 'completed',
  step: null, company, title: 'Graduate Engineer', fit_score: 70,
})

afterEach(() => vi.unstubAllGlobals())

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
