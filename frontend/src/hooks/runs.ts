// Starting a run, its review and its result. (A run's progress is `useRun`.)
// No markup here, so the phone app can use these hooks unchanged.

import { useMutation, useQuery, useQueryClient, type UseMutationResult } from '@tanstack/react-query'

import { api, fetchBlob, sendForm, unwrap, type Schemas } from '@/api/client'
import { keys, type Decision, type EditPlan } from '@/api/keys'

/** Start tailoring the profile's CV to a job. `form` holds one of job_url, job_file or
 * job_text (see lib/jobForm.ts). */
export function useStartRun() {
  return useMutation({
    mutationFn: (form: FormData) => sendForm<Schemas['RunCreated']>('POST', '/runs', form),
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
 *
 * The review screen calls `preview.mutate(plan)` when you click "Update preview". It's a
 * mutation (not a query) because it's a POST that only happens when asked.
 *
 * - Request: POST /runs/{run_id}/preview, with `runId` as the path parameter and the plan
 *   as the JSON body: the same shape as `useDecide` above.
 * - Response: the PDF as a Blob. Like `useTailoredPdf`, but through `api.POST`, which
 *   reads responses as JSON unless told otherwise: look up openapi-fetch's `parseAs`.
 * - Errors: `unwrap` turns them into an ApiError with the server's message, and keeps the
 *   body, so the screen can list a 422's problems from `error.body`.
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
