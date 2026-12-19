import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component, lazy, StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Button, Empty, ErrorState, LinkButton, PageSkeleton, ToastProvider } from './components/ui'
import './index.css'
import { ApiError } from './lib/api'
import { MoneyProvider, PeriodProvider, useSession } from './lib/context'
import { Forgot, Login, Register, Reset, VerifyEmail } from './pages/Auth'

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

createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={client}><ToastProvider><BrowserRouter><Boundary><App /></Boundary></BrowserRouter></ToastProvider></QueryClientProvider></StrictMode>,
)
