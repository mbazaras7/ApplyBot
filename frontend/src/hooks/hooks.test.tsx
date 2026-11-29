// The data hooks on their own, with no component: how the phone app will use them.

import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useAddFact, useProfile } from './profile'
import { useDecide } from './runs'
import { useSaveApiKey, useSettings } from './settings'
import { useRun } from './useRun'

afterEach(() => vi.unstubAllGlobals())

const gets = (calls: { method: string; path: string }[], path: string) =>
  calls.filter((c) => c.method === 'GET' && c.path === path).length

it('adding a fact refreshes the profile everywhere it is shown', async () => {
  const facts: unknown[] = []
  const calls = fakeApi({
    'GET /profile': () => ({ json: { cv: null, facts: [...facts], instructions: '' } }),
    'POST /profile/facts': (body) => {
      facts.push({ id: 1, position: 1, ...(body as object) })
      return { status: 201, json: facts[0] }
    },
  })
  const { result } = renderHook(() => ({ profile: useProfile(), add: useAddFact() }), {
    wrapper: queryWrapper(),
  })
  await waitFor(() => expect(result.current.profile.data?.facts).toEqual([]))

  await act(() => result.current.add.mutateAsync({ kind: 'skill', text: 'Rust' }))

  await waitFor(() => expect(result.current.profile.data?.facts).toHaveLength(1))
  expect(gets(calls, '/profile')).toBe(2) // fetched again after the change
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

it('saving a key updates the settings without refetching them', async () => {
  const calls = fakeApi({
    'GET /settings': { json: { model: null, api_key_set: false, api_key_source: null } },
    'PUT /settings': { json: { model: null, api_key_set: true, api_key_source: 'keychain' } },
  })
  const { result } = renderHook(() => ({ settings: useSettings(), save: useSaveApiKey() }), {
    wrapper: queryWrapper(),
  })
  await waitFor(() => expect(result.current.settings.data?.api_key_set).toBe(false))

  await act(() => result.current.save.mutateAsync('sk-ant-test'))

  await waitFor(() => expect(result.current.settings.data?.api_key_source).toBe('keychain'))
  expect(gets(calls, '/settings')).toBe(1) // the PUT's response went straight into the cache
})
