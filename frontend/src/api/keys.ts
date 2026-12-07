// Cache keys and the API's data types, shared by every hook. A key names a piece of server
// data in TanStack Query's cache: hooks that read the same key share one copy, and a change
// "invalidates" the key so everything showing that data refetches.

import type { Schemas } from './client'

export type Profile = Schemas['ProfileView']
export type Fact = Schemas['FactView']
export type FactKind = Schemas['FactKind']
export type Settings = Schemas['SettingsView']
export type ReviewRequest = Schemas['ReviewRequest']
export type Decision = Schemas['ReviewDecision']
export type EditPlan = Schemas['EditPlan']
export type ReviewBlock = Schemas['ReviewBlock']
export type Problem = Schemas['Problem']
export type RunSummary = Schemas['RunSummary']

export const FACT_KINDS: { value: FactKind; label: string }[] = [
  { value: 'experience', label: 'Experience' },
  { value: 'project', label: 'Project' },
  { value: 'skill', label: 'Skill' },
  { value: 'course', label: 'Course' },
  { value: 'other', label: 'Other' },
]

export const keys = {
  profile: ['profile'] as const,
  settings: ['settings'] as const,
  models: ['models'] as const,
  runs: ['runs'] as const, // the history list
  run: (id: number) => ['run', id] as const,
  review: (id: number) => ['review', id] as const,
}
