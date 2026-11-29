// Follow Windows' light/dark setting. shadcn/ui's dark styles apply under a `.dark` class
// on <html>, so toggle it from the system preference, now and whenever it changes.

export function followSystemTheme(): void {
  const query = window.matchMedia('(prefers-color-scheme: dark)')
  const apply = () => document.documentElement.classList.toggle('dark', query.matches)
  apply()
  query.addEventListener('change', apply)
}
