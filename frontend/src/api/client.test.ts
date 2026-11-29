import { afterEach, describe, expect, it, vi } from 'vitest'

import { fakeApi } from '@/test/fakeApi'

import { api, errorMessage, unwrap } from './client'
import { getToken, setToken, takeTokenFromUrl } from './token'

afterEach(() => {
  setToken(null)
  vi.unstubAllGlobals()
})

describe('the per-launch token', () => {
  it('is read from the URL fragment and removed from the address', () => {
    window.history.replaceState(null, '', '/#token=abc%2D123')
    expect(takeTokenFromUrl()).toBe('abc-123')
    expect(getToken()).toBe('abc-123')
    expect(window.location.hash).toBe('')
  })

  it('is sent with every API call', async () => {
    const calls = fakeApi({ 'GET /profile': { json: { cv: null, facts: [], instructions: '' } } })
    setToken('abc-123')
    unwrap(await api.GET('/profile'))
    expect(calls[0].authorization).toBe('Bearer abc-123')
  })

  it('is left out when there is none (development)', async () => {
    const calls = fakeApi({ 'GET /profile': { json: { cv: null, facts: [], instructions: '' } } })
    unwrap(await api.GET('/profile'))
    expect(calls[0].authorization).toBeNull()
  })
})

describe('error messages', () => {
  it('uses the API detail', () => {
    expect(errorMessage(400, { detail: 'No base CV yet.' })).toBe('No base CV yet.')
  })

  it('joins validation errors', () => {
    expect(errorMessage(422, { detail: [{ msg: 'Field required' }, { msg: 'Too long' }] })).toBe(
      'Field required; Too long',
    )
  })

  it('explains a 401', () => {
    expect(errorMessage(401, { detail: 'Missing or wrong token.' })).toMatch(/open ApplyBot again/)
  })

  it('throws the message from unwrap', async () => {
    fakeApi({ 'GET /profile': { status: 503, json: { detail: 'No keychain.' } } })
    await expect(async () => unwrap(await api.GET('/profile'))).rejects.toThrow('No keychain.')
  })
})
