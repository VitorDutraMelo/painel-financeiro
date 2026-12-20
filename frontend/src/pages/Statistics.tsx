import { useQuery } from '@tanstack/react-query'
import { ChartNoAxesCombined } from 'lucide-react'
import { useState } from 'react'
import { Heatmap, NetBars, ReturnChart } from '../components/charts'
import { ConnectFirst, PageHeader, PeriodFilter, Stat } from '../components/shared'
import { Alert, Button, Card, cx, Empty, Loadable } from '../components/ui'
import { api } from '../lib/api'
import { useKeep, useMoney, usePeriod } from '../lib/context'
import { BROKERS, day, num, pct, tone, typeName, WEEKDAYS } from '../lib/format'
import type { Row, Statistics as Data } from '../lib/types'

export default function Statistics() {
  const { qs, broker } = usePeriod()
  const keep = useKeep()
  const { fmt } = useMoney()
  const q = useQuery({ queryKey: ['data', 'statistics', broker, qs], queryFn: () => api.get<Data>(`/statistics?${qs}`), placeholderData: keep })
  return (
    <>
      <PageHeader title="Estatísticas" text={q.data && `Amostra: ${q.data.sample} operações encerradas.`}><PeriodFilter /></PageHeader>
      <Loadable q={q}>{(d) => {
        if (!d.currency) return <ConnectFirst />
        if (!d.sample) return <Card><Empty icon={ChartNoAxesCombined} title="Sem operações encerradas neste período" text="Escolha um período maior para analisar seu desempenho." /></Card>
        const s = d.summary
        return (
          <div className="space-y-3">
            <Alert kind={d.sample < 30 ? 'warn' : 'info'}>{d.sample < 30 && 'Amostra pequena: com menos de 30 operações, estes números variam muito. '}{d.warning}</Alert>
            <Card>
              <div className="grid grid-cols-2 gap-x-4 gap-y-5 sm:grid-cols-3 lg:grid-cols-5">
                <Stat label="Expectativa matemática" hint="Resultado médio por operação encerrada." value={fmt(s.expectancy, { sign: true })} color={tone(s.expectancy)} />
                <Stat label="Profit factor" value={s.profit_factor == null ? '—' : num(s.profit_factor)} />
                <Stat label="Relação ganho/perda" hint="Lucro médio dos ganhos dividido pela perda média." value={s.payoff_ratio == null ? '—' : num(s.payoff_ratio)} />
                <Stat label="Valor médio das entradas" value={fmt(s.avg_invested)} />
                <Stat label="Taxa de acerto" value={pct(s.win_rate)} />
                <Stat label="Drawdown absoluto" value={fmt(s.max_drawdown)} />
                <Stat label="Drawdown percentual" hint="Maior queda em relação ao pico da banca no período." value={pct(s.max_drawdown_pct)} />
                <Stat label="Maior sequência de ganhos" value={s.win_streak} />
                <Stat label="Maior sequência de perdas" value={s.loss_streak} />
                <Stat label="Total investido" value={fmt(s.invested)} />
              </div>
            </Card>
            <Card title="Mapa de calor por dia e horário" hint="Horário de encerramento, no seu fuso. Passe o mouse para ver os valores."><Heatmap cells={d.heatmap} /></Card>
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <Card title="Desempenho por horário"><NetBars rows={d.hours} name={(h) => `${h}h`} label="Resultado por horário" /></Card>
              <Card title="Desempenho por dia da semana"><NetBars rows={d.weekdays} name={(w) => WEEKDAYS[w]} label="Resultado por dia da semana" /></Card>
              <Card title="Desempenho por mês"><NetBars rows={d.months} name={(m) => day(`${m}-01`, { month: 'short', year: '2-digit' }).replace('.', '').replace(' de ', '/')} label="Resultado por mês" /></Card>
              <Card title="Evolução da rentabilidade">{s.return_pct != null ? <ReturnChart data={d.days} /> : <Empty title="Banca inicial desconhecida" />}</Card>
            </div>
            <Card title="Ativos, do melhor para o pior" hint="Ordenados pelo resultado histórico no período."><Breakdown rows={d.assets} first="Ativo" /></Card>
            {d.brokers.length > 1 && <Card title="Por corretora"><Breakdown rows={d.brokers.map((b) => ({ ...b, key: BROKERS[b.key] }))} first="Corretora" /></Card>}
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <Card title="Por tipo de operação"><Breakdown rows={d.types.map((t) => ({ ...t, key: typeName(t.key) }))} first="Tipo" /></Card>
              <Card title="Mercado regular e OTC"><Breakdown rows={d.markets} first="Mercado" /></Card>
            </div>
          </div>
        )
      }}</Loadable>
    </>
  )
}

function Breakdown({ rows, first }: { rows: Row[]; first: string }) {
  const { fmt } = useMoney()
  const [all, setAll] = useState(false)
  const many = rows.length > 12
  const shown = all || !many ? rows : [...rows.slice(0, 6), ...rows.slice(-6)]
  return (
    <div className="-mx-1 relative overflow-x-auto">
      <table className="tnum w-full text-[13px] whitespace-nowrap">
        <thead><tr className="text-xs text-mute">{[first, 'Operações', 'Acerto', 'Valor médio', 'Profit factor', 'Resultado'].map((h, i) => <th key={h} scope="col" className={cx('px-1 pb-2 font-normal', i ? 'text-right' : 'text-left')}>{h}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} className="border-t border-line">
              <th scope="row" className="px-1 py-2 text-left font-medium">{r.key}</th>
              <td className="px-1 text-right">{r.trades}</td><td className="px-1 text-right">{pct(r.win_rate)}</td><td className="px-1 text-right">{fmt(r.avg_invested)}</td>
              <td className="px-1 text-right">{r.profit_factor == null ? '—' : num(r.profit_factor)}</td><td className={cx('px-1 text-right font-medium', tone(r.net))}>{fmt(r.net, { sign: true })}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {many && <div className="pt-3 text-center"><Button onClick={() => setAll(!all)}>{all ? 'Mostrar só os 6 melhores e 6 piores' : `Mostrar todos (${rows.length})`}</Button></div>}
    </div>
  )
}
