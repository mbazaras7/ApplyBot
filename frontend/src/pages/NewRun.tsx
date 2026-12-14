import { useProfile } from '@/hooks/profile'
import { JobInput } from '@/components/run/JobInput'
import { RunPanel } from '@/components/run/RunPanel'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'

/** Give a job, then follow the run and review it, using the saved profile.
 *
 * The current run's id lives in App, not here, so switching tabs doesn't lose it. */
export function NewRun(props: {
  runId: number | null
  onStarted: (runId: number) => void
  onOpenProfile: () => void
}) {
  const profile = useProfile()
  const hasCv = Boolean(profile.data?.cv)

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      {profile.isSuccess && !hasCv && (
        <Alert>
          <AlertDescription className="flex items-center justify-between gap-4">
            Upload your base CV in your profile first.
            <Button size="sm" variant="outline" onClick={props.onOpenProfile}>
              Open profile
            </Button>
          </AlertDescription>
        </Alert>
      )}
      <JobInput canStart={hasCv} onStarted={props.onStarted} />
      {props.runId !== null && <RunPanel key={props.runId} runId={props.runId} />}
    </div>
  )
}
