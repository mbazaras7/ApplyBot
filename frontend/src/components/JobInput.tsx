import { Sparkles } from 'lucide-react'
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { useStartRun } from '@/hooks/runs'
import { jobForm, type Source } from '@/lib/jobForm'

export function JobInput(props: { canStart: boolean; onStarted: (runId: number) => void }) {
  const [source, setSource] = useState<Source>('url')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState('')
  const form = jobForm(source, url, file, text)
  const start = useStartRun()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Job</CardTitle>
        <CardDescription>A link to the posting, a saved PDF or HTML file, or its text.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Tabs value={source} onValueChange={(value) => setSource(value as Source)}>
          <TabsList>
            <TabsTrigger value="url">Link</TabsTrigger>
            <TabsTrigger value="file">File</TabsTrigger>
            <TabsTrigger value="text">Text</TabsTrigger>
          </TabsList>
          <TabsContent value="url">
            <Input
              aria-label="Job link"
              placeholder="https://..."
              value={url}
              onChange={(event) => setUrl(event.target.value)}
            />
          </TabsContent>
          <TabsContent value="file">
            <Input
              aria-label="Job file"
              type="file"
              accept=".pdf,.html,.htm,.txt"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </TabsContent>
          <TabsContent value="text">
            <Textarea
              aria-label="Job text"
              placeholder="Paste the job description"
              className="min-h-40"
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </TabsContent>
        </Tabs>
        <Button
          className="w-fit"
          disabled={!props.canStart || form === null || start.isPending}
          onClick={() =>
            form && start.mutate(form, { onSuccess: (created) => props.onStarted(created.id) })
          }
        >
          <Sparkles className="size-4" />
          Tailor
        </Button>
        {start.isError && (
          <Alert variant="destructive">
            <AlertDescription>{start.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
