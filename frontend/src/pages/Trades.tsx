import { useQuery } from '@tanstack/react-query'
import { createColumnHelper, flexRender, getCoreRowModel, useReactTable, type SortingState, type VisibilityState } from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Columns3, Download, Search, SearchX } from 'lucide-react'
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BrokerFilter, Direction, PageHeader, PeriodFilter, ResultBadge, TradeDialog } from '../components/shared'
import { Button, Card, cx, Empty, Input, Loadable, Select, Skeleton, useAction } from '../components/ui'
import { api, query } from '../lib/api'
import { useKeep, useMoney, usePeriod, useUser } from '../lib/context'
import { BROKERS, dateTime, duration, market, tone, typeName } from '../lib/format'
import type { Trade, TradePage } from '../lib/types'

const COLUMNS_KEY = 'colunas'
const DEFAULT_COLUMNS: VisibilityState = { external_id: false, closed_at: false, fees: false }
const LABELS: Record<string, string> = {
  broker: 'Corretora', external_id: 'Identificador', opened_at: 'Abertura', closed_at: 'Encerramento', asset: 'Ativo', instrument_type: 'Tipo',
  direction: 'Direção', invested: 'Investido', returned: 'Retorno', net_pnl: 'Resultado', fees: 'Taxas', duration: 'Duração',
  status: 'Status', is_otc: 'Mercado',
}
const RIGHT = new Set(['invested', 'returned', 'net_pnl', 'fees', 'duration'])
const col = createColumnHelper<Trade>()

