import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { useSaveInstructions } from '@/hooks/profile'

export function InstructionsCard({ saved }: { saved: string }) {
  const [text, setText] = useState(saved)
  const save = useSaveInstructions()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Your instructions</CardTitle>
        <CardDescription>
          How you'd like edits written. They come after ApplyBot's truthfulness rules and can't
          override them.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Textarea
          aria-label="Instructions"
          placeholder="e.g. Keep a formal tone. Lead with backend work."
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button
          variant="outline"
          className="w-fit"
          disabled={save.isPending || text.trim() === saved}
          onClick={() => save.mutate(text)}
        >
          {save.isSuccess && text.trim() === saved ? 'Saved' : 'Save'}
        </Button>
        {save.isError && (
          <Alert variant="destructive">
            <AlertDescription>{save.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
