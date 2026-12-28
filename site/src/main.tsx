import { QueryClientProvider } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { useLive } from './api/live'
import { queries } from './api/queries'
import './app.css'

// Un fichier par page : changer une page ne change que le sien.
const TeamPage = lazy(() => import('./pages/TeamPage').then(it => ({ default: it.TeamPage })))
const RolePage = lazy(() => import('./pages/RolePage').then(it => ({ default: it.RolePage })))
const ConversationPage = lazy(() => import('./pages/ConversationPage').then(it => ({ default: it.ConversationPage })))
const TodoPage = lazy(() => import('./pages/TodoPage').then(it => ({ default: it.TodoPage })))
const ScreenPage = lazy(() => import('./pages/ScreenPage').then(it => ({ default: it.ScreenPage })))

// « À faire » est ouverte aux membres, qui n'ont ni l'équipe ni ses changements en direct.
const App = () => <Suspense><Routes><Route path="/a-faire" element={<TodoPage />} /><Route path="*" element={<Team />} /></Routes></Suspense>

function Team() {
  useLive()
  return (
    <Suspense>
      <Routes>
        <Route path="/equipe" element={<TeamPage />} />
        <Route path="/equipe/:role" element={<RolePage />} />
        <Route path="/conversation/:role" element={<ConversationPage />} />
        <Route path="/ecran/:sid" element={<ScreenPage />} />
      </Routes>
    </Suspense>
  )
}

// Il reçoit les notifications ; la boîte y inscrit l'appareil (yah/static/push.js).
if ('serviceWorker' in navigator) void navigator.serviceWorker.register('/sw.js')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <BrowserRouter><App /></BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
