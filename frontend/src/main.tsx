import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component, lazy, StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Alert, Button, Empty, ErrorState, LinkButton, PageSkeleton, ToastProvider } from './components/ui'
import './index.css'
import { ApiError } from './lib/api'
import { MoneyProvider, PeriodProvider, useSession } from './lib/context'
import { applyUpdate, startPwa, useUpdate } from './lib/pwa'
import { Forgot, Login, Register, Reset, VerifyEmail } from './pages/Auth'
import { Privacy, Terms, TermsGate } from './pages/Legal'
import { Start } from './pages/Start'

startPwa()

const PAGES = [
  ['/', lazy(() => import('./pages/Overview'))], ['/operacoes', lazy(() => import('./pages/Trades'))],
  ['/calendario', lazy(() => import('./pages/Calendar'))], ['/estatisticas', lazy(() => import('./pages/Statistics'))],
  ['/risco', lazy(() => import('./pages/Risk'))], ['/relatorios', lazy(() => import('./pages/Reports'))],
  ['/notificacoes', lazy(() => import('./pages/Notifications'))], ['/conexao', lazy(() => import('./pages/Connection'))],
  ['/configuracoes', lazy(() => import('./pages/Settings'))],
] as const

const client = new QueryClient({
  defaultOptions: { queries: { staleTime: 20_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
})

/** Um erro inesperado numa tela não derruba o aplicativo inteiro sem explicação. */
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError = () => ({ failed: true })
  render() {
    return this.state.failed
      ? <Empty title="Algo deu errado nesta tela" text="Seus dados estão seguros. Recarregue para continuar." action={<Button onClick={() => window.location.reload()}>Recarregar</Button>} />
      : this.props.children
  }
}

function App() {
  const { data: user, isPending, error, refetch } = useSession()
  if (isPending) return <div className="p-6"><PageSkeleton /></div>
  if (error) return <div className="mx-auto max-w-lg p-6"><ErrorState error={error} retry={refetch} /></div>
  const open = [
    <Route key="v" path="/confirmar-email" element={<VerifyEmail />} />, <Route key="r" path="/redefinir-senha" element={<Reset />} />,
    <Route key="t" path="/termos" element={<Terms />} />, <Route key="p" path="/privacidade" element={<Privacy />} />,
    <Route key="c" path="/comecar" element={<Start />} />,
  ]
  if (!user) {
    return (
      <Routes>
        {open}
        <Route path="/entrar" element={<Login />} /><Route path="/cadastro" element={<Register />} />
        <Route path="/recuperar-senha" element={<Forgot />} /><Route path="*" element={<Navigate to="/entrar" replace />} />
      </Routes>
    )
  }
  if (!user.documents.terms.accepted_at) return <Routes>{open}<Route path="*" element={<TermsGate user={user} />} /></Routes>
  return (
    <MoneyProvider><PeriodProvider>
      <Routes>
        {open}
        <Route element={<Layout />}>
          {PAGES.map(([path, Page]) => <Route key={path} path={path} element={<Boundary key={path}><Suspense fallback={<PageSkeleton />}><Page /></Suspense></Boundary>} />)}
          <Route path="/entrar" element={<Navigate to="/" replace />} /><Route path="/cadastro" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Empty title="Página não encontrada" action={<LinkButton to="/">Ir para a visão geral</LinkButton>} />} />
        </Route>
      </Routes>
    </PeriodProvider></MoneyProvider>
  )
}

function UpdateNotice() {
  return useUpdate() && (
    <div className="fixed right-4 bottom-[max(1rem,env(safe-area-inset-bottom))] left-4 z-50 mx-auto max-w-md rounded-lg shadow-2xl">
      <Alert action={<Button variant="primary" onClick={applyUpdate}>Atualizar</Button>}>Há uma versão nova do painel.</Alert>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={client}><ToastProvider><BrowserRouter><Boundary><App /><UpdateNotice /></Boundary></BrowserRouter></ToastProvider></QueryClientProvider></StrictMode>,
)
