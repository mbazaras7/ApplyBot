import { FileDown } from 'lucide-react'
import { useEffect, useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useTailoredPdf } from '@/hooks/runs'

/** The finished CV, shown in the window (WebView2 has a PDF viewer built in). */
export function TailoredPdf({ runId }: { runId: number }) {
  const [url, setUrl] = useState<string | null>(null)
  const load = useTailoredPdf(runId)
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url) // free the PDF's memory when it's no longer shown
  }, [url])

  if (url) return <iframe title="Tailored CV" src={url} className="h-[70vh] w-full rounded-lg border" />
  return (
    <div className="flex flex-col gap-2">
      <Button className="w-fit" disabled={load.isPending} onClick={() => load.mutate(undefined, { onSuccess: (blob) => setUrl(URL.createObjectURL(blob)) })}>
        <FileDown className="size-4" />
        Show the tailored CV
      </Button>
      {load.isError && (
        <Alert variant="destructive">
          <AlertDescription>{load.error.message}</AlertDescription>
        </Alert>
      )}
    </div>
  )
}
