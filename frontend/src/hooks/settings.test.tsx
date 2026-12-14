// The data hooks on their own, with no component: how the phone app will use them.

import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useSaveApiKey, useSettings } from './settings'

afterEach(() => vi.unstubAllGlobals())

const gets = (calls: { method: string; path: string }[], path: string) =>
  calls.filter((c) => c.method === 'GET' && c.path === path).length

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
