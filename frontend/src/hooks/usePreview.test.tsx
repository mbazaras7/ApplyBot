import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import type { ApiError } from '@/api/client'
import type { EditPlan } from '@/api/keys'
import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { usePreview } from './runs'

const PLAN: EditPlan = {
  edits: [{ block_id: 'exp.acme.1', new_text: 'Built a Python service.', rationale: 'Edited by you' }],
}

afterEach(() => vi.unstubAllGlobals())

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
