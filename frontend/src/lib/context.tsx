import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { createContext, use, useCallback, useMemo, useState, type ReactNode } from 'react'
import { api, ApiError, query, setCsrf, setTermsRequired, setUnauthorized } from './api'
import { BROKERS, money } from './format'
import type { Broker, Connection, Fx, User } from './types'

// ---------- sessão ----------
/** Troca o usuário e descarta os dados em memória do anterior. */
export function switchUser(client: QueryClient, user: User | null) {
  client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
  setCsrf(user?.csrf_token ?? '')
  client.setQueryData(['me'], user)
}
export function useSession() {
  const client = useQueryClient()
  setUnauthorized(() => switchUser(client, null))
  setTermsRequired(() => client.invalidateQueries({ queryKey: ['me'] }))
  return useQuery({
    queryKey: ['me'], staleTime: Infinity, retry: 1,
    queryFn: async () => {
      try {
        const user = await api.get<User>('/auth/me')
        setCsrf(user.csrf_token)
        return user
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null
        throw e
      }
    },
  })
}
/** Só pode ser usado nas telas internas, onde a sessão já existe. */
export function useUser(): User {
  return useSession().data as User
}

// ---------- conexões ----------
/** Uma posição por corretora, conectada ou não. */
export const useConnections = () =>
  useQuery({ queryKey: ['connection'], queryFn: () => api.get<Connection[]>('/connections'),
    // Durante o vínculo e a primeira importação, a tela acompanha de perto.
    refetchInterval: (q) => q.state.data?.some((c) => c.mode && (!c.last_sync_at || c.pending_command)) ? 4_000 : 15_000 })

// ---------- filtros globais: período e corretora ----------
export const PERIODS = {
  today: 'Hoje', yesterday: 'Ontem', '7d': 'Últimos 7 dias', '30d': 'Últimos 30 dias', month: 'Mês atual',
  last_month: 'Mês anterior', year: 'Ano atual', all: 'Todo o histórico', custom: 'Personalizado',
} as const
export interface PeriodValue { period: keyof typeof PERIODS; start?: string; end?: string }
interface PeriodCtx {
  value: PeriodValue; set: (v: PeriodValue) => void
  /** Vazio = todas as corretoras, somadas. */
  broker: Broker | ''; setBroker: (b: Broker | '') => void
  qs: string; brokerQs: string
}
const PeriodContext = createContext<PeriodCtx>(null!)
export const usePeriod = () => use(PeriodContext)
const KEY = 'periodo', BROKER_KEY = 'corretora'

export function PeriodProvider({ children }: { children: ReactNode }) {
  const [value, setValue] = useState<PeriodValue>(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(KEY) ?? '') as PeriodValue
      if (saved.period in PERIODS) return saved
    } catch { /* primeiro acesso */ }
    return { period: '30d' }
  })
  const [chosen, setChosen] = useState(() => sessionStorage.getItem(BROKER_KEY) ?? '')
  // O filtro só vale enquanto houver mais de uma corretora com dados.
  const several = (useConnections().data?.filter((c) => c.currency).length ?? 2) > 1
  const broker: Broker | '' = several && chosen in BROKERS ? chosen as Broker : ''
  const set = useCallback((v: PeriodValue) => { sessionStorage.setItem(KEY, JSON.stringify(v)); setValue(v) }, [])
  const setBroker = useCallback((b: Broker | '') => { sessionStorage.setItem(BROKER_KEY, b); setChosen(b) }, [])
  const ctx = useMemo(() => ({ value, set, broker, setBroker, qs: query({ ...value, broker }), brokerQs: query({ broker }) }), [value, set, broker, setBroker])
  return <PeriodContext value={ctx}>{children}</PeriodContext>
}

/** Mantém a tela ao trocar de período, mas não de corretora (3º item da chave): a moeda pode ser outra. */
export function useKeep() {
  const { broker } = usePeriod()
  return <T,>(previous: T | undefined, q?: { queryKey: readonly unknown[] }) => (q?.queryKey[2] === broker ? previous : undefined)
}

// ---------- moeda de exibição ----------
type Opts = { sign?: boolean; compact?: boolean }
type Fmt = (v: number | null | undefined, opts?: Opts) => string
interface MoneyCtx {
  /** Valor na moeda dos resultados, convertido para a de exibição. */
  fmt: Fmt; original: Fmt
  /** Valor de uma operação ou conta: se for de outra moeda, aparece nela, sem conversão. */
  of: (v: number | null | undefined, currency: string | null, opts?: Opts) => string
  currency: string | null; fx: Fx | undefined
}
const MoneyContext = createContext<MoneyCtx>(null!)
export const useMoney = () => use(MoneyContext)

export function MoneyProvider({ children }: { children: ReactNode }) {
  const user = useUser()
  const { broker, brokerQs } = usePeriod()
  const currencies = useConnections().data?.map((c) => c.currency ?? '').join(',') ?? ''
  const { data: fx } = useQuery({
    queryKey: ['fx', broker, currencies, user.display_currency], enabled: currencies.length > 1,
    queryFn: () => api.get<Fx>(`/account/fx?${brokerQs}`), staleTime: 3600_000,
    refetchInterval: (q) => q.state.data?.failed || q.state.data?.blocked ? 60_000 : false,
  })
  const value = useMemo<MoneyCtx>(() => {
    const base = fx?.currency ?? null, rate = fx?.rate
    const fmt: Fmt = (v, o) => money(v == null || !rate ? v : v * rate.rate, rate?.to ?? base, o)
    return { currency: base, fx, fmt, original: (v, o) => money(v, base, o), of: (v, c, o) => (c === base ? fmt(v, o) : money(v, c, o)) }
  }, [fx])
  return <MoneyContext value={value}>{children}</MoneyContext>
}
