import type { ReactNode } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useMoney } from '../lib/context'
import { day, num, pct, tone, WEEKDAYS } from '../lib/format'
import type { Day, Performance, Row, Statistics, Summary } from '../lib/types'
import { cx } from './ui'

const AMBER = '#F59E0B', UP = '#22C55E', DOWN = '#EF4444', LINE = '#27272A', MUTE = '#A1A1AA'
const axis = { stroke: MUTE, tick: { fill: MUTE, fontSize: 11 }, tickLine: false, axisLine: false } as const
const shortDay = (d: string) => day(d, { day: '2-digit', month: 'short' }).replace('.', '')

function Box({ title, rows }: { title: string; rows: [string, ReactNode, string?][] }) {
  return (
    <div className="rounded-lg border border-line bg-bg px-3 py-2 text-xs shadow-xl">
      <p className="mb-1 text-mute">{title}</p>
      {rows.map(([k, v, c]) => <p key={k} className="flex justify-between gap-5"><span className="text-mute">{k}</span><span className={cx('tnum font-medium', c)}>{v}</span></p>)}
    </div>
  )
}
// O Recharts entrega o registro original em payload[0].payload
const tip = <T,>(render: (d: T) => ReactNode) => ({ active, payload }: { active?: boolean; payload?: readonly { payload?: T }[] }) =>
  active && payload?.[0]?.payload ? render(payload[0].payload) : null

function Frame({ height, label, children }: { height: number; label: string; children: ReactNode }) {
  return <div role="img" aria-label={label} style={{ height }}><ResponsiveContainer width="100%" height="100%">{children as never}</ResponsiveContainer></div>
}

function Trend<T extends { date: string }>({ data, field, height, format, tooltip, label, zero }: {
  data: T[]; field: keyof T & string; height: number; format: (v: number) => string
  tooltip: (d: T) => ReactNode; label: string; zero?: boolean
}) {
  const id = `g-${field}`
  return (
    <Frame height={height} label={label}>
      <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={AMBER} stopOpacity={0.35} /><stop offset="1" stopColor={AMBER} stopOpacity={0.02} /></linearGradient></defs>
        <CartesianGrid stroke={LINE} vertical={false} />
        <XAxis dataKey="date" {...axis} tickFormatter={shortDay} minTickGap={36} />
        <YAxis {...axis} width={64} tickFormatter={format} domain={zero ? undefined : ['auto', 'auto']} />
        {zero && <ReferenceLine y={0} stroke={MUTE} strokeOpacity={0.5} />}
        <Tooltip content={tip(tooltip)} cursor={{ stroke: MUTE, strokeOpacity: 0.4 }} />
        <Area type="monotone" dataKey={(d: T) => d[field] as number} stroke={AMBER} strokeWidth={2} fill={`url(#${id})`} dot={data.length === 1 ? { r: 4, fill: AMBER } : false} activeDot={{ r: 4, fill: AMBER, stroke: '#18181B', strokeWidth: 2 }} animationDuration={400} connectNulls />
      </AreaChart>
    </Frame>
  )
}

export function BankChart({ data, height = 260 }: { data: Performance['bank']; height?: number }) {
  const { fmt } = useMoney()
  return <Trend data={data} field="value" height={height} label="Evolução da banca por dia" format={(v) => fmt(v, { compact: true })}
    tooltip={(d) => <Box title={day(d.date)} rows={[['Banca', fmt(d.value)], ['Origem', d.measured ? 'Medida na corretora' : 'Reconstruída']]} />} />
}
export function CumulativeChart({ data, height = 200 }: { data: Day[]; height?: number }) {
  const { fmt } = useMoney()
  return <Trend zero data={data} field="cumulative" height={height} label="Resultado acumulado no período" format={(v) => fmt(v, { compact: true })}
    tooltip={(d) => <Box title={day(d.date)} rows={[['Acumulado', fmt(d.cumulative, { sign: true }), tone(d.cumulative)]]} />} />
}
export function ReturnChart({ data, height = 200 }: { data: Day[]; height?: number }) {
  return <Trend zero data={data} field="return_pct" height={height} label="Rentabilidade acumulada no período" format={(v) => `${num(v, 1)}%`}
    tooltip={(d) => <Box title={day(d.date)} rows={[['Rentabilidade', pct(d.return_pct, true), tone(d.return_pct)]]} />} />
}

