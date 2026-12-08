import { FolderDown, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useDeleteRun, useExportRun } from '@/hooks/runs'
import { chooseFolder, useHasDesktopBridge } from '@/lib/desktopBridge'

/** Save a finished run's files to a folder you pick, or delete the run (after asking). */
export function RunActions(props: { runId: number; canExport: boolean; onDeleted: () => void }) {
  const hasBridge = useHasDesktopBridge()
  const save = useExportRun(props.runId)
  const remove = useDeleteRun()
  const [confirming, setConfirming] = useState(false)

  const pickAndSave = async () => {
    const folder = await chooseFolder()
    if (folder) save.mutate(folder)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {/* Only the desktop window can open a folder picker. */}
        {props.canExport && hasBridge && (
          <Button variant="outline" disabled={save.isPending} onClick={pickAndSave}>
            <FolderDown className="size-4" />
            Save files…
          </Button>
        )}
        {confirming ? (
          <>
            <span className="text-sm">Delete this run and its files? This can't be undone.</span>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(props.runId, { onSuccess: props.onDeleted })}
            >
              Delete
            </Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>
              Cancel
            </Button>
          </>
        ) : (
          <Button variant="ghost" onClick={() => setConfirming(true)}>
            <Trash2 className="size-4" />
            Delete run
          </Button>
        )}
      </div>
      {save.isSuccess && (
        <p className="text-sm text-muted-foreground">
          Saved {save.data.files.length} file{save.data.files.length === 1 ? '' : 's'}:{' '}
          {save.data.files.map((path) => path.split(/[\\/]/).at(-1)).join(', ')}
        </p>
      )}
      {(save.error ?? remove.error) && (
        <Alert variant="destructive">
          <AlertDescription>{(save.error ?? remove.error)?.message}</AlertDescription>
        </Alert>
      )}
    </div>
  )
}
