import { useState } from 'react'

import { useSetupStep, type SetupStep } from '@/hooks/useSetupStep'
import { Sidebar, type Page } from '@/components/Sidebar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Help } from '@/pages/Help'
import { History } from '@/pages/History'
import { NewRun } from '@/pages/NewRun'
import { Profile } from '@/pages/Profile'
import { Settings } from '@/pages/Settings'

const TITLES: Record<Page, string> = {
  new: 'New run',
  profile: 'Profile',
  history: 'History',
  settings: 'Settings',
  help: 'How ApplyBot works',
}

const BANNERS: Record<Exclude<SetupStep, 'loading' | 'done'>, { text: string; page: Page }> = {
  key: { text: 'Add your Anthropic API key to start tailoring.', page: 'settings' },
  model: { text: 'Choose the model ApplyBot should use.', page: 'settings' },
  cv: { text: 'Upload your CV to start tailoring.', page: 'profile' },
}

/** The next thing to set up before a run can start, with a button to where it's done. */
function SetupBanner({ page, onOpen }: { page: Page; onOpen: (page: Page) => void }) {
  const step = useSetupStep()
  if (step === 'loading' || step === 'done') return null
  const banner = BANNERS[step]
  // Not on the tab that fixes it, and New run already asks for a missing CV itself.
  if (page === banner.page || (step === 'cv' && page === 'new')) return null
  return (
    <Alert className="mb-6">
      <AlertDescription className="flex items-center justify-between gap-4">
        {banner.text}
        <Button size="sm" onClick={() => onOpen(banner.page)}>
          Open {TITLES[banner.page].toLowerCase()}
        </Button>
      </AlertDescription>
    </Alert>
  )
}

export default function App() {
  const [page, setPage] = useState<Page>('new')
  // The run being followed. Kept here, above the pages, so it survives switching tabs.
  const [runId, setRunId] = useState<number | null>(null)
  return (
    <div className="flex h-screen bg-background text-foreground">
      <Sidebar page={page} onChange={setPage} />
      <main className="flex-1 overflow-y-auto pt-4 px-8 pb-8">
        <h1 className="mb-4 text-2xl font-semibold">{TITLES[page]}</h1>
        <SetupBanner page={page} onOpen={setPage} />
        {page === 'new' && (
          <NewRun runId={runId} onStarted={setRunId} onOpenProfile={() => setPage('profile')} />
        )}
        {page === 'profile' && <Profile />}
        {page === 'history' && <History />}
        {page === 'settings' && <Settings />}
        {page === 'help' && <Help onOpen={setPage} />}
      </main>
    </div>
  )
}
