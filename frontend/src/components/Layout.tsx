import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Bell, CalendarDays, ChartNoAxesCombined, FileText, LayoutDashboard, ListOrdered, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Plug, Settings, ShieldAlert, X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { api } from '../lib/api'
import { switchUser, useConnections, useMoney, useUser } from '../lib/context'
import { ago, dateTime, day, num } from '../lib/format'
import type { Connection, Notices } from '../lib/types'
import { InstallButton } from '../pages/Start'
import { Logo } from './Logo'
import { StatusDot } from './shared'
import { Alert, cx, LinkButton, useAction } from './ui'

const NAV = [
  ['/', 'Visão geral', LayoutDashboard], ['/operacoes', 'Operações', ListOrdered], ['/calendario', 'Calendário', CalendarDays],
  ['/estatisticas', 'Estatísticas', ChartNoAxesCombined], ['/risco', 'Gerenciamento de risco', ShieldAlert],
  ['/relatorios', 'Relatórios', FileText], ['/notificacoes', 'Notificações', Bell], ['/conexao', 'Conexões', Plug],
  ['/configuracoes', 'Configurações', Settings],
] as const

/** Situações em que a tela mostra dados parados. */
function stale({ name, mode, status }: Connection) {
  switch (status) {
    case 'offline': return mode === 'web' ? `${name}: a sincronização está atrasada.` : `${name}: o conector está desligado.`
    case 'waiting': return mode === 'web' ? null : `${name}: o conector aguarda seu login.`
    case 'session_expired': return `${name}: o acesso expirou. Conecte de novo.`
    case 'broker_unavailable': return `A ${name} não está respondendo.`
    case 'error': return `${name}: a última sincronização falhou.`
    case 'disconnected': return `${name}: conta desconectada.`
  }
}

