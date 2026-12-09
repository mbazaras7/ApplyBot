import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, renderWithClient } from '@/test/fakeApi'

import App from './App'

const PROFILE = {
  cv: { id: 1, filename: 'main.tex', created_at: '2026-11-24T10:00:00Z' },
  facts: [],
  instructions: '',
}
const RUN = {
  id: 5, status: 'running', step: 'Analysing the fit', error: null, company: null, title: null,
  fit_score: null, created_at: '2026-11-29T10:00:00Z', updated_at: '2026-11-29T10:00:00Z',
  original_pages: null, tailored_pages: null, has_pdf: false, has_report: false,
}

afterEach(() => vi.unstubAllGlobals())

const SETTINGS = { model: 'claude-new', api_key_set: true, api_key_source: 'keychain' }

function serve(profile: unknown = PROFILE, settings: unknown = SETTINGS) {
  return fakeApi({
    'GET /settings': { json: settings },
    'GET /profile': { json: profile },
    'POST /runs': { status: 202, json: { id: 5 } },
    'GET /runs/5': { json: RUN },
  })
}

it('keeps the profile and the new run on separate tabs', async () => {
  serve()
  renderWithClient(<App />)
  const user = userEvent.setup()
  expect(await screen.findByText('Job')).toBeInTheDocument()
  expect(screen.queryByText('Base CV')).not.toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Profile' }))
  expect(await screen.findByText('Base CV')).toBeInTheDocument()
  expect(screen.queryByText('Job')).not.toBeInTheDocument()
})

it('keeps following a run when you switch tabs and come back', async () => {
  serve()
  renderWithClient(<App />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: 'Text' }))
  await user.type(screen.getByLabelText('Job text'), 'Backend engineer')
  await user.click(screen.getByRole('button', { name: 'Tailor' }))
  expect(await screen.findByText('Run 5')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Profile' }))
  await user.click(screen.getByRole('button', { name: 'New run' }))
  expect(await screen.findByText('Run 5')).toBeInTheDocument()
})

it('points to the profile when there is no CV yet', async () => {
  serve({ ...PROFILE, cv: null })
  renderWithClient(<App />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Open profile' }))
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Profile' })).toBeInTheDocument())
  expect(screen.getByRole('button', { name: 'Upload CV (.tex)' })).toBeInTheDocument()
})

it('the banner names the next thing to set up, and opens where it is done', async () => {
  serve(PROFILE, { model: null, api_key_set: false, api_key_source: null })
  renderWithClient(<App />)
  const user = userEvent.setup()
  expect(await screen.findByText('Add your Anthropic API key to start tailoring.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Open settings' }))
  expect(await screen.findByLabelText('API key')).toBeInTheDocument()
  expect(screen.queryByText(/Add your Anthropic API key/)).not.toBeInTheDocument() // not on its own tab
})

it('asks for the model once there is a key', async () => {
  serve(PROFILE, { ...SETTINGS, model: null })
  renderWithClient(<App />)
  expect(await screen.findByText('Choose the model ApplyBot should use.')).toBeInTheDocument()
})

it('asks for the CV on other tabs, but not on New run, which asks itself', async () => {
  serve({ ...PROFILE, cv: null })
  renderWithClient(<App />)
  const user = userEvent.setup()
  expect(await screen.findByText('Upload your base CV in your profile first.')).toBeInTheDocument()
  expect(screen.queryByText('Upload your CV to start tailoring.')).not.toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Help' }))
  expect(await screen.findByText('Upload your CV to start tailoring.')).toBeInTheDocument()
})

it('has no banner once everything is set up', async () => {
  serve()
  renderWithClient(<App />)
  await screen.findByText('Job')
  await waitFor(() => expect(screen.queryByRole('button', { name: /^Open (settings|profile)$/ })).toBeNull())
})

it('opens the help, and its buttons go to the tab they describe', async () => {
  serve()
  renderWithClient(<App />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Help' }))
  expect(screen.getByRole('heading', { name: 'How ApplyBot works' })).toBeInTheDocument()
  expect(screen.getByText(/never invents experience/)).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Open Profile' }))
  expect(await screen.findByText('Base CV')).toBeInTheDocument()
})
