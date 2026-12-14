import { useProfile } from '@/hooks/profile'
import { CvCard } from '@/components/profile/CvCard'
import { FactsEditor } from '@/components/profile/FactsEditor'
import { InstructionsCard } from '@/components/profile/InstructionsCard'
import { Alert, AlertDescription } from '@/components/ui/alert'

/** What every run starts from: the base CV, facts and instructions (all saved). */
export function Profile() {
  const profile = useProfile()
  if (profile.isPending) return <p className="text-sm text-muted-foreground">Loading…</p>
  if (profile.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{profile.error.message}</AlertDescription>
      </Alert>
    )
  }
  return (
    <div className="flex max-w-6xl flex-col gap-4">
      {/* Side by side on wide windows (lg: 1024 px and up), CV a quarter and instructions
          three quarters; stacked on narrow ones. Grid rows stretch cards to the same height. */}
      <div className="grid gap-4 lg:grid-cols-[1.2fr_2.8fr]">
        <CvCard profile={profile.data} />
        <InstructionsCard saved={profile.data.instructions} />
      </div>
      <FactsEditor facts={profile.data.facts} />
    </div>
  )
}