export default function Layout() {
  const user = useUser()
  const client = useQueryClient()
  const { run, busy } = useAction()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('menu') === 'fechado')
  const [open, setOpen] = useState(false)
  const conns = useConnections().data?.filter((c) => c.mode || c.currency)
  const synced = conns?.map((c) => c.last_sync_at).join()
  const { fx } = useMoney()
  const { data: notices } = useQuery({ queryKey: ['notices', 'count'], queryFn: () => api.get<Notices>('/notifications?limit=1'), refetchInterval: 30_000 })

  useEffect(() => { setOpen(false); window.scrollTo(0, 0) }, [location.pathname])
  // Chegou sincronização nova: atualiza tudo que depende das operações.
  useEffect(() => {
    if (synced) client.invalidateQueries({ predicate: (q) => q.queryKey[0] === 'data' })
  }, [synced, client])

  const toggle = () => setCollapsed((c) => { localStorage.setItem('menu', c ? 'aberto' : 'fechado'); return !c })
  const logout = () => run('logout', async () => { await api.post('/auth/logout'); switchUser(client, null) })
  const mini = collapsed && !open

  return (
    <div className="flex min-h-dvh">
      {open && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={cx('fixed inset-y-0 left-0 z-40 flex flex-col border-r border-line bg-bg transition-[width,transform,visibility] duration-200 lg:sticky lg:top-0 lg:h-dvh lg:translate-x-0',
        mini ? 'lg:w-16' : 'lg:w-60', 'w-64', open ? 'visible translate-x-0' : 'invisible -translate-x-full lg:visible')}>
        <div className={cx('flex h-14 items-center px-4', mini ? 'lg:justify-center lg:px-0' : 'justify-between')}>
          <Link to="/" aria-label="Início"><Logo compact={mini} /></Link>
          <button type="button" aria-label="Fechar menu" onClick={() => setOpen(false)} className="p-1 text-mute lg:hidden"><X size={18} /></button>
        </div>
        <nav aria-label="Principal" className="flex-1 space-y-0.5 overflow-y-auto px-2 py-2">
          {NAV.map(([to, label, Icon]) => (
            <NavLink key={to} to={to} end={to === '/'} title={mini ? label : undefined} aria-label={label} className={({ isActive }) => cx(
              'relative flex h-9 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors', mini && 'lg:justify-center lg:px-0',
              isActive ? 'bg-card text-ink [&>svg]:text-amber' : 'text-mute hover:bg-card hover:text-ink')}>
              <Icon size={17} strokeWidth={1.75} className="shrink-0" />
              {!mini && <span className="truncate">{label}</span>}
              {to === '/notificacoes' && !!notices?.unread && (
                <span className={cx('tnum rounded-full bg-amber px-1.5 text-[11px] font-medium text-bg', mini ? 'absolute top-0.5 right-2' : 'ml-auto')}>{notices.unread > 99 ? '99+' : notices.unread}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-1 border-t border-line p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
          <InstallButton compact={mini} className={cx('h-9 w-full rounded-lg px-3 hover:bg-card', mini && 'lg:justify-center lg:px-0')} />
          <button type="button" onClick={toggle} aria-label={collapsed ? 'Expandir menu' : 'Recolher menu'} className={cx('hidden h-9 w-full items-center gap-3 rounded-lg px-3 text-[13px] text-mute hover:bg-card hover:text-ink lg:flex', mini && 'lg:justify-center lg:px-0')}>
            {collapsed ? <PanelLeftOpen size={17} strokeWidth={1.75} /> : <PanelLeftClose size={17} strokeWidth={1.75} />}{!mini && 'Recolher'}
          </button>
          <div className={cx('flex items-center gap-2.5 rounded-lg p-2', mini && 'lg:flex-col lg:p-0')}>
            <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-line text-xs font-medium">{user.name.slice(0, 1).toUpperCase()}</span>
            {!mini && <span className="min-w-0 flex-1"><span className="block truncate text-[13px] font-medium">{user.name}</span><span className="block truncate text-xs text-mute">{user.email}</span></span>}
            <button type="button" aria-label="Sair" title="Sair" disabled={busy === 'logout'} onClick={logout} className="rounded-md p-1.5 text-mute hover:bg-card hover:text-ink"><LogOut size={16} /></button>
          </div>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <div className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-bg/90 px-4 backdrop-blur lg:px-6">
          <button type="button" aria-label="Abrir menu" onClick={() => setOpen(true)} className="-ml-1 p-1 text-mute lg:hidden"><Menu size={20} /></button>
          <span className="lg:hidden"><Logo compact /></span>
          {conns && <Link to="/conexao" className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-x-5 gap-y-0.5 text-xs text-mute hover:text-ink">{conns.length ? conns.map((c) => <span key={c.broker} className="flex items-center gap-2"><span className="text-ink">{c.name}</span><StatusDot status={c.status} />{conns.length < 2 && c.currency && <span className="hidden sm:inline">Conta real {c.account} · {c.currency}</span>}</span>) : <StatusDot status="disconnected" />}</Link>}
        </div>
        <main className="mx-auto max-w-[1400px] space-y-3 p-4 lg:p-6">
          {location.pathname !== '/conexao' && conns?.filter(stale).map((c) => (
            <Alert key={c.broker} kind="warn" action={<LinkButton to="/conexao">Ver conexões</LinkButton>}>{stale(c)} {c.last_sync_at ? `Última sincronização ${ago(c.last_sync_at)} (${dateTime(c.last_sync_at, user.timezone)}).` : 'Nenhum dado foi importado ainda.'}</Alert>
          ))}
          {!!fx?.converted.length && <Alert>Suas contas usam moedas diferentes. Os totais estão em {fx.currency}: {fx.converted.map((r) => `1 ${r.from} = ${num(r.rate, 4)} ${r.to}`).join('; ')}, taxa de {day(fx.converted[0].date)} aplicada a todo o histórico. Fonte: {fx.converted[0].source}.</Alert>}
          {fx?.blocked && <Alert kind="warn">Suas contas usam moedas diferentes e a taxa de câmbio está indisponível. Escolha uma corretora no filtro para ver os resultados dela.</Alert>}
          {fx?.rate && <Alert>Valores convertidos para exibição: 1 {fx.rate.from} = {num(fx.rate.rate, 4)} {fx.rate.to}, taxa de {day(fx.rate.date)} aplicada a todo o histórico. Fonte: {fx.rate.source}.</Alert>}
          {fx?.failed && <Alert kind="warn">A taxa de câmbio está indisponível. Os valores aparecem na moeda original da conta.</Alert>}
          <div key={location.pathname} className="animate-in"><Outlet /></div>
        </main>
      </div>
    </div>
  )
}
