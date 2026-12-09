import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, queryWrapper } from '@/test/fakeApi'

import { useSetupStep } from './useSetupStep'

const NO_KEY = { model: null, api_key_set: false, api_key_source: null }
const KEY_ONLY = { model: null, api_key_set: true, api_key_source: 'keychain' }
const KEY_AND_MODEL = { model: 'claude-new', api_key_set: true, api_key_source: 'keychain' }
const NO_CV = { cv: null, facts: [], instructions: '' }
const WITH_CV = {
  cv: { id: 1, filename: 'main.tex', created_at: '2026-12-08T10:00:00Z' },
  facts: [],
  instructions: '',
}

afterEach(() => vi.unstubAllGlobals())

function stepWith(settings: object, profile: object) {
  fakeApi({ 'GET /settings': { json: settings }, 'GET /profile': { json: profile } })
  return renderHook(() => useSetupStep(), { wrapper: queryWrapper() })
}

it('is loading until both the settings and the profile have arrived', () => {
  const { result } = stepWith(KEY_AND_MODEL, WITH_CV)
  expect(result.current).toBe('loading') // the first render, before any reply
})

it('asks for the API key first', async () => {
  const { result } = stepWith(NO_KEY, NO_CV)
  await waitFor(() => expect(result.current).toBe('key'))
})

it('then the model', async () => {
  const { result } = stepWith(KEY_ONLY, NO_CV)
  await waitFor(() => expect(result.current).toBe('model'))
})

it('then the CV', async () => {
  const { result } = stepWith(KEY_AND_MODEL, NO_CV)
  await waitFor(() => expect(result.current).toBe('cv'))
})

it('is done when all three are there', async () => {
  const { result } = stepWith(KEY_AND_MODEL, WITH_CV)
  await waitFor(() => expect(result.current).toBe('done'))
})

it('goes in order: a missing key comes first even when the CV is there', async () => {
  const { result } = stepWith(NO_KEY, WITH_CV)
  await waitFor(() => expect(result.current).toBe('key'))
})

it('lets the app open when a request fails, rather than blocking it with a setup banner', async () => {
  fakeApi({
    'GET /settings': { json: NO_KEY },
    'GET /profile': { status: 500, json: { detail: 'Database is busy.' } },
  })
  const { result } = renderHook(() => useSetupStep(), { wrapper: queryWrapper() })
  await waitFor(() => expect(result.current).toBe('done'))
})
