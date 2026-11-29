// The profile: reading it and every change to it. No markup here, so the phone app can use
// these hooks unchanged. Each change updates the cache itself (`setQueryData` when the
// server returns the new profile, otherwise invalidating it); a screen adds its own
// UI follow-ups with `mutate(value, { onSuccess })`.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, sendForm, unwrap } from '@/api/client'
import { keys, type FactKind, type Profile } from '@/api/keys'

export function useProfile() {
  return useQuery({ queryKey: keys.profile, queryFn: async () => unwrap(await api.GET('/profile')) })
}

/** Upload (or replace) the base CV. `file` is what the form sends: a File on the desktop. */
export function useUploadCv() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (file: Blob) => {
      const form = new FormData()
      form.append('cv', file)
      return sendForm<Profile>('PUT', '/profile/cv', form)
    },
    onSuccess: (updated) => queryClient.setQueryData(keys.profile, updated),
  })
}

export function useSaveInstructions() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (instructions: string) =>
      unwrap(await api.PUT('/profile/instructions', { body: { instructions } })),
    onSuccess: (updated) => queryClient.setQueryData(keys.profile, updated),
  })
}

function useRefreshProfile() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: keys.profile })
}

export function useAddFact() {
  const refresh = useRefreshProfile()
  return useMutation({
    mutationFn: async (fact: { kind: FactKind; text: string }) =>
      unwrap(await api.POST('/profile/facts', { body: fact })),
    onSuccess: refresh,
  })
}

export function useUpdateFact() {
  const refresh = useRefreshProfile()
  return useMutation({
    mutationFn: async ({ id, ...fact }: { id: number; kind: FactKind; text: string }) =>
      unwrap(
        await api.PUT('/profile/facts/{fact_id}', { params: { path: { fact_id: id } }, body: fact }),
      ),
    onSuccess: refresh,
  })
}

export function useDeleteFact() {
  const refresh = useRefreshProfile()
  return useMutation({
    mutationFn: async (id: number) => {
      const result = await api.DELETE('/profile/facts/{fact_id}', {
        params: { path: { fact_id: id } },
      })
      if (!result.response.ok) unwrap(result) // throws the server's message
    },
    onSuccess: refresh,
  })
}
