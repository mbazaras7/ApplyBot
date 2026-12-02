import type { ReviewRequest } from '@/api/keys'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Badge } from '@/components/ui/badge'

type Analysis = NonNullable<ReviewRequest['analysis']>
type Finding = Analysis['findings'][number]

const SECTIONS: { kind: Finding['kind']; title: string }[] = [
  { kind: 'strength', title: 'Strengths' },
  { kind: 'rewrite_target', title: 'To reword' },
  { kind: 'gap', title: 'Gaps' },
]

/** The fit score with a one-line overview; the reasoning and each group of requirements
 * open on click, so a long analysis doesn't push the CV off the screen. */
export function FitSummary({ analysis }: { analysis: Analysis }) {
  const groups = SECTIONS.map((section) => ({
    ...section,
    findings: analysis.findings.filter((finding) => finding.kind === section.kind),
  }))

  return (
    <section aria-label="Fit" className="rounded-lg border px-4">
      <div className="flex flex-wrap items-center gap-3 py-3">
        <div className="text-lg font-semibold">Fit {analysis.fit_score}/100</div>
        {groups.map((group) => (
          <Badge key={group.kind} variant="secondary">
            {group.findings.length} {group.title.toLowerCase()}
          </Badge>
        ))}
      </div>

      {/* type="multiple": open as many sections as you like; all start closed. */}
      <Accordion type="multiple" className="border-t">
        <AccordionItem value="reasoning">
          <AccordionTrigger>Reasoning</AccordionTrigger>
          <AccordionContent>
            <p className="text-sm leading-relaxed">{analysis.fit_reasoning}</p>
          </AccordionContent>
        </AccordionItem>
        {groups.map(({ kind, title, findings }) => (
          <AccordionItem key={kind} value={kind}>
            <AccordionTrigger>
              <span>
                {title} <span className="text-muted-foreground">({findings.length})</span>
              </span>
            </AccordionTrigger>
            <AccordionContent>
              {findings.length === 0 ? (
                <p className="text-sm text-muted-foreground">None</p>
              ) : (
                <ul className="flex flex-col gap-1.5 text-sm" aria-label={title}>
                  {findings.map((finding) => (
                    <li key={finding.requirement}>
                      <span className="font-medium">{finding.requirement}</span>
                      {finding.note && (
                        <span className="text-muted-foreground">: {finding.note}</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </AccordionContent>
          </AccordionItem>
        ))}
      </Accordion>
    </section>
  )
}
