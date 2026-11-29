// The per-launch token. `applybot app` opens the window at `.../#token=<token>`; the
// part after `#` never reaches the server, so it's a safe way to hand the page a secret.
// We keep it in memory only and remove it from the address bar.

let token: string | null = null

/** Read the token from the URL fragment (once, at startup) and clear it from the URL. */
export function takeTokenFromUrl(location: Location = window.location): string | null {
  const match = location.hash.match(/token=([^&]+)/)
  if (match) {
    token = decodeURIComponent(match[1])
    window.history.replaceState(null, '', location.pathname + location.search)
  }
  return token
}

export function getToken(): string | null {
  return token
}

/** For tests. */
export function setToken(value: string | null): void {
  token = value
}
