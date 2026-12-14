// The data hooks on their own, with no component: how the phone app will use them.

import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useAddFact, useProfile } from './profile'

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
