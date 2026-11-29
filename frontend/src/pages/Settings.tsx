import { useState } from 'react'

import type { Settings as SettingsData } from '@/api/keys'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import {
  useChooseModel,
  useModels,
  useRemoveApiKey,
  useSaveApiKey,
  useSettings,
} from '@/hooks/settings'

const SOURCE_TEXT = {
  keychain: 'A key is saved in your Windows keychain.',
  environment: 'Using the key from the ANTHROPIC_API_KEY environment variable.',
} as const

function ApiKeyCard({ settings }: { settings: SettingsData }) {
  // The field starts empty and is never filled from the server: the key is never sent back.
  const [key, setKey] = useState('')
  const save = useSaveApiKey()
  const remove = useRemoveApiKey()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Anthropic API key</CardTitle>
        <CardDescription>
          Checked with Anthropic when you save it, then stored in your Windows keychain.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm">
          {settings.api_key_source ? SOURCE_TEXT[settings.api_key_source] : 'No key yet.'}
        </p>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (key.trim()) save.mutate(key.trim(), { onSuccess: () => setKey('') })
          }}
        >
          <Input
            aria-label="API key"
            type="password"
            autoComplete="off"
            placeholder={settings.api_key_set ? 'Enter a new key to replace it' : 'sk-ant-...'}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <Button type="submit" disabled={!key.trim() || save.isPending}>
            {save.isPending ? 'Checking…' : 'Save'}
          </Button>
        </form>
        {settings.api_key_source === 'keychain' && (
          <Button
            variant="outline"
            className="w-fit"
            disabled={remove.isPending}
            onClick={() => remove.mutate()}
          >
            Remove saved key
          </Button>
        )}
        {(save.error ?? remove.error) && (
          <Alert variant="destructive">
            <AlertDescription>{(save.error ?? remove.error)?.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}

function ModelCard({ settings }: { settings: SettingsData }) {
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
