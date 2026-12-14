import { FileText, Upload } from 'lucide-react'
import { useRef } from 'react'

import type { Profile } from '@/api/keys'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { useUploadCv } from '@/hooks/profile'

export function CvCard({ profile }: { profile: Profile }) {
  const input = useRef<HTMLInputElement>(null)
  const upload = useUploadCv()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Base CV</CardTitle>
        <CardDescription>Your LaTeX CV, tailored for each job.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {profile.cv ? (
          <div className="flex items-center gap-2 text-sm">
            <FileText className="size-4 text-muted-foreground" />
            <span className="font-medium">{profile.cv.filename}</span>
            <span className="text-muted-foreground">
              added {new Date(profile.cv.created_at).toLocaleDateString()}
            </span>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No CV yet.</p>
        )}
        <input
          ref={input}
          type="file"
          accept=".tex"
          aria-label="CV file"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) upload.mutate(file)
            event.target.value = '' // so choosing the same file again still triggers
          }}
        />
        <Button
          variant="outline"
          className="w-fit"
          disabled={upload.isPending}
          onClick={() => input.current?.click()}
        >
          <Upload className="size-4" />
          {profile.cv ? 'Replace CV' : 'Upload CV (.tex)'}
        </Button>
        {upload.isError && (
          <Alert variant="destructive">
            <AlertDescription>{upload.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
