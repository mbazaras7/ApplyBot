// Settings: the API key (never read back, only whether one is set) and the model.
// No markup here, so the phone app can use these hooks unchanged.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import { keys } from '@/api/keys'

export function useSettings() {
  return useQuery({ queryKey: keys.settings, queryFn: async () => unwrap(await api.GET('/settings')) })
}

/** The models the saved key can use; only asked for once a key is set. */
export function useModels(enabled: boolean) {
  return useQuery({
    queryKey: keys.models,
    queryFn: async () => unwrap(await api.GET('/settings/models')),
    enabled,
  })
}

/** Save a new key (the server checks it with Anthropic first). */
export function useSaveApiKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (apiKey: string) =>
      unwrap(await api.PUT('/settings', { body: { api_key: apiKey } })),
    onSuccess: async (updated) => {
      queryClient.setQueryData(keys.settings, updated)
      await queryClient.invalidateQueries({ queryKey: keys.models }) // a new key, new models
    },
  })
}

export function useRemoveApiKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => unwrap(await api.DELETE('/settings/api-key')),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: keys.settings })
      await queryClient.invalidateQueries({ queryKey: keys.models })
    },
  })
}

export function useChooseModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (model: string) => unwrap(await api.PUT('/settings', { body: { model } })),
    onSuccess: (updated) => queryClient.setQueryData(keys.settings, updated),
  })
}