/** Barras acima/abaixo do zero: a posição indica ganho ou perda, além da cor. */
export function NetBars<K extends string | number>({ rows, name, height = 200, label }:
  { rows: (Pick<Row<K>, 'trades' | 'net' | 'wins' | 'losses'> & { key: K })[]; name: (k: K) => string; height?: number; label: string }) {
  const { fmt } = useMoney()
  return (
    <Frame height={height} label={label}>
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={LINE} vertical={false} />
        <XAxis dataKey="key" {...axis} tickFormatter={name} minTickGap={12} />
        <YAxis {...axis} width={64} tickFormatter={(v) => fmt(v, { compact: true })} />
        <ReferenceLine y={0} stroke={MUTE} strokeOpacity={0.5} />
        <Tooltip cursor={{ fill: '#fff', fillOpacity: 0.04 }} content={tip<(typeof rows)[number]>((d) => (
          <Box title={name(d.key)} rows={[['Resultado', fmt(d.net, { sign: true }), tone(d.net)], ['Operações', d.trades], ['Ganhos / perdas', `${d.wins} / ${d.losses}`]]} />))} />
        <Bar dataKey="net" maxBarSize={26} radius={4} animationDuration={400}>
          {rows.map((r) => <Cell key={r.key} fill={r.net >= 0 ? UP : DOWN} fillOpacity={0.8} />)}
        </Bar>
      </BarChart>
    </Frame>
  )
}
export const DailyChart = ({ data, height }: { data: Day[]; height?: number }) =>
  <NetBars rows={data.map((d) => ({ ...d, key: d.date }))} name={shortDay} height={height} label="Lucros e perdas por dia" />

export function Distribution({ s }: { s: Summary }) {
  const parts = [['Vencedoras', s.wins, 'bg-up'], ['Perdedoras', s.losses, 'bg-down'], ['Empates', s.draws, 'bg-mute']] as const
  return (
    <div className="space-y-4">
      <div className="flex h-9 gap-0.5 overflow-hidden rounded-lg" aria-hidden>
        {parts.filter((p) => p[1] > 0).map(([k, v, c]) => <div key={k} className={cx(c, 'opacity-80')} style={{ flexGrow: v }} />)}
      </div>
      <ul className="space-y-2.5">
        {parts.map(([k, v, c]) => (
          <li key={k} className="flex items-center gap-2 text-[13px]">
            <span className={cx('size-2 rounded-full', c)} /><span className="text-mute">{k}</span>
            <span className="tnum ml-auto font-medium">{v}</span>
            <span className="tnum w-16 text-right text-mute">{s.trades ? pct((v / s.trades) * 100) : '—'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Barras horizontais a partir do centro: perdas à esquerda, ganhos à direita. */
export function AssetBars({ rows }: { rows: Row[] }) {
  const { fmt } = useMoney()
  const max = Math.max(...rows.map((r) => Math.abs(r.net)), 0.01)
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.key} className="grid grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-3 text-[13px]" title={`${r.trades} operações · acerto ${pct(r.win_rate)}`}>
          <span className="truncate">{r.key}</span>
          <span className="relative h-2" aria-hidden>
            <span className="absolute inset-y-[-3px] left-1/2 w-px bg-line" />
            <span className={cx('absolute inset-y-0 rounded-sm opacity-80', r.net >= 0 ? 'left-1/2 bg-up' : 'right-1/2 bg-down')} style={{ width: `${(Math.abs(r.net) / max) * 50}%` }} />
          </span>
          <span className={cx('tnum w-24 text-right', tone(r.net))}>{fmt(r.net, { sign: true })}</span>
        </li>
      ))}
    </ul>
  )
}

export function Heatmap({ cells }: { cells: Statistics['heatmap'] }) {
  const { fmt } = useMoney()
  const map = new Map(cells.map((c) => [`${c.weekday}-${c.hour}`, c]))
  const max = Math.max(...cells.map((c) => Math.abs(c.net)), 0.01)
  return (
    <div className="relative overflow-x-auto pb-1">
      <table className="w-full min-w-[680px] border-separate border-spacing-0.5 text-[11px]">
        <caption className="sr-only">Resultado líquido por dia da semana e horário de encerramento</caption>
        <thead><tr><td />{Array.from({ length: 24 }, (_, h) => <th key={h} scope="col" className="font-normal text-mute">{h}h</th>)}</tr></thead>
        <tbody>
          {WEEKDAYS.map((w, i) => (
            <tr key={w}>
              <th scope="row" className="pr-2 text-left font-normal text-mute">{w}</th>
              {Array.from({ length: 24 }, (_, h) => {
                const c = map.get(`${i}-${h}`)
                const text = c ? `${w}, ${h}h: ${fmt(c.net, { sign: true })} em ${c.trades} operações, acerto ${pct(c.win_rate)}` : `${w}, ${h}h: sem operações`
                const a = c ? 0.2 + 0.75 * (Math.abs(c.net) / max) : 0
                return (
                  <td key={h} title={text} className="h-7 rounded text-center" style={{ background: !c ? '#1f1f23' : c.net > 0 ? `rgb(34 197 94 / ${a})` : c.net < 0 ? `rgb(239 68 68 / ${a})` : '#52525b' }}>
                    <span className="sr-only">{text}</span>
                    {c && <span aria-hidden className="font-medium text-white">{c.net > 0 ? '+' : c.net < 0 ? '−' : '='}</span>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
