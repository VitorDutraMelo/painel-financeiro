import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { createContext, use, useCallback, useMemo, useState, type ReactNode } from 'react'
import { api, ApiError, query, setCsrf, setTermsRequired, setUnauthorized } from './api'
import { money } from './format'
import type { Connection, Fx, User } from './types'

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

// ---------- conexão ----------
export const useConnection = () =>
  useQuery({ queryKey: ['connection'], queryFn: () => api.get<Connection>('/connection'),
    // Durante o vínculo e a primeira importação, a tela acompanha de perto.
    refetchInterval: (q) => q.state.data?.device && !q.state.data.last_sync_at ? 4_000 : 15_000 })

// ---------- moeda de exibição ----------
type Fmt = (v: number | null | undefined, opts?: { sign?: boolean; compact?: boolean }) => string
interface MoneyCtx { fmt: Fmt; original: Fmt; currency: string | null; fx: Fx | undefined }
const MoneyContext = createContext<MoneyCtx>(null!)
export const useMoney = () => use(MoneyContext)

export function MoneyProvider({ children }: { children: ReactNode }) {
  const user = useUser()
  const base = useConnection().data?.currency ?? null
  const { data: fx } = useQuery({
    queryKey: ['fx', base, user.display_currency], enabled: !!base && !!user.display_currency,
    queryFn: () => api.get<Fx>('/account/fx'), staleTime: 3600_000,
  })
  const value = useMemo<MoneyCtx>(() => {
    // A conversão só vale se a taxa for da moeda atual da conta; senão, mostra o valor original.
    const rate = fx?.rate && fx.rate.from === base && fx.rate.to === user.display_currency ? fx.rate : null
    return {
      currency: base, fx, original: (v, o) => money(v, base, o),
      fmt: (v, o) => money(v == null || !rate ? v : v * rate.rate, rate?.to ?? base, o),
    }
  }, [base, fx, user.display_currency])
  return <MoneyContext value={value}>{children}</MoneyContext>
}

// ---------- período global ----------
export const PERIODS = {
  today: 'Hoje', yesterday: 'Ontem', '7d': 'Últimos 7 dias', '30d': 'Últimos 30 dias', month: 'Mês atual',
  last_month: 'Mês anterior', year: 'Ano atual', all: 'Todo o histórico', custom: 'Personalizado',
} as const
export interface PeriodValue { period: keyof typeof PERIODS; start?: string; end?: string }
interface PeriodCtx { value: PeriodValue; set: (v: PeriodValue) => void; qs: string }
const PeriodContext = createContext<PeriodCtx>(null!)
export const usePeriod = () => use(PeriodContext)
const KEY = 'periodo'

export function PeriodProvider({ children }: { children: ReactNode }) {
  const [value, setValue] = useState<PeriodValue>(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(KEY) ?? '') as PeriodValue
      if (saved.period in PERIODS) return saved
    } catch { /* primeiro acesso */ }
    return { period: '30d' }
  })
  const set = useCallback((v: PeriodValue) => { sessionStorage.setItem(KEY, JSON.stringify(v)); setValue(v) }, [])
  const ctx = useMemo(() => ({ value, set, qs: query({ ...value }) }), [value, set])
  return <PeriodContext value={ctx}>{children}</PeriodContext>
}
