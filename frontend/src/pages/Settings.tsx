import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, LogOut, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { PageHeader, StatusDot } from '../components/shared'
import { Button, Card, Field, Input, LinkButton, Loadable, Select, Toggle, useAction } from '../components/ui'
import { api } from '../lib/api'
import { useConnections, useMoney, useUser } from '../lib/context'
import { ago, dateTime } from '../lib/format'
import type { Options, SessionRow, User } from '../lib/types'
import { DeleteAccount } from './DeleteAccount'
import { docDay, LegalLinks } from './Legal'

function browser(ua: string) {
  const name = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Navegador'
  const os = /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : /Windows/.test(ua) ? 'Windows' : /Mac OS/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : ''
  return os ? `${name} no ${os}` : name
}

export default function Settings() {
  const user = useUser()
  const client = useQueryClient()
  const { busy, run } = useAction()
  const conns = useConnections().data?.filter((c) => c.mode || c.currency)
  const { currency } = useMoney()
  const options = useQuery({ queryKey: ['options'], queryFn: () => api.get<Options>('/account/options'), staleTime: Infinity })
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api.get<SessionRow[]>('/auth/sessions') })
  const [deleting, setDeleting] = useState(false)
  const password = useRef<HTMLFormElement>(null)

  const save = async (patch: Partial<User>) => {
    const { name, timezone, display_currency, notification_prefs } = { ...user, ...patch }
    client.setQueryData(['me'], await api.put<User>('/account', { name, timezone, display_currency, notification_prefs }))
    client.invalidateQueries({ queryKey: ['data'] })
  }
  return (
    <>
      <PageHeader title="Configurações" />
      <div className="grid items-start grid-cols-1 gap-3 lg:grid-cols-2">
        <Card title="Dados pessoais e exibição">
          <Loadable q={options}>{(o) => (
            <form className="space-y-4" onSubmit={(e) => {
              e.preventDefault()
              const d = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
              run('profile', () => save({ name: d.name, timezone: d.timezone, display_currency: d.display_currency || null }), 'Alterações salvas.')
            }}>
              <Field label="Nome"><Input name="name" defaultValue={user.name} minLength={2} maxLength={80} required autoComplete="name" /></Field>
              <Field label="E-mail" hint="Usado para entrar e recuperar a senha."><Input value={user.email} disabled readOnly /></Field>
              <Field label="Fuso horário" hint="Define onde cada dia começa e termina em todos os cálculos."><Select name="timezone" defaultValue={user.timezone}>{o.timezones.map((t) => <option key={t} value={t}>{t.replaceAll('_', ' ')}</option>)}</Select></Field>
              <Field label="Moeda de exibição" hint="A conversão é só visual e mostra a taxa usada. Com contas em moedas diferentes, os resultados somados usam esta moeda."><Select name="display_currency" defaultValue={user.display_currency ?? ''}><option value="">Moeda original da conta{currency ? ` (${currency})` : ''}</option>{o.currencies.map((c) => <option key={c}>{c}</option>)}</Select></Field>
              <Button type="submit" variant="primary" busy={busy === 'profile'}>Salvar</Button>
            </form>
          )}</Loadable>
        </Card>
        <Card title="Alterar senha">
          <form ref={password} className="space-y-4" onSubmit={async (e) => {
            e.preventDefault()
            const d = Object.fromEntries(new FormData(e.currentTarget))
            if (await run('password', () => api.post('/auth/change-password', d), 'Senha alterada. As outras sessões foram encerradas.')) { password.current?.reset(); sessions.refetch() }
          }}>
            <input type="text" name="username" autoComplete="username" defaultValue={user.email} hidden readOnly />
            <Field label="Senha atual"><Input name="current_password" type="password" autoComplete="current-password" required /></Field>
            <Field label="Nova senha" hint="De 10 a 128 caracteres."><Input name="new_password" type="password" autoComplete="new-password" minLength={10} maxLength={128} required /></Field>
            <Button type="submit" busy={busy === 'password'}>Alterar senha</Button>
          </form>
        </Card>
        <Card title="Notificações">
          <Loadable q={options}>{(o) => <div className="divide-y divide-line">{Object.entries(o.notification_kinds).map(([k, label]) => (
            <Toggle key={k} label={label} checked={user.notification_prefs[k] !== false} onChange={(v) => run('prefs', () => save({ notification_prefs: { ...user.notification_prefs, [k]: v } }))} />
          ))}</div>}</Loadable>
        </Card>
        <div className="space-y-3">
          <Card title="Conexões" action={<LinkButton to="/conexao">Gerenciar</LinkButton>}>
            <ul className="space-y-1 text-[13px] text-mute">{conns?.length ? conns.map((c) => <li key={c.broker} className="flex gap-3"><span className="text-ink">{c.name}</span><StatusDot status={c.status} /></li>) : <li>Nenhuma corretora conectada.</li>}</ul>
          </Card>
          <Card title="Sessões ativas" action={<Button icon={LogOut} busy={busy === 'others'} disabled={(sessions.data?.length ?? 0) < 2} onClick={() => run('others', async () => { await api.post('/auth/logout-others'); await sessions.refetch() }, 'Outras sessões encerradas.')}>Encerrar outras</Button>}>
            <Loadable q={sessions}>{(rows) => (
              <ul className="divide-y divide-line text-[13px]">
                {rows.map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-3 py-2">
                    <span>{browser(s.user_agent)}<span className="block text-xs text-mute">{s.current ? 'Esta sessão' : `Usada ${ago(s.last_seen_at)}`}</span></span>
                    {!s.current && <Button variant="plain" busy={busy === s.id} onClick={() => run(s.id, async () => { await api.delete(`/auth/sessions/${s.id}`); await sessions.refetch() })}>Encerrar</Button>}
                  </li>
                ))}
              </ul>
            )}</Loadable>
          </Card>
          <Card title="Termos e privacidade">
            <p className="text-[13px] text-mute">Você aceitou a versão de {docDay(user.documents.terms.version)}{user.documents.terms.accepted_at && ` em ${dateTime(user.documents.terms.accepted_at, user.timezone)}`}.{user.documents.risk.accepted_at && ` Aviso de risco da corretora aceito em ${dateTime(user.documents.risk.accepted_at, user.timezone)}.`}</p>
            <p className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-[13px] text-mute"><LegalLinks /></p>
          </Card>
          <Card title="Seus dados">
            <div className="flex flex-wrap gap-2">
              <Button icon={Download} busy={busy === 'export'} onClick={() => run('export', () => api.download('/account/export'), 'Arquivo gerado.')}>Exportar dados pessoais</Button>
              <Button icon={Trash2} variant="danger" onClick={() => setDeleting(true)}>Excluir conta</Button>
            </div>
          </Card>
        </div>
      </div>
      {deleting && <DeleteAccount onClose={() => setDeleting(false)} />}
    </>
  )
}
