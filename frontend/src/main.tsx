import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { takeTokenFromUrl } from '@/api/token'
import { followSystemTheme } from '@/theme'

import App from './App.tsx'
import './index.css'

takeTokenFromUrl()
followSystemTheme()

// One cache for all server data. Failed requests aren't retried: the API is on this
// computer, so a failure is a real error to show, not a flaky network.
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
