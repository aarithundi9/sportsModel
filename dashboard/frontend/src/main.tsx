import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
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
      { path: 'system', element: <System /> },
    ],
  },
])

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
