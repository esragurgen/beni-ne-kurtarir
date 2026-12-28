import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { wakeUp } from './api/client'
import App from './App'
import './index.css'
import { isRestrictedRegion } from './region'

if (!isRestrictedRegion()) void wakeUp()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
