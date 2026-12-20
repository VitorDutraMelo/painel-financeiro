import { useQuery } from '@tanstack/react-query'
import { FileSpreadsheet, FileText, Table2 } from 'lucide-react'
import { useState } from 'react'
import { ConnectFirst, PageHeader, PeriodFilter, Stat } from '../components/shared'
import { CumulativeChart } from '../components/charts'
import { Button, Card, Empty, Loadable, Segmented, useAction } from '../components/ui'
import { api } from '../lib/api'
import { useKeep, useMoney, usePeriod } from '../lib/context'
import { day, num, pct, tone } from '../lib/format'
import type { Dashboard } from '../lib/types'

const GROUPS = { day: 'Diário', week: 'Semanal', month: 'Mensal', year: 'Anual' }
const FORMATS = [
  ['pdf', 'PDF', 'Indicadores, gráficos, resumo e operações, pronto para imprimir.', FileText],
  ['xlsx', 'Excel', 'Planilha com abas de indicadores, resumo, gráficos e operações.', FileSpreadsheet],
  ['csv', 'CSV', 'Dados em texto, para usar em outras ferramentas.', Table2],
] as const

export default function Reports() {
  const { qs, broker } = usePeriod()
  const keep = useKeep()
  const { original } = useMoney()
  const { busy, run } = useAction()
  const [by, setBy] = useState<keyof typeof GROUPS>('day')
  const q = useQuery({ queryKey: ['data', 'dashboard', broker, qs], queryFn: () => api.get<Dashboard>(`/dashboard?${qs}`), placeholderData: keep })
  return (
    <>
      <PageHeader title="Relatórios" text="Escolha o período e o agrupamento do resumo."><PeriodFilter /><Segmented label="Agrupamento" value={by} options={GROUPS} onChange={setBy} /></PageHeader>
      <Loadable q={q}>{({ summary: s, range, balance, days }) => balance.total == null ? <ConnectFirst /> : (
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {FORMATS.map(([format, name, text, Icon]) => (
              <Card key={format} className="flex flex-col">
                <Icon size={20} strokeWidth={1.5} className="text-amber" />
                <h2 className="mt-3 text-sm font-medium">{name}</h2>
                <p className="mt-1 mb-4 flex-1 text-[13px] text-mute">{text}</p>
                <Button variant={format === 'pdf' ? 'primary' : 'ghost'} busy={busy === format} onClick={() => run(format, () => api.download(`/reports?${qs}&by=${by}&format=${format}`), 'Relatório gerado.')}>Gerar {name}</Button>
              </Card>
            ))}
          </div>
          <Card title="Prévia" action={<span className="text-xs text-mute">{range.start ? `${day(range.start)} a ${day(range.end)}` : 'Todo o histórico'}</span>}>
            <div className="mb-5 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              <Stat label="Lucro líquido" value={original(s.net, { sign: true })} color={tone(s.net)} /><Stat label="Operações" value={s.trades} /><Stat label="Taxa de acerto" value={pct(s.win_rate)} />
              <Stat label="Profit factor" value={s.profit_factor == null ? '—' : num(s.profit_factor)} /><Stat label="Drawdown máximo" value={original(s.max_drawdown)} /><Stat label="Rentabilidade" value={pct(s.return_pct, true)} />
            </div>
            {s.trades ? <CumulativeChart data={days} /> : <Empty title="Sem operações encerradas neste período" text="O relatório será gerado sem operações." />}
          </Card>
          <p className="text-xs text-mute">Os arquivos usam {balance.currency} e mostram a corretora de cada operação.{balance.accounts.some((a) => a.currency !== balance.currency) && ' Contas em outra moeda são convertidas, e a taxa usada aparece no arquivo.'} Resultados passados não garantem desempenho futuro.</p>
        </div>
      )}</Loadable>
    </>
  )
}
