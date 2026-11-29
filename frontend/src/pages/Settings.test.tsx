import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, renderWithClient } from '@/test/fakeApi'

import { Settings } from './Settings'

const EMPTY = { model: null, api_key_set: false, api_key_source: null }
const SAVED = { model: 'claude-new', api_key_set: true, api_key_source: 'keychain' }
const MODELS = [{ id: 'claude-new', display_name: 'Claude New' }]

afterEach(() => vi.unstubAllGlobals())

it('never shows a key: the field starts empty, and only says where the key is', async () => {
  fakeApi({ 'GET /settings': { json: SAVED }, 'GET /settings/models': { json: MODELS } })
  renderWithClient(<Settings />)
  expect(await screen.findByText('A key is saved in your Windows keychain.')).toBeInTheDocument()
  expect(screen.getByLabelText('API key')).toHaveValue('')
  expect(screen.getByLabelText('API key')).toHaveAttribute('type', 'password')
})

it('saves a key, then offers the models it can use', async () => {
  let saved = false
  const calls = fakeApi({
    'GET /settings': () => ({ json: saved ? { ...SAVED, model: null } : EMPTY }),
    'PUT /settings': () => {
      saved = true
      return { json: { ...SAVED, model: null } }
    },
    'GET /settings/models': { json: MODELS },
  })
  renderWithClient(<Settings />)
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('API key'), 'sk-ant-test')
  await user.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ api_key: 'sk-ant-test' }))
  expect(screen.getByLabelText('API key')).toHaveValue('') // cleared after saving
  expect(await screen.findByRole('option', { name: 'Claude New' })).toBeInTheDocument()
})

it('shows why a key was rejected', async () => {
  fakeApi({
    'GET /settings': { json: EMPTY },
    'PUT /settings': { status: 400, json: { detail: 'Anthropic rejected this API key.' } },
  })
  renderWithClient(<Settings />)
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('API key'), 'sk-wrong')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Anthropic rejected this API key.')).toBeInTheDocument()
})

it('chooses a model', async () => {
  const calls = fakeApi({
    'GET /settings': { json: { ...SAVED, model: null } },
    'GET /settings/models': { json: MODELS },
    'PUT /settings': { json: SAVED },
  })
  renderWithClient(<Settings />)
  const user = userEvent.setup()
  await user.selectOptions(await screen.findByLabelText('Model'), 'claude-new')
  await waitFor(() => expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ model: 'claude-new' }))
})
