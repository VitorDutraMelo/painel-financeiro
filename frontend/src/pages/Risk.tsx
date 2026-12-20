import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, TriangleAlert } from 'lucide-react'
import { PageHeader } from '../components/shared'
import { Alert, Button, Card, cx, Field, Input, Loadable, useAction } from '../components/ui'
import { api } from '../lib/api'
import { money, num } from '../lib/format'
import type { Risk as Data, RiskItem } from '../lib/types'

const META: Record<string, { label: string; count?: boolean; hint?: string }> = {
  daily_profit_goal: { label: 'Meta diária de lucro' },
  daily_loss_limit: { label: 'Limite diário de perdas' },
  weekly_loss_limit: { label: 'Limite semanal de perdas', hint: 'De segunda a domingo.' },
  monthly_loss_limit: { label: 'Limite mensal de perdas' },
  consecutive_losses_limit: { label: 'Perdas consecutivas', count: true },
  exposure_limit: { label: 'Exposição financeira', hint: 'Soma investida em operações abertas.' },
  daily_trades_limit: { label: 'Operações por dia', count: true },
}

export default function Risk() {
  const client = useQueryClient()
  const { busy, run } = useAction()
  const q = useQuery({ queryKey: ['data', 'risk'], queryFn: () => api.get<Data>('/risk') })
  return (
    <>
      <PageHeader title="Gerenciamento de risco" text="Avisos para ajudar no seu controle. Valem para todas as corretoras somadas. Nada é executado nelas." />
      <Loadable q={q}>{(d) => (
        <div className="grid items-start grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <Card title="Situação agora">
            {!d.exposure_known && d.items.some((i) => i.key === 'exposure_limit' && i.target) && <div className="mb-3"><Alert kind="warn">A corretora não informou as operações abertas, então a exposição pode estar incompleta.</Alert></div>}
            <ul className="space-y-5">{d.items.map((i) => <Progress key={i.key} item={i} currency={d.currency} />)}</ul>
          </Card>
          <Card title="Metas e limites">
            <form key={JSON.stringify(d.items.map((i) => i.target))} className="space-y-4" onSubmit={(e) => {
              e.preventDefault()
              const data = Object.fromEntries([...new FormData(e.currentTarget)].map(([k, v]) => [k, v === '' ? null : Number(v)]))
              run('save', async () => { client.setQueryData(['data', 'risk'], await api.put<Data>('/risk', data)); client.invalidateQueries({ queryKey: ['notices'] }) }, 'Limites salvos.')
            }}>
              <div className="grid gap-4 sm:grid-cols-2">
                {d.items.map((i) => (
                  <Field key={i.key} label={`${META[i.key].label}${META[i.key].count || !d.currency ? '' : ` (${d.currency})`}`} hint={META[i.key].hint}>
                    <Input name={i.key} type="number" inputMode="decimal" min={META[i.key].count ? 1 : 0.01} max={META[i.key].count ? 10000 : undefined} step={META[i.key].count ? 1 : 0.01} defaultValue={i.target ?? ''} placeholder="Sem limite" />
                  </Field>
                ))}
              </div>
              <p className="text-xs text-mute">Deixe em branco para desativar. {d.currency ? `Os valores são em ${d.currency}${d.fx.length ? ', com as outras contas convertidas pela taxa do dia' : ''}.` : 'Os valores usam a moeda da primeira conta conectada.'}</p>
              <Button type="submit" variant="primary" busy={busy === 'save'}>Salvar</Button>
            </form>
          </Card>
        </div>
      )}</Loadable>
    </>
  )
}

function Progress({ item: i, currency }: { item: RiskItem; currency: string | null }) {
  const meta = META[i.key]
  const show = (v: number) => (meta.count ? num(v, 0) : money(v, currency))
  const p = Math.min(i.pct ?? 0, 100)
  const goal = i.kind === 'goal'
  return (
    <li>
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3 text-[13px]">
        <span>{meta.label}</span>
        <span className="tnum text-mute"><span className="font-medium text-ink">{show(i.current)}</span>{i.target != null ? ` de ${show(i.target)}` : ' · sem limite definido'}</span>
      </div>
      <div role="progressbar" aria-label={meta.label} aria-valuenow={Math.round(p)} aria-valuemin={0} aria-valuemax={100} className="h-1.5 overflow-hidden rounded-full bg-line">
        <div className={cx('h-full rounded-full transition-[width] duration-500', goal ? 'bg-up' : i.reached ? 'bg-down' : 'bg-amber')} style={{ width: `${p}%` }} />
      </div>
      {i.reached && <p className={cx('mt-1.5 flex items-center gap-1.5 text-xs', goal ? 'text-up' : 'text-down')}>{goal ? <CircleCheck size={13} /> : <TriangleAlert size={13} />}{goal ? 'Meta atingida' : 'Limite atingido'}</p>}
    </li>
  )
}
