import { useState } from 'react'

import { useSettings } from '@/hooks/settings'
import { Sidebar, type Page } from '@/components/Sidebar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { History } from '@/pages/History'
import { NewRun } from '@/pages/NewRun'
import { Profile } from '@/pages/Profile'
import { Settings } from '@/pages/Settings'

const TITLES: Record<Page, string> = {
  new: 'New run',
  profile: 'Profile',
  history: 'History',
  settings: 'Settings',
}

/** Shown until there's an API key and a model, since nothing can run without them. */
function SetupBanner({ onOpenSettings }: { onOpenSettings: () => void }) {
  const settings = useSettings()
  if (!settings.data || (settings.data.api_key_set && settings.data.model)) return null
  return (
    <Alert className="mb-6">
      <AlertDescription className="flex items-center justify-between gap-4">
        Add your Anthropic API key and choose a model to start tailoring.
        <Button size="sm" onClick={onOpenSettings}>
          Open settings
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
        {page !== 'settings' && <SetupBanner onOpenSettings={() => setPage('settings')} />}
        {page === 'new' && (
          <NewRun runId={runId} onStarted={setRunId} onOpenProfile={() => setPage('profile')} />
        )}
        {page === 'profile' && <Profile />}
        {page === 'history' && <History />}
        {page === 'settings' && <Settings />}
      </main>
    </div>
  )
}
