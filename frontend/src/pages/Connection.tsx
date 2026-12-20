import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Download, KeyRound, LogIn, Plus, RefreshCw, Trash2, Unplug } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { PageHeader, Stat, StatusDot } from '../components/shared'
import { Alert, Button, Card, Dialog, Empty, Field, Input, Loadable, Select, useAction, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useConnections, useUser } from '../lib/context'
import { ago, BROKERS, dateTime, money, todayIn, zonedToIso } from '../lib/format'
import type { Broker, Connection, Movement } from '../lib/types'
import { RiskNotice } from './Legal'

function help(c: Connection): string | null {
  const web = c.mode === 'web'
  if (c.last_error === 'no_real_account') return `Nenhuma conta real foi encontrada neste login da ${c.name}. Contas demonstrativas são ignoradas.`
  if (c.last_error === 'other_account') return 'O login usado agora é de outra conta real. Para não misturar resultados, nada foi importado. Use a conta original ou desconecte apagando os dados.'
  if (c.last_error === 'unexpected_format') return `A ${c.name} enviou dados em um formato que o painel não reconhece. Por segurança, nada foi importado.`
  switch (c.status) {
    case 'waiting': return web ? null : 'O conector está vinculado. Entre na IQ Option por ele para começar a importar.'
    case 'offline': return web ? 'A sincronização está atrasada. O painel continua tentando.' : 'O conector não está aberto. Abra-o no seu computador para voltar a sincronizar.'
    case 'session_expired': return c.mode === 'connector' ? 'Sua sessão na IQ Option expirou. Entre de novo pelo conector.' : `A autorização da ${c.name} expirou ou foi cancelada. Conecte de novo para voltar a sincronizar.`
    case 'broker_unavailable': return `A ${c.name} não está respondendo. A próxima tentativa é automática.`
    case 'error': return 'A última sincronização falhou. A próxima tentativa é automática.'
    default: return null
  }
}

/** O que aconteceu na volta da página da corretora. */
const RESULTS: Record<string, [kind: 'ok' | 'warn' | 'error', text: (name: string) => string]> = {
  ok: ['ok', (n) => `${n} autorizada. A importação do histórico já começou e continua mesmo com o painel fechado.`],
  recusado: ['warn', (n) => `A autorização da ${n} não foi concluída. Nada foi conectado.`],
  expirado: ['warn', (n) => `O pedido de autorização da ${n} expirou. Comece de novo.`],
  indisponivel: ['error', (n) => `A ${n} não respondeu ao concluir a autorização. Tente de novo em alguns minutos.`],
  sessao: ['warn', (n) => `Sua sessão no painel tinha terminado. Conecte a ${n} de novo.`],
}

// Só existe dentro do aplicativo para Windows. Ele nunca entrega dados nem credenciais a esta página.
type Desktop = { vinculado: () => Promise<boolean>; conectar: (code?: string) => Promise<void> }
const desktopApi = () => (window as { pywebview?: { api?: Partial<Desktop> } }).pywebview?.api
function useDesktop() {
  const read = () => { const a = desktopApi(); return a?.conectar && a.vinculado ? (a as Desktop) : null }
  const [app, setApp] = useState(read)
  useEffect(() => {
    const ready = () => setApp(read())
    window.addEventListener('pywebviewready', ready)
    ready()
    return () => window.removeEventListener('pywebviewready', ready)
  }, [])
  return app
}

