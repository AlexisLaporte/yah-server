import { QueryClientProvider } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { useLive } from './api/live'
import { queries } from './api/queries'
import './app.css'
import { PLACE } from './lib/place'
import { useInApp } from './lib/in-app'

// Un fichier par page : changer une page ne change que le sien.
const TeamPage = lazy(() => import('./pages/TeamPage').then(it => ({ default: it.TeamPage })))
const RolePage = lazy(() => import('./pages/RolePage').then(it => ({ default: it.RolePage })))
const ConversationPage = lazy(() => import('./pages/ConversationPage').then(it => ({ default: it.ConversationPage })))
const TodoPage = lazy(() => import('./pages/TodoPage').then(it => ({ default: it.TodoPage })))
const GroupsPage = lazy(() => import('./pages/GroupsPage').then(it => ({ default: it.GroupsPage })))
const TasksPage = lazy(() => import('./pages/TasksPage').then(it => ({ default: it.TasksPage })))
const AgentPage = lazy(() => import('./pages/AgentPage').then(it => ({ default: it.AgentPage })))
const NewAgentPage = lazy(() => import('./pages/NewAgentPage').then(it => ({ default: it.NewAgentPage })))
const SettingsPage = lazy(() => import('./pages/SettingsPage').then(it => ({ default: it.SettingsPage })))
const ArchivesPage = lazy(() => import('./pages/ArchivesPage').then(it => ({ default: it.ArchivesPage })))
const AccountPage = lazy(() => import('./pages/AccountPage').then(it => ({ default: it.AccountPage })))
const GuestGroupPage = lazy(() => import('./pages/GuestGroupPage').then(it => ({ default: it.GuestGroupPage })))
const GuestTaskPage = lazy(() => import('./pages/GuestGroupPage').then(it => ({ default: it.GuestTaskPage })))
const ModelsPage = lazy(() => import('./pages/ModelsPage').then(it => ({ default: it.ModelsPage })))
const SearchPage = lazy(() => import('./pages/SearchPage').then(it => ({ default: it.SearchPage })))
const ScreenPage = lazy(() => import('./pages/ScreenPage').then(it => ({ default: it.ScreenPage })))

// « À faire » est ouverte aux membres, et le compte et les pages d'une personne invitée à qui n'a pas d'espace : ni équipe, ni changements en direct.
function App() {
  useInApp()
  return (
    <Suspense>
      <Routes>
        <Route path="/a-faire/:number?" element={<TodoPage />} />
        <Route path="/compte" element={<AccountPage />} />
        <Route path="/groupes/chez" element={<GuestGroupPage />} />
        <Route path="/groupes/tache" element={<GuestTaskPage />} />
        <Route path="*" element={<Team />} />
      </Routes>
    </Suspense>
  )
}

function Team() {
  useLive()
  return (
    <Suspense>
      <Routes>
        <Route path="/equipe" element={<TeamPage />} />
        <Route path="/equipe/:role" element={<RolePage />} />
        <Route path="/equipe/:role/fiche" element={<AgentPage />} />
        <Route path="/groupe/:group/agent" element={<NewAgentPage />} />
        <Route path="/conversation/:role" element={<ConversationPage />} />
        <Route path="/groupe/:group?" element={<GroupsPage />} />
        <Route path="/taches/:number?" element={<TasksPage />} />
        <Route path="/reglages" element={<SettingsPage />} />
        <Route path="/archives" element={<ArchivesPage />} />
        <Route path="/recherche" element={<SearchPage />} />
        <Route path="/modeles" element={<ModelsPage />} />
        <Route path="/ecran/:sid" element={<ScreenPage />} />
      </Routes>
    </Suspense>
  )
}

// Une nouvelle version installée, la page ouverte demande des fichiers qui n'existent plus : elle se recharge, une seule fois.
const RELOADED = 'yah:rechargee'
window.addEventListener('vite:preloadError', event => {
  if (Date.now() - Number(sessionStorage.getItem(RELOADED)) < 30_000) return
  event.preventDefault()
  sessionStorage.setItem(RELOADED, String(Date.now()))
  location.reload()
})

// Il reçoit les notifications ; les réglages y inscrivent l'appareil (yah/static/push.js).
if ('serviceWorker' in navigator) void navigator.serviceWorker.register('/sw.js')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <BrowserRouter basename={PLACE || undefined}><App /></BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
