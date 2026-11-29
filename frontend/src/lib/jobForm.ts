export type Source = 'url' | 'file' | 'text'

/** The form for POST /runs: exactly one way of giving the job. The CV, facts and
 * instructions come from the saved profile. */
export function jobForm(source: Source, url: string, file: File | null, text: string): FormData | null {
  const form = new FormData()
  if (source === 'url' && url.trim()) form.append('job_url', url.trim())
  else if (source === 'file' && file) form.append('job_file', file)
  else if (source === 'text' && text.trim()) form.append('job_text', text.trim())
  else return null
  return form
}
