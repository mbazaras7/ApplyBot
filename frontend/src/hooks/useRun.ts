import { useQuery, type UseQueryResult } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '@/api/client'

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