export default function Trades() {
  const { qs, broker, brokerQs } = usePeriod()
  const keep = useKeep()
  const { fmt, of } = useMoney()
  const { timezone } = useUser()
  const { busy, run } = useAction()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const deferred = useDeferredValue(search)
  const [filters, setFilters] = useState({ asset: '', instrument_type: '', direction: '', result: '', market: '' })
  const [sorting, setSorting] = useState<SortingState>([{ id: 'opened_at', desc: true }])
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(25)
  const [visible, setVisible] = useState<VisibilityState>(() => {
    try { return JSON.parse(localStorage.getItem(COLUMNS_KEY) ?? '') as VisibilityState } catch { return DEFAULT_COLUMNS }
  })
  useEffect(() => localStorage.setItem(COLUMNS_KEY, JSON.stringify(visible)), [visible])

  // Um dia vindo do calendário (?dia=AAAA-MM-DD) tem prioridade sobre o período global.
  const dayParam = params.get('dia')
  const span = dayParam ? query({ period: 'custom', start: dayParam, end: dayParam, broker }) : qs
  const s = sorting[0]
  const where = `${span}&${query({ search: deferred.trim(), ...filters, sort: s?.id, order: s ? (s.desc ? 'desc' : 'asc') : undefined })}`
  useEffect(() => setPage(1), [where, size])

  const facets = useQuery({ queryKey: ['data', 'facets', broker], queryFn: () => api.get<{ assets: string[]; instrument_types: string[] }>(`/trades/facets?${brokerQs}`) })
  const q = useQuery({ queryKey: ['data', 'trades', broker, where, page, size], queryFn: () => api.get<TradePage>(`/trades?${where}&page=${page}&size=${size}`), placeholderData: keep })
  const [open, setOpen] = useState<Trade | null>(null)

  const columns = useMemo(() => [
    col.accessor('broker', { cell: (c) => BROKERS[c.getValue()] }),
    col.accessor('external_id', { cell: (c) => <span className="block max-w-36 truncate" title={c.getValue()}>{c.getValue()}</span> }),
    col.accessor('opened_at', { cell: (c) => dateTime(c.getValue(), timezone) }),
    col.accessor('closed_at', { cell: (c) => dateTime(c.getValue(), timezone) }),
    col.accessor('asset', { cell: (c) => <span className="font-medium">{c.getValue()}</span> }),
    col.accessor('instrument_type', { cell: (c) => typeName(c.getValue()) }),
    col.accessor('direction', { cell: (c) => <Direction d={c.getValue()} /> }),
    col.accessor('invested', { cell: (c) => of(c.getValue(), c.row.original.currency) }),
    col.accessor('returned', { cell: (c) => of(c.getValue(), c.row.original.currency) }),
    col.accessor('net_pnl', { cell: (c) => <span className={cx('font-medium', tone(c.getValue()))}>{of(c.getValue(), c.row.original.currency, { sign: true })}</span> }),
    col.accessor('fees', { cell: (c) => of(c.getValue(), c.row.original.currency) }),
    col.accessor('duration', { cell: (c) => duration(c.getValue()) }),
    col.accessor('status', { cell: (c) => <ResultBadge r={c.row.original.result} /> }),
    col.accessor('is_otc', { cell: (c) => market(c.getValue()) }),
  ], [of, timezone])
  const table = useReactTable({
    data: q.data?.items ?? [], columns, getCoreRowModel: getCoreRowModel(), manualSorting: true, enableSortingRemoval: false,
    state: { sorting, columnVisibility: visible }, onSortingChange: setSorting, onColumnVisibilityChange: setVisible, getRowId: (r) => r.id,
  })
  const set = (k: keyof typeof filters) => (e: { target: { value: string } }) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  const exportAs = (format: string) => run(format, () => api.download(`/export/trades?${where}&format=${format}`), 'Arquivo gerado.')
  const filtered = !!deferred || Object.values(filters).some(Boolean)
  const clear = () => { setSearch(''); setFilters({ asset: '', instrument_type: '', direction: '', result: '', market: '' }) }

  return (
    <>
      <PageHeader title="Operações" text={dayParam ? <>Mostrando só {dayParam.split('-').reverse().join('/')}. <button type="button" className="text-amber hover:underline" onClick={() => setParams({})}>Voltar ao período</button></> : 'Histórico importado da sua conta real, com a corretora de origem.'}>
        {dayParam ? <BrokerFilter /> : <PeriodFilter />}
        <Button icon={Download} busy={busy === 'csv'} onClick={() => exportAs('csv')}>CSV</Button>
        <Button icon={Download} busy={busy === 'xlsx'} onClick={() => exportAs('xlsx')}>Excel</Button>
      </PageHeader>
      <Card className="!p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-48 flex-1">
            <Search size={14} className="absolute top-1/2 left-3 -translate-y-1/2 text-mute" />
            <Input type="search" aria-label="Pesquisar" placeholder="Ativo ou identificador" className="pl-8" maxLength={80} value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <Select aria-label="Ativo" className="!w-36" value={filters.asset} onChange={set('asset')}><option value="">Todos os ativos</option>{facets.data?.assets.map((a) => <option key={a}>{a}</option>)}</Select>
          <Select aria-label="Tipo" className="!w-36" value={filters.instrument_type} onChange={set('instrument_type')}><option value="">Todos os tipos</option>{facets.data?.instrument_types.map((t) => <option key={t} value={t}>{typeName(t)}</option>)}</Select>
          <Select aria-label="Direção" className="!w-32" value={filters.direction} onChange={set('direction')}><option value="">Direção</option><option value="up">Alta</option><option value="down">Baixa</option></Select>
          <Select aria-label="Resultado" className="!w-32" value={filters.result} onChange={set('result')}><option value="">Resultado</option><option value="win">Ganho</option><option value="loss">Perda</option><option value="draw">Empate</option><option value="open">Aberta</option></Select>
          <Select aria-label="Mercado" className="!w-32" value={filters.market} onChange={set('market')}><option value="">Mercado</option><option value="regular">Regular</option><option value="otc">OTC</option></Select>
          {filtered && <Button variant="plain" onClick={clear}>Limpar</Button>}
          <ColumnMenu visible={visible} set={setVisible} />
        </div>
        <Loadable q={q} fallback={<div className="space-y-2 p-3">{[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-9" />)}</div>}>{(data) => data.total === 0 ? (
          <Empty icon={SearchX} title="Nenhuma operação encontrada" text={filtered ? 'Nada corresponde aos filtros aplicados.' : 'Não há operações neste período.'} action={filtered && <Button onClick={clear}>Limpar filtros</Button>} />
        ) : (
          <>
            <div className={cx('relative overflow-x-auto transition-opacity', q.isPlaceholderData && 'opacity-50')}>
              <table className="tnum w-full text-[13px] whitespace-nowrap">
                <thead><tr className="border-b border-line">
                  {table.getFlatHeaders().map((h) => {
                    const dir = h.column.getIsSorted()
                    return (
                      <th key={h.id} scope="col" aria-sort={dir === 'asc' ? 'ascending' : dir ? 'descending' : 'none'} className={cx('px-3 py-2 text-xs font-normal text-mute', RIGHT.has(h.id) ? 'text-right' : 'text-left')}>
                        <button type="button" onClick={h.column.getToggleSortingHandler()} className="inline-flex items-center gap-1 hover:text-ink">{LABELS[h.id]}{dir === 'asc' ? <ArrowUp size={12} /> : dir && <ArrowDown size={12} />}</button>
                      </th>
                    )
                  })}
                </tr></thead>
                <tbody>
                  {table.getRowModel().rows.map((r) => (
                    <tr key={r.id} tabIndex={0} aria-label={`Ver detalhes de ${r.original.asset}`} onClick={() => setOpen(r.original)} onKeyDown={(e) => e.key === 'Enter' && setOpen(r.original)} className="cursor-pointer border-b border-line/60 last:border-0 hover:bg-hover">
                      {r.getVisibleCells().map((c) => <td key={c.id} className={cx('px-3 py-2.5', RIGHT.has(c.column.id) && 'text-right')}>{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line p-3 text-xs text-mute">
              <span className="tnum">{(data.page - 1) * data.size + 1}–{Math.min(data.page * data.size, data.total)} de {data.total} · {data.net == null ? 'Sem soma: a taxa de câmbio está indisponível' : <>Resultado: <span className={cx('font-medium', tone(data.net))}>{fmt(data.net, { sign: true })}</span></>}</span>
              <div className="flex items-center gap-2">
                <Select aria-label="Linhas por página" className="!h-8 !w-28" value={size} onChange={(e) => setSize(Number(e.target.value))}>{[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n} por página</option>)}</Select>
                <Button className="!h-8 !px-2" aria-label="Página anterior" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={15} /></Button>
                <span className="tnum">{page} / {Math.ceil(data.total / size)}</span>
                <Button className="!h-8 !px-2" aria-label="Próxima página" disabled={page * size >= data.total} onClick={() => setPage(page + 1)}><ChevronRight size={15} /></Button>
              </div>
            </footer>
          </>
        )}</Loadable>
      </Card>
      {open && <TradeDialog trade={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function ColumnMenu({ visible, set }: { visible: VisibilityState; set: (v: VisibilityState) => void }) {
  const ref = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const close = (e: Event) => {
      if (ref.current?.open && (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current.contains(e.target as Node))) ref.current.open = false
    }
    document.addEventListener('pointerdown', close); document.addEventListener('keydown', close)
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', close) }
  }, [])
  const shown = Object.keys(LABELS).filter((k) => visible[k] !== false)
  return (
    <details ref={ref} className="relative">
      <summary className="flex h-9 list-none items-center gap-2 rounded-lg border border-line bg-card px-3 text-[13px] hover:bg-hover [&::-webkit-details-marker]:hidden"><Columns3 size={15} />Colunas</summary>
      <div className="absolute right-0 z-20 mt-1 w-48 rounded-lg border border-line bg-bg p-2 shadow-2xl">
        {Object.entries(LABELS).map(([k, label]) => (
          <label key={k} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-[13px] hover:bg-hover">
            <input type="checkbox" className="accent-amber" checked={visible[k] !== false} disabled={shown.length === 1 && shown[0] === k} onChange={(e) => set({ ...visible, [k]: e.target.checked })} />{label}
          </label>
        ))}
      </div>
    </details>
  )
}
