// What changed in a block, word by word: removed words struck through in red, added words
// in green. The desktop twin of the CLI's `word_diff` (src/applybot/review/diff.py).

import { diffWordsWithSpace } from 'diff'

export function WordDiff({ old, new: text }: { old: string; new: string }) {
  return (
    <p className="text-sm leading-relaxed">
      {diffWordsWithSpace(old, text).map((part, index) =>
        part.removed ? (
          <del key={index} className="text-red-600 dark:text-red-400" aria-label="removed">
            {part.value}
          </del>
        ) : part.added ? (
          <ins
            key={index}
            className="rounded-sm bg-green-500/15 text-green-700 no-underline dark:text-green-400"
            aria-label="added"
          >
            {part.value}
          </ins>
        ) : (
          <span key={index}>{part.value}</span>
        ),
      )}
    </p>
  )
}
