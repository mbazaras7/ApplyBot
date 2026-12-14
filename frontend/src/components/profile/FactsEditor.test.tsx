import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import { fakeApi, renderWithClient } from '@/test/fakeApi'

import { FactsEditor } from './FactsEditor'

const RUST = { id: 1, kind: 'project' as const, text: 'Rust CLI tool', position: 1 }
const PROFILE = { cv: null, facts: [RUST], instructions: '' }

afterEach(() => vi.unstubAllGlobals())

it('lists facts with their kind', () => {
  renderWithClient(<FactsEditor facts={[RUST]} />)
  expect(screen.getByText('Rust CLI tool')).toBeInTheDocument()
  expect(within(screen.getByRole('list')).getByText('Project')).toBeInTheDocument()
})

it('adds a fact, then refreshes the profile', async () => {
  const calls = fakeApi({
    'POST /profile/facts': { status: 201, json: { id: 2, kind: 'course', text: 'Compilers', position: 2 } },
    'GET /profile': { json: PROFILE },
  })
  renderWithClient(<FactsEditor facts={[RUST]} />)
  const user = userEvent.setup()

  await user.selectOptions(screen.getByLabelText('Kind'), 'course')
  await user.type(screen.getByLabelText('Fact'), '  Compilers ')
  await user.click(screen.getByRole('button', { name: 'Add' }))

  await waitFor(() => expect(calls.map((c) => `${c.method} ${c.path}`)).toContain('POST /profile/facts'))
  expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ kind: 'course', text: 'Compilers' })
  await waitFor(() => expect(screen.getByLabelText('Fact')).toHaveValue('')) // form cleared
})

it('edits and deletes a fact', async () => {
  const calls = fakeApi({
    'PUT /profile/facts/1': { json: { ...RUST, text: 'Rust CLI' } },
    'DELETE /profile/facts/1': { status: 204 },
    'GET /profile': { json: PROFILE },
  })
  renderWithClient(<FactsEditor facts={[RUST]} />)
  const user = userEvent.setup()

  await user.click(screen.getByRole('button', { name: 'Edit "Rust CLI tool"' }))
  const [editText] = screen.getAllByLabelText('Fact')
  await user.clear(editText)
  await user.type(editText, 'Rust CLI')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() =>
    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ kind: 'project', text: 'Rust CLI' }),
  )

  await user.click(screen.getByRole('button', { name: 'Delete "Rust CLI tool"' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/profile/facts/1')).toBe(true))
})

it('shows an API error', async () => {
  fakeApi({ 'POST /profile/facts': { status: 422, json: { detail: [{ msg: 'Text too long' }] } } })
  renderWithClient(<FactsEditor facts={[]} />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Fact'), 'x')
  await user.click(screen.getByRole('button', { name: 'Add' }))
  expect(await screen.findByText('Text too long')).toBeInTheDocument()
})
