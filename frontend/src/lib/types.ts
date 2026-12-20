export type Result = 'win' | 'loss' | 'draw' | 'open'
export interface User {
  id: string; name: string; email: string; timezone: string; display_currency: string | null
  notification_prefs: Record<string, boolean>; csrf_token: string; is_admin: boolean
  documents: Record<'terms' | 'risk', { version: string; accepted_at: string | null }>
}
export interface Invite {
  id: string; label: string; status: 'open' | 'used' | 'expired'; created_at: string; expires_at: string
  used_at: string | null; link?: string
}
export interface Summary {
  trades: number; wins: number; losses: number; draws: number; net: number; gross_profit: number
  gross_loss: number; invested: number; return_pct: number | null; win_rate: number | null
  profit_factor: number | null; payoff_ratio: number | null; expectancy: number | null
  avg_invested: number | null; avg_win: number | null; avg_loss: number | null
  max_drawdown: number; max_drawdown_pct: number | null; win_streak: number; loss_streak: number
}
export interface Row<K = string> {
  key: K; trades: number; wins: number; losses: number; draws: number; net: number
  win_rate: number | null; avg_invested: number | null; profit_factor: number | null
}
export interface Day {
  date: string; trades: number; wins: number; losses: number; draws: number; net: number
  cumulative: number; return_pct: number | null
}
export interface Performance {
  summary: Summary; days: Day[]; bank: { date: string; value: number; measured: boolean }[]
  flows: { deposits: number; withdrawals: number }; range: { start: string | null; end: string }
}
export type Status = 'disconnected' | 'waiting' | 'connected' | 'offline' | 'session_expired'
  | 'broker_unavailable' | 'error'
export interface Dashboard extends Performance {
  assets: Row[]
  balance: {
    currency: string | null; status: Status; last_sync_at: string | null; total: number | null
    available: number | null; open_count: number | null; open_invested: number | null
  }
}
export interface Statistics extends Performance {
  sample: number; warning: string; currency: string | null; assets: Row[]; hours: Row<number>[]
  weekdays: Row<number>[]; months: Row[]; types: Row[]; markets: Row[]
  heatmap: { weekday: number; hour: number; net: number; trades: number; win_rate: number | null }[]
}
export interface Trade {
  id: string; external_id: string; opened_at: string; closed_at: string | null; asset: string
  instrument_type: string; direction: 'up' | 'down' | null; invested: number; returned: number | null
  net_pnl: number | null; fees: number | null; currency: string; duration: number | null
  status: 'open' | 'closed'; is_otc: boolean | null; imported_at: string; result: Result
}
export interface TradePage { items: Trade[]; total: number; net: number; page: number; size: number }
export interface CalendarDay {
  date: string; in_month: boolean; net: number; trades: number; wins: number; losses: number; draws: number
}
export interface Calendar {
  month: string; weeks: { start: string; net: number; trades: number; days: CalendarDay[] }[]
  summary: Summary; currency: string | null; positive_days: number; negative_days: number
}
export interface Connection {
  status: Status; account: string | null; currency: string | null; available: number | null
  last_sync_at: string | null; last_heartbeat_at: string | null; last_error: string | null
  pending_command: string | null; rejected_count: number; open_positions_known: boolean
  trades_imported: number; unexplained: number | null; device: { name: string; created_at: string } | null
}
export interface RiskItem {
  key: string; kind: 'goal' | 'limit'; current: number; target: number | null; pct: number | null; reached: boolean
}
export interface Risk { items: RiskItem[]; currency: string | null; exposure_known: boolean }
export interface Movement {
  id: string; kind: 'deposit' | 'withdrawal'; amount: number; currency: string; occurred_at: string; note: string
}
export interface Notice { id: string; kind: string; title: string; body: string; created_at: string; read: boolean }
export interface Notices { unread: number; more: boolean; items: Notice[] }
export interface Fx {
  failed: boolean; rate: { from: string; to: string; rate: number; date: string; source: string } | null
}
export interface Options { currencies: string[]; timezones: string[]; notification_kinds: Record<string, string> }
export interface SessionRow { id: string; user_agent: string; created_at: string; last_seen_at: string; current: boolean }
