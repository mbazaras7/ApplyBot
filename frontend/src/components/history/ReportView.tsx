import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { useReport } from '@/hooks/runs'

// report.md uses headings, lists, quotes and tables: give each the app's look.
const COMPONENTS: Components = {
  h1: (props) => <h2 className="mt-2 text-xl font-semibold" {...props} />,
  h2: (props) => <h3 className="mt-6 text-lg font-semibold" {...props} />,
  h3: (props) => <h4 className="mt-4 font-semibold" {...props} />,
  p: (props) => <p className="my-2 leading-relaxed" {...props} />,
  ul: (props) => <ul className="my-2 list-disc pl-5" {...props} />,
  ol: (props) => <ol className="my-2 list-decimal pl-5" {...props} />,
  blockquote: (props) => (
    <blockquote className="my-3 border-l-4 border-destructive/60 pl-3" {...props} />
  ),
  table: (props) => (
    <div className="my-3 overflow-x-auto">
      <table className="w-full border-collapse text-xs" {...props} />
    </div>
  ),
  th: (props) => <th className="border px-2 py-1 text-left font-semibold" {...props} />,
  td: (props) => <td className="border px-2 py-1 align-top" {...props} />,
  code: (props) => <code className="rounded bg-muted px-1 font-mono text-xs" {...props} />,
}

/** The run's report.md, rendered. (Markdown is plain text, so nothing in it can run.) */
export function ReportView({ runId }: { runId: number }) {
  const report = useReport(runId, true)
  if (report.isPending) return <p className="text-sm text-muted-foreground">Loading the report…</p>
  if (report.isError) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{report.error.message}</AlertDescription>
      </Alert>
    )
  }
  return (
    <article aria-label="Report" className="text-sm">
      <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
        {report.data}
      </Markdown>
    </article>
  )
}
