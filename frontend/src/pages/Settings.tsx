import { ApiKeyCard } from '@/components/settings/ApiKeyCard'
import { ModelCard } from '@/components/settings/ModelCard'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { useSettings } from '@/hooks/settings'

export function Settings() {
  const settings = useSettings()
  if (settings.isPending) return <p className="text-sm text-muted-foreground">Loading…</p>
  if (settings.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{settings.error.message}</AlertDescription>
      </Alert>
    )
  }
  return (
    <div className="flex max-w-xl flex-col gap-4">
      <ApiKeyCard settings={settings.data} />
      <ModelCard settings={settings.data} />
    </div>
  )
}
