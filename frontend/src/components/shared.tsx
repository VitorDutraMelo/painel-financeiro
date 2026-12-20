import { ArrowDownRight, ArrowUpRight, CalendarRange, Plug } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { PERIODS, useConnections, useMoney, usePeriod, useUser, type PeriodValue } from '../lib/context'
import { BROKERS, dateTime, duration, market, money, num, pct, RESULTS, tone, todayIn, typeName } from '../lib/format'
import type { Broker, Dashboard, Result, Status, Trade } from '../lib/types'
import { cx, Dialog, Empty, Hint, Input, LinkButton, Select } from './ui'

export function PageHeader({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
        {text && <p className="mt-0.5 text-[13px] text-mute">{text}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </header>
  )
}

/** Aparece quando há mais de uma corretora com dados. Vale para todas as telas de resultado. */
export function BrokerFilter() {
  const { broker, setBroker } = usePeriod()
  const used = useConnections().data?.filter((c) => c.currency) ?? []
  if (used.length < 2) return null
  return (
    <Select aria-label="Corretora" className="!w-40" value={broker} onChange={(e) => setBroker(e.target.value as Broker | '')}>
      <option value="">Todas, somadas</option>{used.map((c) => <option key={c.broker} value={c.broker}>{c.name}</option>)}
    </Select>
  )
}

export function PeriodFilter() {
  const { value, set } = usePeriod()
  const today = todayIn(useUser().timezone)
  const [custom, setCustom] = useState<PeriodValue | null>(value.period === 'custom' ? value : null)
  const change = (patch: Partial<PeriodValue>) => {
    const next = { ...custom!, ...patch }
    setCustom(next)
    if (next.start && next.end && next.start <= next.end) set(next)
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <BrokerFilter />
      <div className="relative">
        <CalendarRange size={14} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-mute" />
        <Select aria-label="Período" className="w-44 pl-8" value={custom ? 'custom' : value.period} onChange={(e) => {
          const period = e.target.value as PeriodValue['period']
          if (period === 'custom') { const c = { period, start: `${today.slice(0, 8)}01`, end: today }; setCustom(c); set(c) }
          else { setCustom(null); set({ period }) }
        }}>
          {Object.entries(PERIODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      </div>
      {custom && (
        <div className="flex items-center gap-1.5">
          <Input type="date" aria-label="Início" className="w-36" max={custom.end || today} value={custom.start ?? ''} onChange={(e) => change({ start: e.target.value })} />
          <span className="text-mute">a</span>
          <Input type="date" aria-label="Fim" className="w-36" min={custom.start} value={custom.end ?? ''} onChange={(e) => change({ end: e.target.value })} />
        </div>
      )}
    </div>
  )
}

export function Stat({ label, value, hint, sub, color, large }: { label: string; value: ReactNode; hint?: string; sub?: ReactNode; color?: string; large?: boolean }) {
  return (
    <div className="min-w-0">
      <p className="flex items-center gap-1.5 text-xs text-mute"><span className="truncate">{label}</span>{hint && <Hint text={hint} />}</p>
      <p className={cx('tnum mt-1 truncate font-semibold tracking-tight', large ? 'text-lg sm:text-[22px]' : 'text-[15px]', color)}>{value}</p>
      {sub && <p className="mt-0.5 truncate text-xs text-mute">{sub}</p>}
    </div>
  )
}

const TONES: Record<Result, string> = { win: 'text-up bg-up/10', loss: 'text-down bg-down/10', draw: 'text-mute bg-line', open: 'text-amber bg-amber/10' }
export const ResultBadge = ({ r }: { r: Result }) => <span className={cx('rounded-md px-1.5 py-0.5 text-xs', TONES[r])}>{RESULTS[r]}</span>
export const Direction = ({ d }: { d: Trade['direction'] }) =>
  d ? <span className="inline-flex items-center gap-1">{d === 'up' ? <ArrowUpRight size={14} className="text-mute" /> : <ArrowDownRight size={14} className="text-mute" />}{d === 'up' ? 'Alta' : 'Baixa'}</span> : <span className="text-mute">—</span>

export const STATUS: Record<Status, [string, string]> = {
  connected: ['Conectada', 'bg-up'], waiting: ['Aguardando', 'bg-amber'], offline: ['Sem sincronizar', 'bg-mute'],
  disconnected: ['Não conectada', 'bg-mute'], session_expired: ['Sessão expirada', 'bg-down'],
  broker_unavailable: ['Corretora indisponível', 'bg-down'], error: ['Com erro', 'bg-down'],
}
export const StatusDot = ({ status }: { status: Status }) =>
  <span className="inline-flex items-center gap-2"><span className={cx('size-2 shrink-0 rounded-full', STATUS[status][1])} />{STATUS[status][0]}</span>

export const ConnectFirst = () => (
  <div className="rounded-xl border border-line bg-card">
    <Empty icon={Plug} title="Conecte sua conta real" text="Escolha a IQ Option ou a Bullex. Seus resultados aparecem aqui assim que o histórico for importado. Nenhum dado fictício é exibido."
      action={<LinkButton to="/conexao" variant="primary">Conectar conta</LinkButton>} />
  </div>
)

export function TradeDialog({ trade: t, onClose }: { trade: Trade; onClose: () => void }) {
  const { fmt, currency, fx } = useMoney()
  const { timezone } = useUser()
  const original = (v: number | null, o?: { sign?: boolean }) => money(v, t.currency, o)
  const rows: [string, ReactNode][] = [
    ['Corretora', BROKERS[t.broker]], ['Identificador', <span key="i" className="break-all">{t.external_id}</span>], ['Ativo', t.asset], ['Tipo', typeName(t.instrument_type)],
    ['Direção', <Direction key="d" d={t.direction} />], ['Mercado', market(t.is_otc)],
    ['Abertura', dateTime(t.opened_at, timezone, true)], ['Encerramento', dateTime(t.closed_at, timezone, true)],
    ['Duração', duration(t.duration)], ['Valor investido', original(t.invested)], ['Retorno', original(t.returned)],
    ['Taxas', t.fees == null ? 'Não informadas' : original(t.fees)],
    ['Retorno sobre o investido', t.net_pnl == null || !t.invested ? '—' : `${num((t.net_pnl / t.invested) * 100)}%`],
    ['Importada em', dateTime(t.imported_at, timezone)],
  ]
  return (
    <Dialog title="Detalhes da operação" onClose={onClose}>
      <div className="mb-4 flex items-center justify-between rounded-lg border border-line bg-bg px-4 py-3">
        <div>
          <p className="text-xs text-mute">{t.status === 'open' ? 'Resultado ainda não realizado' : 'Resultado líquido'}</p>
          <p className={cx('tnum text-xl font-semibold', tone(t.net_pnl))}>{original(t.net_pnl, { sign: true })}</p>
          {fx?.rate && t.currency === currency && t.net_pnl != null && <p className="text-xs text-mute">≈ {fmt(t.net_pnl, { sign: true })} · original em {currency}</p>}
        </div>
        <ResultBadge r={t.result} />
      </div>
      <dl className="divide-y divide-line text-[13px]">
        {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-6 py-2"><dt className="shrink-0 text-mute">{k}</dt><dd className="tnum text-right">{v}</dd></div>)}
      </dl>
    </Dialog>
  )
}

/** Lista compacta reutilizada no painel inicial e no calendário. */
export function TradeList({ items }: { items: Trade[] }) {
  const { of } = useMoney()
  const { timezone } = useUser()
  const [open, setOpen] = useState<Trade | null>(null)
  return (
    <>
      <ul className="divide-y divide-line">
        {items.map((t) => (
          <li key={t.id}>
            <button type="button" onClick={() => setOpen(t)} className="flex w-full items-center gap-3 rounded-md px-1 py-2.5 text-left text-[13px] hover:bg-hover">
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{t.asset}</span>
                <span className="block truncate text-xs text-mute">{dateTime(t.closed_at ?? t.opened_at, timezone)} · {BROKERS[t.broker]} · {typeName(t.instrument_type)}{t.direction && ` · ${t.direction === 'up' ? 'Alta' : 'Baixa'}`}</span>
              </span>
              <ResultBadge r={t.result} />
              <span className={cx('tnum w-24 shrink-0 text-right font-medium', tone(t.net_pnl))}>{t.status === 'open' ? of(t.invested, t.currency) : of(t.net_pnl, t.currency, { sign: true })}</span>
            </button>
          </li>
        ))}
      </ul>
      {open && <TradeDialog trade={open} onClose={() => setOpen(null)} />}
    </>
  )
}

/** Resultado de cada corretora, com a conta na moeda dela. */
export function ByBroker({ rows, accounts }: { rows: Dashboard['brokers']; accounts: Dashboard['balance']['accounts'] }) {
  const { fmt, of } = useMoney()
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {accounts.map((a) => {
        const r = rows.find((x) => x.key === a.broker)
        return (
          <div key={a.broker} className="rounded-lg border border-line bg-bg p-3">
            <p className="mb-3 flex items-center justify-between gap-3 text-[13px] font-medium">{a.name}<span className="text-xs font-normal text-mute"><StatusDot status={a.status} /></span></p>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Stat label="Resultado" value={fmt(r?.net ?? 0, { sign: true })} color={tone(r?.net)} /><Stat label="Operações" value={r?.trades ?? 0} sub={r && pct(r.win_rate)} /><Stat label="Saldo disponível" value={of(a.available, a.currency)} />
            </div>
          </div>
        )
      })}
    </div>
  )
}
