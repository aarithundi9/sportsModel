import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { QueryClient } from '@tanstack/react-query'
import { PersistQueryClientProvider } from '@tanstack/react-query-persist-client'
import { createSyncStoragePersister } from '@tanstack/query-sync-storage-persister'
import '@fontsource-variable/inter'
import './index.css'
import App from './App'
import Overview from './pages/Overview'
import Paper from './pages/Paper'
import Games from './pages/Games'
import GameDetail from './pages/GameDetail'
import Matchups from './pages/Matchups'
import Research from './pages/Research'
import System from './pages/System'
import Notes from './pages/Notes'

const router = createBrowserRouter([
  {
    path: '/', element: <App />, children: [
      { index: true, element: <Overview /> },
      { path: 'paper', element: <Paper /> },
      { path: 'games', element: <Games /> },
      { path: 'games/:event', element: <GameDetail /> },
      { path: 'matchups', element: <Matchups /> },
      { path: 'research', element: <Research /> },
      { path: 'research/:report', element: <Research /> },
      { path: 'notes', element: <Notes /> },
      { path: 'system', element: <System /> },
    ],
  },
])

// Keep the last data seen on this device and show it at once on the next open (the server can take
// a while to wake up); it is refreshed in the background. Kept up to 7 days.
const WEEK = 7 * 24 * 3600 * 1000
const qc = new QueryClient({ defaultOptions: { queries: { retry: 2, refetchOnWindowFocus: true, gcTime: WEEK, staleTime: 30_000 } } })
const persister = createSyncStoragePersister({ storage: window.localStorage, key: 'sm-cache', throttleTime: 2000 })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <PersistQueryClientProvider client={qc} persistOptions={{ persister, maxAge: WEEK, buster: 'v1' }}>
      <RouterProvider router={router} />
    </PersistQueryClientProvider>
  </StrictMode>,
)
