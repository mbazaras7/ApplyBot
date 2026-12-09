import { useState } from 'react'

import type { Settings } from '@/api/keys'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useRemoveApiKey, useSaveApiKey } from '@/hooks/settings'

const SOURCE_TEXT = {
  keychain: 'A key is saved in your Windows keychain.',
  environment: 'Using the key from the ANTHROPIC_API_KEY environment variable.',
} as const

export function ApiKeyCard({ settings }: { settings: Settings }) {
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
