import { useQuery } from '@tanstack/react-query'
import { ChartLine } from 'lucide-react'
import { Link } from 'react-router-dom'
import { AssetBars, BankChart, CumulativeChart, DailyChart, Distribution, ReturnChart } from '../components/charts'
import { ByBroker, ConnectFirst, PageHeader, PeriodFilter, Stat, TradeList } from '../components/shared'
import { Card, Empty, Loadable } from '../components/ui'
import { api } from '../lib/api'
import { useKeep, useMoney, usePeriod } from '../lib/context'
import { ago, num, pct, tone } from '../lib/format'
import type { Dashboard, TradePage } from '../lib/types'

const NoTrades = () => <Empty icon={ChartLine} title="Sem operações encerradas neste período" text="Escolha outro período no filtro acima." />

export default function Overview() {
  const { qs, broker } = usePeriod()
  const keep = useKeep()
  const { fmt } = useMoney()
  const q = useQuery({ queryKey: ['data', 'dashboard', broker, qs], queryFn: () => api.get<Dashboard>(`/dashboard?${qs}`), placeholderData: keep })
  const recent = useQuery({ queryKey: ['data', 'recent', broker, qs], queryFn: () => api.get<TradePage>(`/trades?${qs}&size=8`), placeholderData: keep })
  return (
    <>
      <PageHeader title="Visão geral" text={q.data?.balance.last_sync_at ? `Última sincronização ${ago(q.data.balance.last_sync_at)}` : undefined}><PeriodFilter /></PageHeader>
      <Loadable q={q}>{({ summary: s, balance: b, days, bank, assets, flows, brokers }) => {
        if (b.total == null) return <ConnectFirst />
        const any = s.trades > 0
        const unknown = 'Não informado'
        return (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Card><Stat large label="Saldo da banca" hint="Saldo disponível mais o valor investido em operações abertas, lido na corretora. Com mais de uma conta, é a soma delas." value={fmt(b.total)} sub={`Disponível: ${fmt(b.available)}`} /></Card>
              <Card><Stat large label="Lucro líquido" hint="Só operações encerradas no período. Depósitos e retiradas não entram." value={fmt(s.net, { sign: true })} color={tone(s.net)} sub={`${s.trades} operações encerradas`} /></Card>
              <Card><Stat large label="Rentabilidade" hint="Lucro líquido dividido pela banca no início do período mais os depósitos registrados." value={pct(s.return_pct, true)} color={tone(s.return_pct)} sub="Sobre a banca inicial" /></Card>
              <Card><Stat large label="Taxa de acerto" hint="Ganhos divididos por ganhos mais perdas. Empates ficam de fora." value={pct(s.win_rate)} sub={`${s.wins} ganhos · ${s.losses} perdas`} /></Card>
            </div>

            {b.accounts.length > 1 && <Card title="Por corretora"><ByBroker rows={brokers} accounts={b.accounts} /></Card>}

            <Card title="Evolução da banca" hint="Dias com sincronização usam o saldo medido na corretora. Os anteriores são reconstruídos a partir dos resultados e das movimentações registradas."
              action={<span className="text-xs text-mute">Depósitos {fmt(flows.deposits)} · Retiradas {fmt(flows.withdrawals)}</span>}>
              <BankChart data={bank} />
            </Card>

            <Card>
              <div className="grid grid-cols-2 gap-x-4 gap-y-5 sm:grid-cols-3 lg:grid-cols-5">
                <Stat label="Lucro bruto" value={fmt(s.gross_profit)} />
                <Stat label="Perda bruta" value={fmt(s.gross_loss)} />
                <Stat label="Profit factor" hint="Lucro bruto dividido pela perda bruta. Acima de 1, o período foi lucrativo." value={s.profit_factor == null ? '—' : num(s.profit_factor)} />
                <Stat label="Drawdown máximo" hint="Maior queda acumulada, do pico até o ponto mais baixo seguinte." value={fmt(s.max_drawdown)} sub={pct(s.max_drawdown_pct)} />
                <Stat label="Em andamento" hint="Operações abertas agora. O resultado delas ainda não foi realizado." value={b.open_count ?? unknown} sub={b.open_invested ? `${fmt(b.open_invested)} investidos` : undefined} />
                <Stat label="Maior sequência de ganhos" value={s.win_streak} />
                <Stat label="Maior sequência de perdas" value={s.loss_streak} />
                <Stat label="Valor médio investido" value={fmt(s.avg_invested)} />
                <Stat label="Lucro médio (ganhos)" value={fmt(s.avg_win)} />
                <Stat label="Perda média (perdas)" value={fmt(s.avg_loss)} />
              </div>
            </Card>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <Card title="Lucros e perdas por dia">{any ? <DailyChart data={days} /> : <NoTrades />}</Card>
              <Card title="Resultado acumulado">{any ? <CumulativeChart data={days} /> : <NoTrades />}</Card>
            </div>
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
              <Card title="Distribuição de resultados">{any ? <Distribution s={s} /> : <NoTrades />}</Card>
              <Card title="Desempenho por ativo" hint="Os 8 ativos com maior impacto no resultado. A lista completa está em Estatísticas.">{any ? <AssetBars rows={assets} /> : <NoTrades />}</Card>
              <Card title="Histórico de rentabilidade">{any && s.return_pct != null ? <ReturnChart data={days} /> : <NoTrades />}</Card>
            </div>
            <Card title="Operações recentes" action={<Link to="/operacoes" className="text-xs text-amber hover:underline">Ver todas</Link>}>
              <Loadable q={recent}>{(t) => (t.items.length ? <TradeList items={t.items} /> : <NoTrades />)}</Loadable>
            </Card>
          </div>
        )
      }}</Loadable>
    </>
  )
}
