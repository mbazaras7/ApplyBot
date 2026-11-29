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

function serve(profile: unknown = PROFILE) {
  return fakeApi({
    'GET /settings': { json: { model: 'claude-new', api_key_set: true, api_key_source: 'keychain' } },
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
