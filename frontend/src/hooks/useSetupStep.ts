// What still has to be set up before a run can start: the API key, then the model, then
// the CV. The setup banner shows the next one. No markup here, so the phone app can use it
// unchanged.

import { useProfile } from '@/hooks/profile'
import { useSettings } from '@/hooks/settings'

export type SetupStep = 'loading' | 'key' | 'model' | 'cv' | 'done'

/**
 * The first setup step that isn't finished yet:
 *
 * - `'loading'` while the settings or the profile are still loading
 * - `'key'`     no API key saved (`settings.api_key_set` is false)
 * - `'model'`   a key, but no model chosen (`settings.model` is null)
 * - `'cv'`      a key and a model, but no CV uploaded (`profile.cv` is null)
 * - `'done'`    all three; or if either request failed (the screens show that error
 *               themselves, so the banner stays out of the way)
 */
export function useSetupStep(): SetupStep {
  const settings = useSettings()
  const profile = useProfile()
  if (settings.isError || profile.isError) return 'done'
  if (!settings.data || !profile.data) return 'loading'
  if (!settings.data.api_key_set) return 'key'
  if (!settings.data.model) return 'model'
  if (!profile.data.cv) return 'cv'
  return 'done'
}
