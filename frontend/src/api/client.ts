// The typed API client. `schema.d.ts` is generated from the backend's OpenAPI description
// (`npm run gen:api`), so every path, request body and response here is type-checked
// against the Python models: change a model, regenerate, and TypeScript shows what broke.

import createClient, { type Middleware } from 'openapi-fetch'

import type { components, paths } from './schema'
import { getToken } from './token'

export type Schemas = components['schemas']

// In the desktop app the page and the API share an origin. `npm run dev` serves the page
// from Vite (localhost:5173) while the API runs separately (`uv run applybot serve`).
export const API_URL = import.meta.env.DEV
  ? (import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8765')
  : ''

/** Adds `Authorization: Bearer <token>` when the app was given a token. */
const auth: Middleware = {
  onRequest({ request }) {
    const token = getToken()
    if (token) request.headers.set('Authorization', `Bearer ${token}`)
    return request
  },
}

export const api = createClient<paths>({
  baseUrl: API_URL,
  // Looked up on each call (not captured once), so tests can replace `fetch`.
  fetch: (request) => globalThis.fetch(request),
})
api.use(auth)

export class ApiError extends Error {
  readonly status: number
  /** The parsed error response, for errors that carry more than a message (e.g. the
   * preview's list of problems). */
  readonly body: unknown

  constructor(status: number, message: string, body?: unknown) {
    super(message)
    this.status = status
    this.body = body
  }
}

/** The message from an error response: `{"detail": "..."}`, or FastAPI's 422 list. */
export function errorMessage(status: number, body: unknown): string {
  if (status === 401) return 'ApplyBot was restarted or opened elsewhere: close this window and open ApplyBot again.'
  const detail = (body as { detail?: unknown } | undefined)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item: { msg?: string }) => item.msg ?? 'Invalid input').join('; ')
  }
  return `Request failed (${status}).`
}

/** The data of an openapi-fetch result, or an ApiError with the server's message. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    const { status } = result.response
    throw new ApiError(status, errorMessage(status, result.error), result.error)
  }
  return result.data as T
}

/** Send a form with files (multipart). openapi-fetch is built for JSON, so this one call
 * uses fetch directly, with the same base URL and token. */
export async function sendForm<T>(method: 'POST' | 'PUT', path: string, form: FormData): Promise<T> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await globalThis.fetch(`${API_URL}${path}`, { method, body: form, headers })
  const body: unknown = await response.json().catch(() => undefined)
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, body), body)
  return body as T
}

/** Download a file the API returns (e.g. the tailored PDF) as a Blob. */
export async function fetchBlob(path: string): Promise<Blob> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await globalThis.fetch(`${API_URL}${path}`, { headers })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => undefined)
    throw new ApiError(response.status, errorMessage(response.status, body), body)
  }
  return response.blob()
}
