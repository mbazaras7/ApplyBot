import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { FACT_KINDS, type Fact, type FactKind } from '@/api/keys'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { useAddFact, useDeleteFact, useUpdateFact } from '@/hooks/profile'

const kindLabel = (kind: FactKind) => FACT_KINDS.find((k) => k.value === kind)?.label ?? kind

/** A kind + text form, used both to add a fact and to edit one. */
function FactForm(props: {
  initial?: { kind: FactKind; text: string }
  submitLabel: string
  busy: boolean
  onSubmit: (kind: FactKind, text: string) => void
  onCancel?: () => void
}) {
  const [kind, setKind] = useState<FactKind>(props.initial?.kind ?? 'project')
  const [text, setText] = useState(props.initial?.text ?? '')
  return (
    <form
      className="flex gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        if (text.trim()) props.onSubmit(kind, text.trim())
      }}
    >
      <NativeSelect
        className="w-36 shrink-0"
        aria-label="Kind"
        value={kind}
        onChange={(event) => setKind(event.target.value as FactKind)}
      >
        {FACT_KINDS.map((k) => (
          <NativeSelectOption key={k.value} value={k.value}>
            {k.label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
      <Input
        aria-label="Fact"
        placeholder="e.g. Built a Rust CLI tool for log analysis"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <Button type="submit" disabled={props.busy || !text.trim()}>
        {props.submitLabel === 'Add' && <Plus className="size-4" />}
        {props.submitLabel}
      </Button>
      {props.onCancel && (
        <Button type="button" variant="ghost" onClick={props.onCancel}>
          Cancel
        </Button>
      )}
    </form>
  )
}

export function FactsEditor({ facts }: { facts: Fact[] }) {
  const [editing, setEditing] = useState<number | null>(null)
  const [formKey, setFormKey] = useState(0) // bumped to clear the add form after adding
  const add = useAddFact()
  const update = useUpdateFact()
  const remove = useDeleteFact()
  const error = add.error ?? update.error ?? remove.error

  return (
    <Card>
      <CardHeader>
        <CardTitle>Facts</CardTitle>
        <CardDescription>
          True things about you that aren't on the CV. Edits may use them; nothing else is
          added.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {facts.length === 0 && <p className="text-sm text-muted-foreground">No facts yet.</p>}
        <ul className="flex flex-col gap-2">
          {facts.map((fact) =>
            editing === fact.id ? (
              <li key={fact.id}>
                <FactForm
                  initial={fact}
                  submitLabel="Save"
                  busy={update.isPending}
                  onSubmit={(kind, text) =>
                    // The hook refreshes the profile; closing the edit form is this screen's job.
                    update.mutate({ id: fact.id, kind, text }, { onSuccess: () => setEditing(null) })
                  }
                  onCancel={() => setEditing(null)}
                />
              </li>
            ) : (
              <li key={fact.id} className="flex items-center gap-2 text-sm">
                <Badge variant="secondary">{kindLabel(fact.kind)}</Badge>
                <span className="flex-1">{fact.text}</span>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Edit "${fact.text}"`}
                  onClick={() => setEditing(fact.id)}
                >
                  <Pencil className="size-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete "${fact.text}"`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(fact.id)}
                >
                  <Trash2 className="size-4" />
                </Button>
              </li>
            ),
          )}
        </ul>
        <FactForm
          key={formKey}
          submitLabel="Add"
          busy={add.isPending}
          onSubmit={(kind, text) =>
            add.mutate({ kind, text }, { onSuccess: () => setFormKey((n) => n + 1) })
          }
        />
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
