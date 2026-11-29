// Starting a run, its review and its result. (A run's progress is `useRun`.)
// No markup here, so the phone app can use these hooks unchanged.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, fetchBlob, sendForm, unwrap, type Schemas } from '@/api/client'
import { keys, type Decision } from '@/api/keys'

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