export default function Connections() {
  const q = useConnections()
  const client = useQueryClient()
  const { documents } = useUser()
  const [params, setParams] = useSearchParams()
  const [leaving, setLeaving] = useState<Connection | null>(null)
  const result = RESULTS[params.get('resultado') ?? ''], name = BROKERS[params.get('corretora') as Broker]
  return (
    <>
      <PageHeader title="Conexões" text="Conecte uma ou as duas corretoras. Somente leitura, apenas da sua conta real." />
      <Loadable q={q}>{(conns) => (
        <div className="space-y-3">
          {result && name && <Alert kind={result[0]} action={<Button variant="plain" onClick={() => setParams({}, { replace: true })}>Fechar</Button>}>{result[1](name)}</Alert>}
          {!documents.risk.accepted_at && <RiskNotice />}
          <div className="grid items-start gap-3 lg:grid-cols-2">
            {conns.map((c) => <BrokerCard key={c.broker} c={c} onLeave={() => setLeaving(c)} />)}
          </div>
          {conns.some((c) => c.currency) && <Movements conns={conns.filter((c) => c.currency)} />}
          <Card title="Como funciona a segurança">
            <ul className="list-disc space-y-1.5 pl-4 text-[13px] text-mute">
              <li><span className="text-ink">Sua senha da corretora nunca chega a este site.</span> O login é feito na página da própria corretora ou, no conector, direto do seu computador.</li>
              <li>O painel só consulta saldo e histórico. Ele não abre nem fecha operações e não movimenta dinheiro.</li>
              <li>Contas demonstrativas e de torneio são recusadas pelo servidor.</li>
              <li>Cada corretora é independente: desconectar uma não afeta a outra.</li>
            </ul>
          </Card>
        </div>
      )}</Loadable>
      {leaving && <Leave c={leaving} onClose={() => { setLeaving(null); client.invalidateQueries() }} />}
    </>
  )
}

function BrokerCard({ c, onLeave }: { c: Connection; onLeave: () => void }) {
  const client = useQueryClient()
  const { timezone, documents } = useUser()
  const { busy, run } = useAction()
  const desktop = useDesktop()
  const text = help(c)
  const accepted = !!documents.risk.accepted_at
  const sync = () => run('sync', async () => { await api.post(`/connections/${c.broker}/command`, { command: 'sync' }); await client.invalidateQueries({ queryKey: ['connection'] }) }, 'Sincronização pedida.')
  const authorize = () => run('authorize', async () => { window.location.assign((await api.post<{ url: string }>(`/connections/${c.broker}/authorize`)).url) })
  return (
    <Card title={c.name} action={<span className="text-xs text-mute"><StatusDot status={c.status} /></span>}>
      <div className="space-y-4">
        {text && <Alert kind={c.status === 'waiting' ? 'info' : 'warn'}>{text}</Alert>}
        {c.mode && !c.last_sync_at && (c.mode === 'web' || c.status === 'connected') && !text && (
          <div role="status" className="rounded-lg border border-line bg-bg px-4 py-3 text-[13px]">
            <p className="font-medium">Importando seu histórico</p>
            <p className="tnum mt-0.5 text-mute">{c.trades_imported} {c.trades_imported === 1 ? 'operação recebida' : 'operações recebidas'} até agora. A corretora não informa o total antes do fim.</p>
            <div aria-hidden className="mt-3 h-1 overflow-hidden rounded-full bg-line"><div className="h-full w-full animate-pulse rounded-full bg-amber" /></div>
          </div>
        )}
        {(c.mode || c.currency) && (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Stat label="Conta vinculada" value={c.account ? `Real ${c.account}` : '—'} />
            <Stat label="Saldo disponível" value={money(c.available, c.currency)} sub={c.currency} />
            <Stat label="Operações importadas" value={c.trades_imported} />
            <Stat label="Última sincronização" value={ago(c.last_sync_at)} sub={c.last_sync_at && dateTime(c.last_sync_at, timezone)} />
            <Stat label="Como chega" value={c.mode === 'web' ? 'Pelo site' : c.mode ? 'Pelo conector' : '—'} sub={c.mode === 'web' ? 'A cada 5 minutos' : c.mode === 'connector' ? c.device?.name : undefined} />
          </div>
        )}
        {c.rejected_count > 0 && <Alert kind="warn">{c.rejected_count} registro(s) não foram importados porque a conta ou os valores não puderam ser confirmados. Confira o histórico na {c.name}.</Alert>}
        {c.mode && (
          <div className="flex flex-wrap gap-2">
            <Button icon={RefreshCw} busy={busy === 'sync' || !!c.pending_command} onClick={sync}>Sincronizar</Button>
            <Button icon={Unplug} variant="danger" onClick={onLeave}>Desconectar</Button>
          </div>
        )}
        {!c.mode && c.currency && <Alert action={<Button variant="danger" onClick={onLeave}>Apagar dados</Button>}>Conta desconectada. O que já foi importado continua disponível.</Alert>}

        {!accepted && !c.mode && <p className="text-[13px] text-mute">Para conectar, leia e aceite o aviso acima.</p>}
        {accepted && c.mode !== 'web' && (c.web_available ? (
          <div className="space-y-3">
            <p className="text-[13px] text-mute">{c.mode === 'connector' && 'Dispense o computador ligado: conecte pelo site. '}Você entra na página oficial da {c.name}, autoriza a leitura e volta para cá. Sua senha não passa pelo painel.</p>
            <Button variant="primary" icon={LogIn} busy={busy === 'authorize'} onClick={authorize}>Conectar {c.name}</Button>
          </div>
        ) : (
          <Alert>A conexão direta pelo site ainda não está disponível. Ela depende de uma credencial oficial da {c.name}, que este painel ainda não tem.{c.connector_available ? ' Por enquanto, use o conector.' : ' O botão para conectar aparece aqui assim que ela for liberada.'}</Alert>
        ))}
        {accepted && c.connector_available && c.mode !== 'web' && (desktop
          ? <DesktopPairing app={desktop} linked={c.mode === 'connector'} />
          : <Pairing linked={c.mode === 'connector'} fallback={c.web_available} />)}
      </div>
    </Card>
  )
}

