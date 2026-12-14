// Starting a run, following its progress, its review and its result.
// No markup here, so the phone app can use these hooks unchanged.

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query'

import { api, fetchBlob, sendForm, unwrap, type Schemas } from '@/api/client'
import { keys, type Decision, type EditPlan, type RunSummary } from '@/api/keys'

export type RunDetail = Schemas['RunDetail']
export type RunStatus = Schemas['RunStatus']

/** While a run has one of these statuses it's still working, so keep asking. */
export const ACTIVE_STATUSES: RunStatus[] = ['queued', 'running']

/** How often to ask, in milliseconds. */
export const POLL_MS = 1000

/** One request: GET /runs/{id}. Throws an ApiError (with the server's message) on failure. */
export async function fetchRun(runId: number): Promise<RunDetail> {
  return unwrap(await api.GET('/runs/{run_id}', { params: { path: { run_id: runId } } }))
}

export function useRun(runId: number | null, intervalMs: number = POLL_MS): UseQueryResult<RunDetail> {
  return useQuery({
    queryKey: ['run', runId],
    queryFn: () => fetchRun(runId as number),
    enabled: runId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status !== undefined && ACTIVE_STATUSES.includes(status) ? intervalMs : false
    },
  })
}

/** Start tailoring the profile's CV to a job. `form` holds one of job_url, job_file or
 * job_text (see lib/jobForm.ts). */
export function useStartRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (form: FormData) => sendForm<Schemas['RunCreated']>('POST', '/runs', form),
    // A new run belongs in the history straight away.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.runs }),
  })
}

export function useReview(runId: number, enabled: boolean) {
  return useQuery({
    queryKey: keys.review(runId),
    queryFn: async () =>
      unwrap(await api.GET('/runs/{run_id}/review', { params: { path: { run_id: runId } } })),
    enabled,
  })
}

/** Approve, edit or reject. The run is queued again, so its progress is refreshed (and
 * `useRun` starts polling again) and the old review is dropped. */
export function useDecide(runId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (decision: Decision) =>
      unwrap(
        await api.POST('/runs/{run_id}/decision', {
          params: { path: { run_id: runId } },
          body: decision,
        }),
      ),
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: keys.review(runId) })
      await queryClient.invalidateQueries({ queryKey: keys.run(runId) })
    },
  })
}

/** Download the tailored PDF (a Blob). How to show it is up to the screen. */
export function useTailoredPdf(runId: number) {
  return useMutation({ mutationFn: () => fetchBlob(`/runs/${runId}/pdf`) })
}

/**
 * Compile the CV with `plan`'s edits and get the PDF back, without changing the run.
 */
export function usePreview(runId: number): UseMutationResult<Blob, Error, EditPlan> {
  return useMutation(({
    mutationFn: async(plan : EditPlan) =>
      unwrap(
        await api.POST('/runs/{run_id}/preview', {
          params: { path: { run_id: runId}},
          body: plan,
          parseAs: "blob",
        })
      )
  }))
}

/**
 * The history: every run, newest first (GET /runs), as RunSummary rows.
 */
export function useRuns(): UseQueryResult<RunSummary[]> {
  return useQuery({ queryKey: keys.runs, queryFn: async() => unwrap(await api.GET('/runs'))})
}

/** Delete a run (its history row, saved state and run folder); the list refreshes. */
export function useDeleteRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (runId: number) => {
      const result = await api.DELETE('/runs/{run_id}', { params: { path: { run_id: runId } } })
      if (!result.response.ok) unwrap(result) // throws the server's message
    },
    onSuccess: async (_, runId) => {
      queryClient.removeQueries({ queryKey: keys.run(runId) })
      await queryClient.invalidateQueries({ queryKey: keys.runs })
    },
  })
}

/** Save a finished run's PDF, LaTeX and report into a folder; returns the files written. */
export function useExportRun(runId: number) {
  return useMutation({
    mutationFn: async (folder: string) =>
      unwrap(
        await api.POST('/runs/{run_id}/export', {
          params: { path: { run_id: runId } },
          body: { folder },
        }),
      ),
  })
}

/** A finished run's report, as Markdown text; only asked for once the run has one. */
export function useReport(runId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['report', runId],
    queryFn: async () =>
      unwrap(
        await api.GET('/runs/{run_id}/report', {
          params: { path: { run_id: runId } },
          parseAs: 'text',
        }),
      ) as string,
    enabled,
  })
}
