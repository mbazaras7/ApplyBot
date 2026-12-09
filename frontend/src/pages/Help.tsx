import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { Page } from '@/components/Sidebar'

// The help text: a quick overview of what to do where (the README has the details). Each
// step has its tab's name, a line or two, and the tab its Open button goes to.
const STEPS: { title: string; text: string; page: Page }[] = [
  {
    title: 'Settings',
    text: 'Add your Anthropic API key and choose a model.',
    page: 'settings',
  },
  {
    title: 'Profile',
    text:
      'Upload your CV (.tex). Optionally add facts that aren’t on it, and instructions for how ' +
      'edits should be written.',
    page: 'profile',
  },
  {
    title: 'New run',
    text: 'Give a job (link, file or text) and press Tailor. Review each edit, then Approve.',
    page: 'new',
  },
  {
    title: 'History',
    text: 'Every run: open its CV and report, save the files, or finish a review.',
    page: 'history',
  },
]

/** A quick overview: what ApplyBot does, and what to do in each tab. */
export function Help({ onOpen }: { onOpen: (page: Page) => void }) {
  return (
    <div className="flex max-w-2xl flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        ApplyBot rewords your CV for one job at a time. It never invents experience, and nothing
        is final until you approve it.
      </p>
      {STEPS.map(({ title, text, page }, index) => (
        <Card key={title} size="sm">
          <CardHeader className="flex flex-row items-center justify-between gap-4">
            <CardTitle>
              {index + 1}. {title}
            </CardTitle>
            <Button
              size="sm"
              variant="outline"
              aria-label={`Open ${title}`}
              onClick={() => onOpen(page)}
            >
              Open
            </Button>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">{text}</CardContent>
        </Card>
      ))}
    </div>
  )
}