function DesktopPairing({ app, linked }: { app: Desktop; linked: boolean }) {
  const { busy, run } = useAction()
  const open = () => run('desktop', async () => {
    if (linked && await app.vinculado()) return app.conectar()
    await app.conectar((await api.post<{ code: string }>('/connection/pairing-code')).code)
  })
  return (
    <div className="border-t border-line pt-4">
      <p className="mb-3 text-[13px] text-mute">Neste aplicativo, o login da IQ Option abre em uma janela separada e vai direto para a corretora. Depois, a sincronização continua em segundo plano, na bandeja do Windows.</p>
      <Button variant={linked ? 'ghost' : 'primary'} icon={KeyRound} busy={busy === 'desktop'} onClick={open}>{linked ? 'Abrir conexão da corretora' : 'Conectar IQ Option'}</Button>
    </div>
  )
}

function Pairing({ linked, fallback }: { linked: boolean; fallback: boolean }) {
  const { busy, run } = useAction()
  const toast = useToast()
  const [code, setCode] = useState<{ code: string; expires_at: string } | null>(null)
  const [left, setLeft] = useState(0)
  useEffect(() => {
    if (!code) return
    const tick = () => { const s = Math.round((Date.parse(code.expires_at) - Date.now()) / 1000); setLeft(s); if (s <= 0) setCode(null) }
    tick()
    const t = setInterval(tick, 1000)
    return () => clearInterval(t)
  }, [code])
  useEffect(() => { if (linked) setCode(null) }, [linked])
  const step = (n: number, title: string, body: ReactNode) => (
    <li className="flex gap-3"><span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full border border-line text-xs text-amber">{n}</span><div className="min-w-0 flex-1"><p className="text-[13px] font-medium">{title}</p><div className="mt-1 text-[13px] text-mute">{body}</div></div></li>
  )
  const content = (
    <ol className="space-y-5">
      <li className="text-[13px] text-mute">Faça esta etapa em um computador. Depois, acompanhe de qualquer aparelho.</li>
      <li className="rounded-lg border border-line bg-bg px-4 py-3 text-[13px]"><p className="font-medium">No Windows, prefira o aplicativo</p><p className="mt-1 text-mute">Ele reúne painel e conector e não precisa de Python. <a className="text-amber hover:underline" href="/app/PainelFinanceiro-Setup.exe" download>Baixar para Windows</a>. O instalador ainda não tem assinatura digital: o Windows pode avisar ou bloquear. Nesse caso, use o conector avulso pelos passos abaixo.</p></li>
      {step(1, 'Baixe o conector', <>
        <p>Ele já vem vinculado à sua conta. Não compartilhe o arquivo: abra-o em até 24 horas.</p>
        <Button className="mt-2.5" variant={fallback || linked ? 'ghost' : 'primary'} icon={Download} busy={busy === 'download'} onClick={() => run('download', () => api.download('/connector/download'))}>Baixar conector</Button>
      </>)}
      {step(2, 'Extraia e abra', <p>Precisa do <a className="text-amber hover:underline" href="https://www.python.org/downloads/" target="_blank" rel="noreferrer">Python 3.11 ou mais novo</a>. No Windows, abra a pasta extraída, clique na barra de endereço dela, digite <code className="text-ink">py iniciar.py</code> e tecle Enter. No macOS e Linux, use <code className="text-ink">python3 iniciar.py</code> no terminal.</p>)}
      {step(3, 'Entre na IQ Option pelo conector', <>
        <p>Se a corretora pedir verificação em duas etapas, o conector solicita o código. Depois, pode minimizar: no Windows ele segue na bandeja, ao lado do relógio, e sincroniza a cada minuto.</p>
        <details className="mt-3" open={!!code || undefined}><summary className="hover:text-ink">O conector pediu um código?</summary>
          {code ? (
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <output className="tnum rounded-lg border border-amber/40 bg-bg px-4 py-2 text-xl font-semibold tracking-[0.15em] text-ink">{code.code}</output>
              <Button icon={Copy} onClick={() => navigator.clipboard.writeText(code.code).then(() => toast('Código copiado.'), () => toast('Não foi possível copiar.', 'error'))}>Copiar</Button>
              <span className="tnum text-xs">Vale por {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span>
            </div>
          ) : <Button className="mt-2" icon={KeyRound} busy={busy === 'code'} onClick={() => run('code', async () => setCode(await api.post('/connection/pairing-code')))}>Gerar código</Button>}
        </details>
      </>)}
    </ol>
  )
  if (!linked && !fallback) return <div className="border-t border-line pt-4">{content}</div>
  return <details className="border-t border-line pt-4"><summary className="text-[13px] text-mute hover:text-ink">{linked ? 'Instalar o conector em outro computador' : 'Prefere usar o conector no computador?'}</summary>{linked && <p className="mt-4 text-[13px] text-mute">O novo computador substitui o atual.</p>}<div className="mt-4">{content}</div></details>
}

function Leave({ c, onClose }: { c: Connection; onClose: () => void }) {
  const { busy, run } = useAction()
  const go = async (erase: boolean) => { if (await run(String(erase), () => api.delete(`/connections/${c.broker}?erase=${erase}`), erase ? 'Dados apagados.' : `${c.name} desconectada.`)) onClose() }
  return (
    <Dialog title={c.mode ? `Desconectar a ${c.name}` : `Apagar dados da ${c.name}`} onClose={onClose}>
      <p className="text-[13px] text-mute">{c.mode && 'A leitura desta corretora para na hora e o acesso guardado é apagado. Você pode manter o histórico já importado. '}Apagar remove operações, saldos e movimentações da {c.name} neste painel, sem volta. Nada muda na corretora.</p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button variant="danger" busy={busy === 'true'} onClick={() => go(true)}>{c.mode ? 'Desconectar e apagar dados' : 'Apagar dados'}</Button>
        {c.mode && <Button variant="primary" busy={busy === 'false'} onClick={() => go(false)}>Desconectar e manter</Button>}
      </div>
    </Dialog>
  )
}

function Movements({ conns }: { conns: Connection[] }) {
  const client = useQueryClient()
  const { timezone } = useUser()
  const { busy, run } = useAction()
  const [adding, setAdding] = useState(false)
  const [broker, setBroker] = useState(conns[0].broker)
  const q = useQuery({ queryKey: ['data', 'movements'], queryFn: () => api.get<Movement[]>('/movements') })
  const refresh = () => Promise.all([client.invalidateQueries({ queryKey: ['data'] }), client.invalidateQueries({ queryKey: ['connection'] })])
  return (
    <Card title="Depósitos e retiradas" hint="Não entram no lucro nem no prejuízo. Servem para a evolução da banca e a rentabilidade." action={<Button icon={Plus} onClick={() => setAdding(true)}>Registrar</Button>}>
      <p className="mb-3 text-[13px] text-mute">O painel não recebe esses dados das corretoras. Registre-os aqui para que a banca e a rentabilidade fiquem corretas.</p>
      {conns.map((c) => c.unexplained != null && <div key={c.broker} className="mb-3"><Alert kind="warn">O saldo da {c.name} mudou {money(c.unexplained, c.currency, { sign: true })} além do resultado das operações. Pode ser {c.unexplained > 0 ? 'um depósito ou bônus' : 'uma retirada ou taxa'} ainda sem registro.</Alert></div>)}
      <Loadable q={q}>{(rows) => !rows.length ? <Empty title="Nenhuma movimentação registrada" /> : (
        <ul className="divide-y divide-line text-[13px]">
          {rows.map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-2.5">
              <div className="min-w-0 flex-1"><p>{m.kind === 'deposit' ? 'Depósito' : 'Retirada'} · {BROKERS[m.broker]}</p><p className="truncate text-xs text-mute">{dateTime(m.occurred_at, timezone)}{m.note && ` · ${m.note}`}</p></div>
              <span className="tnum font-medium">{money(m.amount, m.currency)}</span>
              <Button variant="plain" aria-label="Excluir movimentação" className="!px-2" busy={busy === m.id} onClick={() => run(m.id, async () => { await api.delete(`/movements/${m.id}`); await refresh() }, 'Movimentação excluída.')}><Trash2 size={15} /></Button>
            </li>
          ))}
        </ul>
      )}</Loadable>
      {adding && (
        <Dialog title="Registrar movimentação" onClose={() => setAdding(false)}>
          <form className="space-y-4" onSubmit={async (e) => {
            e.preventDefault()
            const d = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
            if (await run('add', async () => { await api.post('/movements', { broker, kind: d.kind, amount: d.amount, note: d.note, occurred_at: zonedToIso(`${d.date}T${d.time}`, timezone) }); await refresh() }, 'Movimentação registrada.')) setAdding(false)
          }}>
            {conns.length > 1 && <Field label="Corretora"><Select value={broker} onChange={(e) => setBroker(e.target.value as Broker)}>{conns.map((c) => <option key={c.broker} value={c.broker}>{c.name}</option>)}</Select></Field>}
            <Field label="Tipo"><Select name="kind"><option value="deposit">Depósito</option><option value="withdrawal">Retirada</option></Select></Field>
            <Field label={`Valor (${conns.find((c) => c.broker === broker)?.currency})`}><Input name="amount" type="number" inputMode="decimal" min="0.01" step="0.01" required /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Data"><Input name="date" type="date" max={todayIn(timezone)} defaultValue={todayIn(timezone)} required /></Field>
              <Field label="Horário"><Input name="time" type="time" defaultValue="00:00" required /></Field>
            </div>
            <Field label="Observação (opcional)"><Input name="note" maxLength={140} /></Field>
            <div className="flex justify-end"><Button type="submit" variant="primary" busy={busy === 'add'}>Registrar</Button></div>
          </form>
        </Dialog>
      )}
    </Card>
  )
}
