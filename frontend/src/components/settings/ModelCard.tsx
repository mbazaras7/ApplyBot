import type { Settings } from '@/api/keys'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { useChooseModel, useModels } from '@/hooks/settings'

export function ModelCard({ settings }: { settings: Settings }) {
  const models = useModels(settings.api_key_set)
  const choose = useChooseModel()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Model</CardTitle>
        <CardDescription>The Claude model ApplyBot uses for tailoring.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {!settings.api_key_set && <p className="text-sm">Save an API key first.</p>}
        {models.isError && (
          <Alert variant="destructive">
            <AlertDescription>{models.error.message}</AlertDescription>
          </Alert>
        )}
        {models.data && (
          <div className="flex flex-col gap-2">
            <Label htmlFor="model">Model</Label>
            <NativeSelect
              id="model"
              value={settings.model ?? ''}
              disabled={choose.isPending}
              onChange={(event) => choose.mutate(event.target.value)}
            >
              {!settings.model && <NativeSelectOption value="">Choose a model</NativeSelectOption>}
              {/* A model set in .env may not be in the list: still show it. */}
              {settings.model && !models.data.some((m) => m.id === settings.model) && (
                <NativeSelectOption value={settings.model}>{settings.model}</NativeSelectOption>
              )}
              {models.data.map((model) => (
                <NativeSelectOption key={model.id} value={model.id}>
                  {model.display_name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        )}
        {choose.isError && (
          <Alert variant="destructive">
            <AlertDescription>{choose.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
