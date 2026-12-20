import { useQueryClient } from '@tanstack/react-query'
import { Download, LogOut, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { Button, Card, useAction } from '../components/ui'
import privacidade from '../legal/privacidade.md?raw'
import risco from '../legal/risco.md?raw'
import termos from '../legal/termos.md?raw'
import { api } from '../lib/api'
import { switchUser } from '../lib/context'
import { day } from '../lib/format'
import type { User } from '../lib/types'
import { DeleteAccount } from './DeleteAccount'

/** A primeira linha de cada documento é a versão, a mesma de backend/app/legal.py. */
function parse(text: string) {
  const [head, ...rest] = text.replace(/\r/g, '').split('\n')
  return { version: head.replace('versao: ', '').trim(), body: rest.join('\n').trim() }
}
const DOCS = { terms: parse(termos), privacy: parse(privacidade), risk: parse(risco) }
export const TERMS_VERSION = DOCS.terms.version
/** Versões do mesmo dia levam um número no fim: 2026-12-20.2. */
export const docDay = (version: string) => day(version.slice(0, 10))

const bold = (text: string) => text.split('**').map((t, i) => (i % 2 ? <strong key={i} className="font-medium text-ink">{t}</strong> : t))

/** Só o que os documentos usam: títulos, parágrafos, listas e negrito. */
function Text({ body }: { body: string }) {
  const blocks = body.replace(/^(## .*)\n/gm, '$1\n\n').split(/\n{2,}/)
  return (
    <div className="space-y-3 text-[13px] leading-relaxed text-mute">
      {blocks.map((block, i) => {
        if (block.startsWith('## ')) return <h2 key={i} className="pt-3 text-sm font-medium text-ink">{block.slice(3)}</h2>
        if (!block.startsWith('- ')) return <p key={i}>{bold(block)}</p>
        return <ul key={i} className="list-disc space-y-1.5 pl-4">{block.split('\n').map((l) => <li key={l}>{bold(l.slice(2))}</li>)}</ul>
      })}
    </div>
  )
}

export const LegalLinks = () => <><Link to="/termos" className="hover:text-ink hover:underline">Termos de Uso</Link><Link to="/privacidade" className="hover:text-ink hover:underline">Privacidade</Link></>

/** Moldura das páginas abertas a qualquer visitante. */
export function PublicPage({ title, text, children }: { title: string; text?: ReactNode; children: ReactNode }) {
  useEffect(() => { if (!window.location.hash) window.scrollTo(0, 0) }, [title])
  return (
    <main className="mx-auto max-w-2xl animate-in p-4 pb-12 sm:p-6">
      <Link to="/" aria-label="Início" className="inline-block"><Logo /></Link>
      <h1 className="mt-8 text-xl font-semibold tracking-tight">{title}</h1>
      {text && <p className="mt-1 mb-5 text-[13px] text-mute">{text}</p>}
      {children}
      <p className="mt-8 flex flex-wrap gap-x-4 gap-y-2 text-xs text-mute">
        <LegalLinks /><Link to="/comecar" className="hover:text-ink hover:underline">Primeiros passos</Link><Link to="/" className="hover:text-ink hover:underline">Ir para o painel</Link>
      </p>
    </main>
  )
}

const Doc = ({ title, doc }: { title: string; doc: { version: string; body: string } }) =>
  <PublicPage title={title} text={`Versão de ${docDay(doc.version)}. Texto ainda não revisado por advogado.`}><Card><Text body={doc.body} /></Card></PublicPage>
export const Terms = () => <Doc title="Termos de Uso" doc={DOCS.terms} />
export const Privacy = () => <Doc title="Política de Privacidade" doc={DOCS.privacy} />

const Check = ({ name, children }: { name: string; children: ReactNode }) => (
  <label className="flex items-start gap-2.5 text-[13px] text-mute"><input type="checkbox" name={name} required className="mt-0.5 size-4 shrink-0 accent-amber" /><span>{children}</span></label>
)
const Open = ({ to, children }: { to: string; children: ReactNode }) => <a href={to} target="_blank" rel="noopener" className="text-amber hover:underline">{children}</a>

/** Declarações obrigatórias, iguais no cadastro e no novo aceite. */
export function Consent() {
  return (
    <>
      <Check name="adult">Tenho 18 anos ou mais.</Check>
      <Check name="terms">Li e aceito os <Open to="/termos">Termos de Uso</Open> e a <Open to="/privacidade">Política de Privacidade</Open>.</Check>
    </>
  )
}

function useAccept() {
  const client = useQueryClient()
  return async (kind: 'terms' | 'risk') => {
    client.setQueryData(['me'], await api.post<User>('/auth/accept', { kind, version: DOCS[kind].version, adult: true }))
    client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
  }
}

/** Contas sem o aceite da versão atual param aqui. Exportar, sair e excluir continuam possíveis. */
export function TermsGate({ user }: { user: User }) {
  const client = useQueryClient()
  const accept = useAccept()
  const { busy, run } = useAction()
  const [deleting, setDeleting] = useState(false)
  return (
    <PublicPage title="Termos de Uso e Privacidade" text={`${user.name}, para continuar é preciso ler e aceitar a versão de ${docDay(TERMS_VERSION)}. Seus dados continuam salvos.`}>
      <Card>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run('accept', () => accept('terms')) }}>
          <ul className="list-disc space-y-1.5 pl-4 text-[13px] text-mute">
            <li>O painel só acompanha resultados: não opera nem movimenta dinheiro.</li>
            <li>O projeto é independente, sem vínculo com a IQ Option ou a Bullex. Elas podem bloquear ou suspender contas que usem integrações.</li>
            <li>Os dados podem atrasar ou vir incompletos. A fonte oficial é a corretora.</li>
          </ul>
          <Consent />
          <Button type="submit" variant="primary" busy={busy === 'accept'}>Aceitar e continuar</Button>
        </form>
        <div className="mt-5 flex flex-wrap gap-2 border-t border-line pt-4">
          <Button icon={Download} busy={busy === 'export'} onClick={() => run('export', () => api.download('/account/export'))}>Exportar meus dados</Button>
          <Button icon={LogOut} busy={busy === 'logout'} onClick={() => run('logout', async () => { await api.post('/auth/logout'); switchUser(client, null) })}>Sair</Button>
          <Button icon={Trash2} variant="danger" onClick={() => setDeleting(true)}>Excluir conta</Button>
        </div>
      </Card>
      {deleting && <DeleteAccount onClose={() => setDeleting(false)} />}
    </PublicPage>
  )
}

/** Aviso específico, mostrado antes de qualquer vínculo com a corretora. */
export function RiskNotice() {
  const accept = useAccept()
  const { busy, run } = useAction()
  return (
    <Card title="Antes de conectar, entenda os riscos">
      <Text body={DOCS.risk.body} />
      <form className="mt-5 space-y-4 border-t border-line pt-4" onSubmit={(e) => { e.preventDefault(); run('risk', () => accept('risk')) }}>
        <Check name="risk">Entendi que a corretora pode bloquear ou suspender minha conta e quero continuar por minha decisão.</Check>
        <Check name="owner">As contas que vou conectar são minhas e tenho 18 anos ou mais.</Check>
        <Button type="submit" variant="primary" busy={busy === 'risk'}>Aceitar os riscos e continuar</Button>
      </form>
    </Card>
  )
}
