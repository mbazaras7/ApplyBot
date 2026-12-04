// A review as the API sends it, for tests: a summary and two Acme bullets, one changed by
// the model.

import type { ReviewRequest } from '@/api/keys'

export const SUGGESTED = 'Built a Python ingestion service for 2M events per day.'

export const REVIEW: ReviewRequest = {
  plan: { edits: [{ block_id: 'exp.acme.1', new_text: SUGGESTED, rationale: 'Mirrors Python.' }] },
  entries: [
    {
      block_id: 'exp.acme.1',
      where: 'Experience > Acme Corp',
      old: 'Built an ingestion service for 2M events per day.',
      new: SUGGESTED,
      rationale: 'Mirrors Python.',
      problems: [
        { block_id: 'exp.acme.1', rule: 'length', message: 'Grew by 12%', severity: 'warning' },
      ],
    },
  ],
  plan_problems: [],
  dropped: [
    {
      edit: {
        block_id: 'exp.acme.2',
        new_text: 'Wrote Kubernetes integration tests.',
        rationale: 'Mirrors the Kubernetes requirement.',
      },
      reasons: ['new skill not in your CV: Kubernetes'],
    },
  ],
  low_fit: false,
  attempts: 1,
  can_approve: true,
  analysis: {
    fit_score: 72,
    fit_reasoning: 'Strong Python, no Kubernetes.',
    findings: [
      { requirement: 'Python', kind: 'strength', evidence: ['exp.acme.1'], note: 'Several projects' },
      { requirement: 'REST APIs', kind: 'rewrite_target', evidence: [], note: 'Implied, not named' },
      { requirement: 'Kubernetes', kind: 'gap', evidence: [], note: 'Not in the CV' },
    ],
  },
  blocks: [
    { block_id: 'summary.1', where: 'Summary', kind: 'summary', text: 'Recent CS graduate.' },
    {
      block_id: 'exp.acme.1',
      where: 'Experience > Acme Corp',
      kind: 'item',
      text: 'Built an ingestion service for 2M events per day.',
    },
    {
      block_id: 'exp.acme.2',
      where: 'Experience > Acme Corp',
      kind: 'item',
      text: 'Wrote integration tests.',
    },
  ],
}
