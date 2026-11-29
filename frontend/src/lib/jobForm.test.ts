import { describe, expect, it } from 'vitest'

import { jobForm } from './jobForm'

describe('jobForm', () => {
  it('sends only the chosen kind of job', () => {
    const form = jobForm('url', ' https://jobs.example/1 ', null, 'leftover text')
    expect([...form!.keys()]).toEqual(['job_url'])
    expect(form!.get('job_url')).toBe('https://jobs.example/1')
  })

  it('sends a file', () => {
    const file = new File(['%PDF'], 'job.pdf', { type: 'application/pdf' })
    expect(jobForm('file', '', file, '')!.get('job_file')).toBeInstanceOf(File)
  })

  it('sends pasted text', () => {
    expect(jobForm('text', '', null, ' Backend engineer ')!.get('job_text')).toBe('Backend engineer')
  })

  it.each([
    ['url', '  ', null, ''],
    ['file', 'https://x', null, ''],
    ['text', '', null, '   '],
  ] as const)('is incomplete for %s with nothing given', (source, url, file, text) => {
    expect(jobForm(source, url, file, text)).toBeNull()
  })
})
