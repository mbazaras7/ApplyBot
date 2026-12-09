import { CircleHelp, FilePlus2, History, Settings, UserRound } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

export type Page = 'new' | 'profile' | 'history' | 'settings' | 'help'

function Item(props: {
  icon: ReactNode
  label: string
  active?: boolean
  disabled?: boolean
  hint?: string
  onClick?: () => void
}) {
  return (
    <button
      type="button"
      onClick={props.onClick}
      disabled={props.disabled}
      title={props.hint}
      aria-current={props.active ? 'page' : undefined}
      className={cn(
        'flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm',
        props.active ? 'bg-accent font-medium text-accent-foreground' : 'hover:bg-accent/60',
        props.disabled && 'cursor-not-allowed opacity-50 hover:bg-transparent',
      )}
    >
      {props.icon}
      {props.label}
    </button>
  )
}

export function Sidebar({ page, onChange }: { page: Page; onChange: (page: Page) => void }) {
  return (
    <nav className="flex w-52 shrink-0 flex-col gap-1 border-r bg-muted/30 p-3">
      <div className="mb-4 px-3 pt-1 text-lg font-semibold">ApplyBot</div>
      <Item
        icon={<FilePlus2 className="size-4" />}
        label="New run"
        active={page === 'new'}
        onClick={() => onChange('new')}
      />
      <Item
        icon={<UserRound className="size-4" />}
        label="Profile"
        active={page === 'profile'}
        onClick={() => onChange('profile')}
      />
      <Item
        icon={<History className="size-4" />}
        label="History"
        active={page === 'history'}
        onClick={() => onChange('history')}
      />
      <Item
        icon={<Settings className="size-4" />}
        label="Settings"
        active={page === 'settings'}
        onClick={() => onChange('settings')}
      />
      <div className="mt-auto">
        <Item
          icon={<CircleHelp className="size-4" />}
          label="Help"
          active={page === 'help'}
          onClick={() => onChange('help')}
        />
      </div>
    </nav>
  )
}
