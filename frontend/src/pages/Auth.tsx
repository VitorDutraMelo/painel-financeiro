import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { Alert, Button, Field, Input } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { switchUser } from '../lib/context'
import type { User } from '../lib/types'
import { Consent, LegalLinks, TERMS_VERSION } from './Legal'
import { InstallButton } from './Start'

type Msg = { kind: 'error' | 'ok' | 'info'; text: string } | null

function Shell({ title, text, children, footer }: { title: string; text?: string; children?: ReactNode; footer?: ReactNode }) {
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="w-full max-w-sm animate-in">
        <div className="mb-8 flex justify-center"><Logo /></div>
        <div className="rounded-xl border border-line bg-card p-6">
          <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
          {text && <p className="mt-1 text-[13px] text-mute">{text}</p>}
          <div className="mt-5 space-y-4">{children}</div>
        </div>
        {footer && <div className="mt-5 text-center text-[13px] text-mute">{footer}</div>}
        <p className="mt-8 text-center text-xs text-mute/80">Ferramenta independente de acompanhamento, sem vínculo com a IQ Option. Não executa operações nem movimenta dinheiro.</p>
        <p className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-xs text-mute"><Link to="/comecar" className="hover:text-ink hover:underline">Primeiros passos</Link><LegalLinks /></p>
        <InstallButton className="mx-auto mt-5" />
      </div>
    </main>
  )
}
const A = ({ to, children }: { to: string; children: ReactNode }) => <Link to={to} className="text-amber hover:underline">{children}</Link>

function useSubmit() {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<Msg>(null)
  const submit = (fn: (data: Record<string, string>) => Promise<Msg | void>) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true); setMsg(null)
    try { setMsg((await fn(data)) ?? null) } catch (err) { setMsg({ kind: 'error', text: (err as Error).message }) } finally { setBusy(false) }
  }
  return { busy, msg, setMsg, submit }
}
const Message = ({ msg }: { msg: Msg }) => msg && <Alert kind={msg.kind}>{msg.text}</Alert>
const Email = () => <Field label="E-mail"><Input name="email" type="email" autoComplete="email" required /></Field>
const NewPassword = ({ name = 'password', label = 'Senha' }: { name?: string; label?: string }) =>
  <Field label={label} hint="De 10 a 128 caracteres."><Input name={name} type="password" autoComplete="new-password" minLength={10} maxLength={128} required /></Field>

/** O token chega no fragmento (#) do link e sai da barra de endereço logo após a leitura. */
function useHashToken() {
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  useEffect(() => { if (token) window.history.replaceState(null, '', window.location.pathname) }, [token])
  return token
}

