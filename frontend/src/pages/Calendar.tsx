import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { BrokerFilter, ConnectFirst, PageHeader, Stat, TradeList } from '../components/shared'
import { Button, Card, cx, Dialog, Empty, Loadable } from '../components/ui'
import { api } from '../lib/api'
import { useKeep, useMoney, usePeriod, useUser } from '../lib/context'
import { day, num, pct, todayIn, tone, WEEKDAYS } from '../lib/format'
import type { Calendar as Data, CalendarDay, TradePage } from '../lib/types'

const shift = (month: string, by: number) => {
  const [y, m] = month.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1 + by, 1)).toISOString().slice(0, 7)
}

export default function Calendar() {
  const { broker, brokerQs } = usePeriod()
  const keep = useKeep()
  const { fmt } = useMoney()
  const today = todayIn(useUser().timezone)
  const [params, setParams] = useSearchParams()
  const asked = params.get('mes')
  const month = asked && /^20\d\d-(0[1-9]|1[0-2])$/.test(asked) ? asked : today.slice(0, 7)
  const go = (m: string) => setParams({ mes: m })
  const [selected, setSelected] = useState<CalendarDay | null>(null)
  const q = useQuery({ queryKey: ['data', 'calendar', broker, month], queryFn: () => api.get<Data>(`/calendar?month=${month}&${brokerQs}`), placeholderData: keep })
  return (
    <>
      <PageHeader title="Calendário" text="Resultado por dia de encerramento das operações.">
        <BrokerFilter />
        <Button aria-label="Mês anterior" className="!px-2" onClick={() => go(shift(month, -1))}><ChevronLeft size={16} /></Button>
        <span aria-live="polite" className="w-36 text-center text-[13px] font-medium first-letter:uppercase">{day(`${month}-01`, { month: 'long', year: 'numeric' })}</span>
        <Button aria-label="Próximo mês" className="!px-2" disabled={month >= today.slice(0, 7)} onClick={() => go(shift(month, 1))}><ChevronRight size={16} /></Button>
        <Button disabled={month === today.slice(0, 7)} onClick={() => setParams({})}>Mês atual</Button>
      </PageHeader>
      <Loadable q={q}>{(c) => !c.currency ? <ConnectFirst /> : (
        <div className={cx('space-y-3 transition-opacity', q.isPlaceholderData && 'opacity-60')}>
          <Card>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              <Stat label="Resultado do mês" value={fmt(c.summary.net, { sign: true })} color={tone(c.summary.net)} />
              <Stat label="Operações" value={c.summary.trades} />
              <Stat label="Taxa de acerto" value={pct(c.summary.win_rate)} />
              <Stat label="Profit factor" value={c.summary.profit_factor == null ? '—' : num(c.summary.profit_factor)} />
              <Stat label="Dias positivos" value={c.positive_days} />
              <Stat label="Dias negativos" value={c.negative_days} />
            </div>
          </Card>
          <Card className="!p-2 sm:!p-3">
            <div className="grid grid-cols-7 gap-1 sm:gap-1.5 lg:grid-cols-[repeat(7,minmax(0,1fr))_7.5rem]">
              {WEEKDAYS.map((w) => <div key={w} className="pb-1 text-center text-xs text-mute">{w}</div>)}
              <div className="hidden pb-1 text-center text-xs text-mute lg:block">Semana</div>
              {c.weeks.map((w) => [
                ...w.days.map((d) => <Cell key={d.date} d={d} today={today} onSelect={() => setSelected(d)} />),
                <div key={w.start} className="tnum col-span-7 mb-2 flex items-center justify-between rounded-lg px-2 py-1 text-xs text-mute lg:col-span-1 lg:mb-0 lg:flex-col lg:justify-center lg:border lg:border-line">
                  <span className="lg:hidden">Total da semana</span>
                  <span className={cx('font-medium', tone(w.net))}>{fmt(w.net, { sign: true })}</span><span>{w.trades} op.</span>
                </div>,
              ])}
            </div>
            <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-mute">
              {[['bg-up', 'Lucrativo'], ['bg-down', 'Negativo'], ['bg-ink', 'Resultado zero'], ['bg-line', 'Sem operações']].map(([b, l]) => <span key={l} className="flex items-center gap-1.5"><span className={cx('size-2 rounded-full', b)} />{l}</span>)}
              <span>Os totais semanais incluem os dias dos meses vizinhos.</span>
            </p>
          </Card>
        </div>
      )}</Loadable>
      {selected && <DayPanel d={selected} onClose={() => setSelected(null)} />}
    </>
  )
}

function Cell({ d, today, onSelect }: { d: CalendarDay; today: string; onSelect: () => void }) {
  const { fmt } = useMoney()
  const label = `${day(d.date)}: ${d.trades ? `${fmt(d.net, { sign: true })}, ${d.trades} operações, ${d.wins} ganhos, ${d.losses} perdas` : 'sem operações'}`
  return (
    <button type="button" aria-label={label} disabled={!d.trades} onClick={onSelect} className={cx(
      'tnum flex min-h-16 min-w-0 flex-col rounded-lg border p-1 text-left transition-colors sm:min-h-24 sm:p-2',
      !d.in_month && 'opacity-35', d.date === today && 'ring-1 ring-amber',
      !d.trades ? 'border-transparent bg-bg/60 text-mute/60' : d.net > 0 ? 'border-up/25 bg-up/10 hover:bg-up/20' : d.net < 0 ? 'border-down/25 bg-down/10 hover:bg-down/20' : 'border-mute/40 bg-line/60 hover:bg-line')}>
      <span className="text-xs text-mute">{Number(d.date.slice(8))}</span>
      {d.trades > 0 && (
        <span className="mt-auto block w-full min-w-0">
          <span className={cx('block truncate text-[10px] font-semibold tracking-tight sm:hidden', tone(d.net))}>{fmt(d.net, { compact: true, sign: true }).replace(/^([+\-−]?)\D+/, '$1')}</span>
          <span className={cx('hidden truncate text-[13px] font-semibold sm:block', tone(d.net))}>{fmt(d.net, { sign: true })}</span>
          <span className="hidden truncate text-[11px] text-mute sm:block">{d.trades} op. · {d.wins}G {d.losses}P</span>
        </span>
      )}
    </button>
  )
}

function DayPanel({ d, onClose }: { d: CalendarDay; onClose: () => void }) {
  const { broker, brokerQs } = usePeriod()
  const { fmt } = useMoney()
  const q = useQuery({ queryKey: ['data', 'day', broker, d.date], queryFn: () => api.get<TradePage>(`/trades?period=custom&start=${d.date}&end=${d.date}&size=100&${brokerQs}`) })
  return (
    <Dialog side title={day(d.date, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })} onClose={onClose}>
      <div className="mb-3 grid grid-cols-4 gap-3 rounded-lg border border-line bg-bg p-3">
        <Stat label="Resultado" value={fmt(d.net, { sign: true })} color={tone(d.net)} /><Stat label="Operações" value={d.trades} /><Stat label="Ganhos" value={d.wins} /><Stat label="Perdas" value={d.losses} />
      </div>
      <Loadable q={q}>{(t) => t.items.length ? (
        <>
          <TradeList items={t.items} />
          {t.total > t.items.length && <p className="pt-3 text-center text-[13px] text-mute">Mostrando 100 de {t.total}. <Link className="text-amber hover:underline" to={`/operacoes?dia=${d.date}`}>Ver todas</Link></p>}
        </>
      ) : <Empty title="Sem operações neste dia" />}</Loadable>
    </Dialog>
  )
}
