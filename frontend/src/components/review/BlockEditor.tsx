import { Pencil, RotateCcw, Sparkles } from 'lucide-react'
import { useState } from 'react'

import type { Problem, ReviewBlock } from '@/api/keys'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'

import { WordDiff } from './WordDiff'

/** One editable block: its text (with a word diff when changed), and edit / revert /
 * use-suggestion controls. The text itself lives in the parent's drafts. */
export function BlockEditor(props: {
  block: ReviewBlock
  text: string
  suggestion?: { new: string; rationale: string }
  problems: Problem[]
  onChange: (text: string) => void
}) {
  const { block, text, suggestion } = props
  const [editing, setEditing] = useState(false)
  const changed = text !== block.text
  const label = block.kind === 'summary' ? 'Summary' : block.kind === 'skills_line' ? 'Skills' : 'Bullet'

  return (
    <article
      aria-label={`${label} ${block.block_id}`}
      className={cn('rounded-lg border p-3', changed && 'border-green-500/50 bg-green-500/5')}
    >
      <div className="mb-2 flex items-center gap-2">
        <span className="text-xs text-muted-foreground">{label}</span>
        {changed && <Badge variant="secondary">Changed</Badge>}
        <div className="ml-auto flex gap-1">
          {suggestion && text !== suggestion.new && (
            <Button size="sm" variant="ghost" onClick={() => props.onChange(suggestion.new)}>
              <Sparkles className="size-4" />
              Use suggestion
            </Button>
          )}
          {changed && (
            <Button size="sm" variant="ghost" onClick={() => props.onChange(block.text)}>
              <RotateCcw className="size-4" />
              Revert
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => setEditing((open) => !open)}>
            <Pencil className="size-4" />
            {editing ? 'Done' : 'Edit'}
          </Button>
        </div>
      </div>

      {editing ? (
        <Textarea
          aria-label={`Text of ${block.block_id}`}
          className="min-h-24 font-mono text-xs"
          value={text}
          onChange={(event) => props.onChange(event.target.value)}
        />
      ) : changed ? (
        <WordDiff old={block.text} new={text} />
      ) : (
        <p className="text-sm leading-relaxed">{text}</p>
      )}

      {suggestion && text === suggestion.new && (
        <p className="mt-2 text-xs text-muted-foreground">Why: {suggestion.rationale}</p>
      )}
      {props.problems.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {props.problems.map((problem) => (
            <Badge
              key={problem.rule + problem.message}
              variant={problem.severity === 'error' ? 'destructive' : 'outline'}
            >
              {problem.message}
            </Badge>
          ))}
        </div>
      )}
    </article>
  )
}