/** Guarda o convite nesta aba até a conta ser criada: recarregar ou trocar de tela não o perde. */
const INVITE = 'convite'
const inviteIn = (text: string) => text.trim().replace(/^.*#convite=/, '').replace(/[^\w-]/g, '')
function useInvite() {
  const read = () => {
    const found = new URLSearchParams(window.location.hash.slice(1)).get(INVITE)
    if (found) sessionStorage.setItem(INVITE, inviteIn(found))
    return sessionStorage.getItem(INVITE) ?? ''
  }
  const [invite, setInvite] = useState(read)
  useEffect(() => {
    const sync = () => {
      setInvite(read())
      if (window.location.hash) window.history.replaceState(null, '', window.location.pathname)
    }
    sync()
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  return { invite, forget: () => { sessionStorage.removeItem(INVITE); setInvite('') } }
}

/** Pede um novo link. Sem `email`, mostra o campo para digitar. */
function Resend({ email, wait = 0 }: { email?: string; wait?: number }) {
  const { busy, msg, submit } = useSubmit()
  const [left, setLeft] = useState(wait)
  useEffect(() => {
    if (left <= 0) return
    const t = setTimeout(() => setLeft(left - 1), 1000)
    return () => clearTimeout(t)
  }, [left])
  return (
    <form className="space-y-3" onSubmit={submit(async (d) => {
      const r = await api.post<{ message: string }>('/auth/resend-verification', { email: email ?? d.email })
      setLeft(60)
      return { kind: 'ok', text: r.message }
    })}>
      {!email && <Email />}
      <Message msg={msg} />
      <Button type="submit" className="w-full" busy={busy} disabled={left > 0}>{left > 0 ? `Reenviar em ${left} s` : 'Reenviar confirmação'}</Button>
    </form>
  )
}

export function Login() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const { busy, msg, submit } = useSubmit()
  const [unverified, setUnverified] = useState<string | null>(null)
  return (
    <Shell title="Entrar" footer={<>Ainda não tem conta? <A to="/cadastro">Criar conta</A></>}>
      <form className="space-y-4" onSubmit={submit(async (d) => {
        setUnverified(null)
        try {
          const user = await api.post<User>('/auth/login', d)
          switchUser(client, user); navigate('/', { replace: true })
        } catch (e) {
          if (e instanceof ApiError && e.code === 'email_not_verified') setUnverified(d.email)
          throw e
        }
      })}>
        <Email />
        <Field label="Senha"><Input name="password" type="password" autoComplete="current-password" maxLength={128} required /></Field>
        <Message msg={msg} />
        <Button type="submit" variant="primary" className="w-full" busy={busy}>Entrar</Button>
        <p className="text-center text-[13px]"><A to="/recuperar-senha">Esqueci minha senha</A></p>
      </form>
      {unverified && <Resend key={unverified} email={unverified} />}
    </Shell>
  )
}

export function Register() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const { busy, msg, submit } = useSubmit()
  const [sent, setSent] = useState('')
  const { invite, forget } = useInvite()
  const footer = <>Já tem conta? <A to="/entrar">Entrar</A></>
  if (sent) {
    return (
      <Shell title="Confira seu e-mail" text={`Enviamos um link para ${sent}. Ele vale por 24 horas. Se não chegar em alguns minutos, veja a caixa de spam.`} footer={<A to="/entrar">Ir para o login</A>}>
        <Resend email={sent} wait={60} />
      </Shell>
    )
  }
  return (
    <Shell title="Criar conta" text={invite ? 'Convite reconhecido. O acesso é liberado assim que a conta for criada.' : 'Acompanhe os resultados da sua conta real.'} footer={footer}>
      <form className="space-y-4" onSubmit={submit(async ({ code, name, email, password }) => {
        const r = await api.post<{ verification_required?: boolean }>('/auth/register', { name, email, password, invite: invite || inviteIn(code ?? '') || null, adult: true, terms_version: TERMS_VERSION }).catch((e) => {
          if (e instanceof ApiError && e.code === 'invalid_invite') forget()
          throw e
        })
        forget()
        if (r.verification_required !== false) return setSent(email)
        switchUser(client, await api.post<User>('/auth/login', { email, password }))
        navigate('/', { replace: true })
      })}>
        <Field label="Nome"><Input name="name" autoComplete="name" minLength={2} maxLength={80} required /></Field>
        <Email /><NewPassword />
        {!invite && <Field label="Convite" hint="Cole o link ou o código que você recebeu."><Input name="code" autoComplete="off" /></Field>}
        <p className="text-xs text-mute">Esta é a senha do painel. Não use a mesma da IQ Option.</p>
        <Consent />
        <Message msg={msg} />
        <Button type="submit" variant="primary" className="w-full" busy={busy}>Criar conta</Button>
      </form>
    </Shell>
  )
}

export function VerifyEmail() {
  const token = useHashToken()
  const started = useRef(false)
  const [state, setState] = useState<Msg>({ kind: 'info', text: 'Confirmando…' })
  useEffect(() => {
    if (started.current) return
    started.current = true
    if (!token) return setState({ kind: 'error', text: 'Este link está incompleto. Abra-o direto do e-mail.' })
    api.post<{ message: string }>('/auth/verify-email', { token }).then(
      (r) => setState({ kind: 'ok', text: r.message }), (e: Error) => setState({ kind: 'error', text: e.message }))
  }, [token])
  return <Shell title="Confirmação de e-mail" footer={<A to="/entrar">Ir para o login</A>}><Message msg={state} />{state?.kind === 'error' && <Resend />}</Shell>
}

export function Forgot() {
  const { busy, msg, submit } = useSubmit()
  return (
    <Shell title="Recuperar senha" text="Enviaremos um link para criar uma nova senha." footer={<A to="/entrar">Voltar ao login</A>}>
      <form className="space-y-4" onSubmit={submit(async (d) => ({ kind: 'ok', text: (await api.post<{ message: string }>('/auth/forgot-password', d)).message }))}>
        <Email /><Message msg={msg} />
        <Button type="submit" variant="primary" className="w-full" busy={busy}>Enviar link</Button>
      </form>
    </Shell>
  )
}

export function Reset() {
  const token = useHashToken()
  const { busy, msg, submit } = useSubmit()
  return (
    <Shell title="Nova senha" footer={<A to="/entrar">Ir para o login</A>}>
      {!token ? <Message msg={{ kind: 'error', text: 'Este link está incompleto. Abra-o direto do e-mail.' }} /> : msg?.kind === 'ok' ? <Message msg={msg} /> : (
        <form className="space-y-4" onSubmit={submit(async (d) => ({ kind: 'ok', text: (await api.post<{ message: string }>('/auth/reset-password', { token, password: d.password })).message }))}>
          <NewPassword label="Nova senha" /><Message msg={msg} />
          <Button type="submit" variant="primary" className="w-full" busy={busy}>Salvar nova senha</Button>
        </form>
      )}
    </Shell>
  )
}
