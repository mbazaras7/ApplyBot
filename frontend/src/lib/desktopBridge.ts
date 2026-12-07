// The desktop window's bridge to Python (pywebview's js_api): things a web page can't do,
// like a native folder picker. It only exists inside the window `applybot app` opens; in
// a normal browser (`npm run dev`) or on the phone there's none, so callers check first.

import { useEffect, useState } from 'react'

interface Bridge {
  choose_folder: () => Promise<string | null>
}

declare global {
  interface Window {
    pywebview?: { api?: Partial<Bridge> }
  }
}

function bridge(): Bridge | null {
  const api = window.pywebview?.api
  return api?.choose_folder ? (api as Bridge) : null
}

/** Whether the bridge is there. pywebview adds it shortly after the page loads and then
 * fires `pywebviewready`, so this re-checks then. */
export function useHasDesktopBridge(): boolean {
  const [ready, setReady] = useState(() => bridge() !== null)
  useEffect(() => {
    const check = () => setReady(bridge() !== null)
    window.addEventListener('pywebviewready', check)
    return () => window.removeEventListener('pywebviewready', check)
  }, [])
  return ready
}

/** Windows' folder picker: the chosen folder, or null if cancelled or unavailable. */
export async function chooseFolder(): Promise<string | null> {
  return (await bridge()?.choose_folder()) ?? null
}
