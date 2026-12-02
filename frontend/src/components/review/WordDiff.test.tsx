import { render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'

import { WordDiff } from './WordDiff'

it('marks removed and added words, and keeps the rest', () => {
  render(<WordDiff old="Built an ingestion service" new="Built a Python ingestion service" />)
  expect(screen.getAllByLabelText('removed').map((el) => el.textContent)).toEqual(['an'])
  expect(screen.getAllByLabelText('added').map((el) => el.textContent).join('')).toContain('Python')
  expect(screen.getByText(/ingestion service/)).toBeInTheDocument()
})

it('shows nothing removed or added when the text is the same', () => {
  render(<WordDiff old="Same text" new="Same text" />)
  expect(screen.queryByLabelText('removed')).toBeNull()
  expect(screen.queryByLabelText('added')).toBeNull()
})
