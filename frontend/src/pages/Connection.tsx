import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Download, KeyRound, Plus, RefreshCw, RotateCw, Trash2, Unplug } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PageHeader, Stat, StatusDot } from '../components/shared'
import { Alert, Button, Card, Dialog, Empty, Field, Input, Loadable, Select, useAction, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useConnection, useMoney, useUser } from '../lib/context'
import { ago, dateTime, todayIn, zonedToIso } from '../lib/format'
import type { Connection as Conn, Movement } from '../lib/types'
import { RiskNotice } from './Legal'

const HELP: Partial<Record<Conn['status'], string>> = {
  waiting: 'O conector está vinculado. Entre na IQ Option por ele para começar a importar.',
  offline: 'O conector não está aberto. Abra-o no seu computador para voltar a sincronizar.',
  session_expired: 'Sua sessão na IQ Option expirou. Entre de novo pelo conector.',
  broker_unavailable: 'A IQ Option não está respondendo. O conector tenta de novo sozinho.',
  error: 'A última sincronização falhou. O conector tenta de novo sozinho.',
}
const ERRORS: Record<string, string> = {
  no_real_account: 'Nenhuma conta real foi encontrada neste login da IQ Option. Contas demonstrativas são ignoradas.',
  unexpected_format: 'A IQ Option enviou dados em um formato que o conector não reconhece. Por segurança, nada foi importado.',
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

export default function Connection() {
  const q = useConnection()
  const client = useQueryClient()
  const { timezone, documents } = useUser()
  const { original } = useMoney()
  const { busy, run } = useAction()
  const desktop = useDesktop()
  const [leaving, setLeaving] = useState(false)
  const refresh = () => client.invalidateQueries({ queryKey: ['connection'] })
  const command = (c: 'sync' | 'reconnect') => run(c, async () => { await api.post('/connection/command', { command: c }); await refresh() }, 'Pedido enviado ao conector. Leva até 30 segundos.')
  return (
    <>
      <PageHeader title="Conexão IQ Option" text="Somente leitura, apenas da sua conta real." />
      <Loadable q={q}>{(c) => (
        <div className="space-y-3">
          {c.device && (
            <Card title={<StatusDot status={c.status} />} action={
              <div className="flex flex-wrap gap-2">
                <Button icon={RefreshCw} busy={busy === 'sync' || !!c.pending_command} onClick={() => command('sync')}>Sincronizar</Button>
                <Button icon={RotateCw} busy={busy === 'reconnect'} onClick={() => command('reconnect')}>Reconectar</Button>
                <Button icon={Unplug} variant="danger" onClick={() => setLeaving(true)}>Desconectar</Button>
              </div>}>
              {HELP[c.status] && <div className="mb-4"><Alert kind={c.status === 'waiting' ? 'info' : 'warn'}>{(c.status === 'error' && ERRORS[c.last_error ?? '']) || HELP[c.status]}{c.last_sync_at && ` Os dados deste painel são de ${dateTime(c.last_sync_at, timezone)}.`}</Alert></div>}
              {c.status === 'connected' && !c.last_sync_at && (
                <div role="status" className="mb-4 rounded-lg border border-line bg-bg px-4 py-3 text-[13px]">
                  <p className="font-medium">Importando seu histórico</p>
                  <p className="tnum mt-0.5 text-mute">{c.trades_imported} {c.trades_imported === 1 ? 'operação recebida' : 'operações recebidas'} até agora. A IQ Option não informa o total antes do fim.</p>
                  <div aria-hidden className="mt-3 h-1 overflow-hidden rounded-full bg-line"><div className="h-full w-full animate-pulse rounded-full bg-amber" /></div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
                <Stat label="Conta vinculada" value={c.account ? `Real ${c.account}` : '—'} />
                <Stat label="Moeda" value={c.currency ?? '—'} />
                <Stat label="Saldo disponível" value={original(c.available)} />
                <Stat label="Última sincronização" value={ago(c.last_sync_at)} sub={c.last_sync_at && dateTime(c.last_sync_at, timezone)} />
                <Stat label="Operações importadas" value={c.trades_imported} />
                <Stat label="Computador" value={c.device.name} sub={`Desde ${dateTime(c.device.created_at, timezone)}`} />
              </div>
            </Card>
          )}
          {c.rejected_count > 0 && <Alert kind="warn">{c.rejected_count} registro(s) não foram importados porque a conta ou os valores não puderam ser confirmados. Confira o histórico na IQ Option.</Alert>}
          {!c.device && c.trades_imported > 0 && <Alert action={<Button variant="danger" onClick={() => setLeaving(true)}>Apagar dados</Button>}>O conector foi desvinculado. As {c.trades_imported} operações já importadas continuam disponíveis.</Alert>}
          {!documents.risk.accepted_at && <RiskNotice />}
          {desktop && (documents.risk.accepted_at || c.device) && <DesktopPairing app={desktop} linked={!!c.device} />}
          {!desktop && documents.risk.accepted_at && <Pairing linked={!!c.device} />}
          {c.currency && <Movements conn={c} />}
          <Card title="Como funciona a segurança">
            <ul className="list-disc space-y-1.5 pl-4 text-[13px] text-mute">
              <li>O login é feito do seu computador direto com a IQ Option. <span className="text-ink">Sua senha nunca chega a este site</span> nem fica gravada.</li>
              <li>O conector só consulta saldo e histórico. Ele não abre nem fecha operações e não movimenta dinheiro.</li>
              <li>Contas demonstrativas e de torneio são recusadas no conector e de novo no servidor.</li>
              <li>A IQ Option não oferece uma API oficial. O conector usa a mesma interface do site e pode parar se ela mudar. Confira se os termos da corretora permitem esse uso na sua conta.</li>
            </ul>
          </Card>
        </div>
      )}</Loadable>
      {leaving && <Leave hasDevice={!!q.data?.device} onClose={() => { setLeaving(false); client.invalidateQueries() }} />}
    </>
  )
}

function DesktopPairing({ app, linked }: { app: Desktop; linked: boolean }) {
  const { busy, run } = useAction()
  const open = () => run('desktop', async () => {
    if (linked && await app.vinculado()) return app.conectar()
    await app.conectar((await api.post<{ code: string }>('/connection/pairing-code')).code)
  })
  return (
    <Card title={linked ? 'Este aplicativo' : 'Conectar sua conta'}>
      <p className="mb-3 text-[13px] text-mute">O login da IQ Option abre em uma janela separada deste aplicativo e vai direto para a corretora. Depois, a sincronização continua em segundo plano, na bandeja do Windows.</p>
      <Button variant={linked ? 'ghost' : 'primary'} icon={KeyRound} busy={busy === 'desktop'} onClick={open}>{linked ? 'Abrir conexão da corretora' : 'Conectar IQ Option'}</Button>
    </Card>
  )
}

function Pairing({ linked }: { linked: boolean }) {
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
  const step = (n: number, title: string, body: React.ReactNode) => (
    <li className="flex gap-3"><span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full border border-line text-xs text-amber">{n}</span><div className="min-w-0 flex-1"><p className="text-[13px] font-medium">{title}</p><div className="mt-1 text-[13px] text-mute">{body}</div></div></li>
  )
  const content = (
    <ol className="space-y-5">
      <li className="text-[13px] text-mute">Faça esta etapa em um computador. Depois, acompanhe de qualquer aparelho.</li>
      <li className="rounded-lg border border-line bg-bg px-4 py-3 text-[13px]"><p className="font-medium">No Windows, prefira o aplicativo</p><p className="mt-1 text-mute">Ele reúne painel e conector e não precisa de Python. <a className="text-amber hover:underline" href="/app/PainelFinanceiro-Setup.exe" download>Baixar para Windows</a>. O instalador ainda não tem assinatura digital: o Windows pode avisar ou bloquear. Nesse caso, use o conector avulso pelos passos abaixo.</p></li>
      {step(1, 'Baixe o conector', <>
        <p>Ele já vem vinculado à sua conta. Não compartilhe o arquivo: abra-o em até 24 horas.</p>
        <Button className="mt-2.5" variant="primary" icon={Download} busy={busy === 'download'} onClick={() => run('download', () => api.download('/connector/download'))}>Baixar conector</Button>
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
  if (!linked) return <Card title="Vincular sua conta">{content}</Card>
  return <Card><details><summary className="text-[13px] text-mute hover:text-ink">Instalar o conector em outro computador</summary><p className="my-4 text-[13px] text-mute">O novo computador substitui o atual.</p>{content}</details></Card>
}

function Leave({ hasDevice, onClose }: { hasDevice: boolean; onClose: () => void }) {
  const { busy, run } = useAction()
  const go = async (erase: boolean) => { if (await run(String(erase), () => api.delete(`/connection?erase=${erase}`), erase ? 'Dados apagados.' : 'Conector desvinculado.')) onClose() }
  return (
    <Dialog title={hasDevice ? 'Desconectar a IQ Option' : 'Apagar dados importados'} onClose={onClose}>
      <p className="text-[13px] text-mute">{hasDevice && 'O conector perde o acesso ao painel na hora. Você pode manter o histórico já importado. '}Apagar remove operações, saldos e movimentações deste painel, sem volta. Nada muda na IQ Option.</p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button variant="danger" busy={busy === 'true'} onClick={() => go(true)}>{hasDevice ? 'Desconectar e apagar dados' : 'Apagar dados'}</Button>
        {hasDevice && <Button variant="primary" busy={busy === 'false'} onClick={() => go(false)}>Desconectar e manter</Button>}
      </div>
    </Dialog>
  )
}

function Movements({ conn }: { conn: Conn }) {
  const client = useQueryClient()
  const { timezone } = useUser()
  const { original } = useMoney()
  const { busy, run } = useAction()
  const [adding, setAdding] = useState(false)
  const q = useQuery({ queryKey: ['data', 'movements'], queryFn: () => api.get<Movement[]>('/movements') })
  const refresh = () => Promise.all([client.invalidateQueries({ queryKey: ['data'] }), client.invalidateQueries({ queryKey: ['connection'] })])
  return (
    <Card title="Depósitos e retiradas" hint="Não entram no lucro nem no prejuízo. Servem para a evolução da banca e a rentabilidade." action={<Button icon={Plus} onClick={() => setAdding(true)}>Registrar</Button>}>
      <p className="mb-3 text-[13px] text-mute">A IQ Option não envia esses dados ao conector. Registre-os aqui para que a banca e a rentabilidade fiquem corretas.</p>
      {conn.unexplained != null && <div className="mb-3"><Alert kind="warn">O saldo mudou {original(conn.unexplained, { sign: true })} além do resultado das operações. Pode ser {conn.unexplained > 0 ? 'um depósito ou bônus' : 'uma retirada ou taxa'} ainda sem registro.</Alert></div>}
      <Loadable q={q}>{(rows) => !rows.length ? <Empty title="Nenhuma movimentação registrada" /> : (
        <ul className="divide-y divide-line text-[13px]">
          {rows.map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-2.5">
              <div className="min-w-0 flex-1"><p>{m.kind === 'deposit' ? 'Depósito' : 'Retirada'}</p><p className="truncate text-xs text-mute">{dateTime(m.occurred_at, timezone)}{m.note && ` · ${m.note}`}</p></div>
              <span className="tnum font-medium">{original(m.amount)}</span>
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
            if (await run('add', async () => { await api.post('/movements', { kind: d.kind, amount: d.amount, note: d.note, occurred_at: zonedToIso(`${d.date}T${d.time}`, timezone) }); await refresh() }, 'Movimentação registrada.')) setAdding(false)
          }}>
            <Field label="Tipo"><Select name="kind"><option value="deposit">Depósito</option><option value="withdrawal">Retirada</option></Select></Field>
            <Field label={`Valor (${conn.currency})`}><Input name="amount" type="number" inputMode="decimal" min="0.01" step="0.01" required /></Field>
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
