// Test helpers: a fake ApplyBot API (no backend needed) and rendering with a query cache.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement, ReactNode } from 'react'
import { vi } from 'vitest'

type Reply = { status?: number; json?: unknown; bytes?: string; type?: string }
type Route = Reply | ((body: unknown) => Reply)

export interface Call {
  method: string
  path: string
  body: unknown
  authorization: string | null
}

/** Answer requests by "METHOD /path" (e.g. "GET /profile"), recording every call. */
export function fakeApi(routes: Record<string, Route>) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: Request | string, init?: RequestInit) => {
      const request = typeof input === 'string' ? new Request(input, init) : input
      const path = new URL(request.url).pathname
      const isJson = request.headers.get('content-type')?.includes('json')
      const body = isJson ? await request.json() : init?.body
      calls.push({ method: request.method, path, body, authorization: request.headers.get('authorization') })
      const route = routes[`${request.method} ${path}`]
      if (route === undefined) return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
      const reply = typeof route === 'function' ? route(body) : route
      const status = reply.status ?? 200
      if (reply.bytes !== undefined) {
        return new Response(reply.bytes, { status, headers: { 'Content-Type': reply.type ?? '' } })
      }
      return new Response(status === 204 ? null : JSON.stringify(reply.json ?? null), {
        status,
        headers: { 'Content-Type': 'application/json' },
      })
    }),
  )
  return calls
}

export function renderWithClient(ui: ReactElement) {
  return render(ui, { wrapper: queryWrapper() })
}

/** A fresh query cache to render components or hooks in (`renderHook(..., { wrapper })`). */
export function queryWrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  )
}
