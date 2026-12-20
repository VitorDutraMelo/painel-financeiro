export const num = (v: number, digits = 2) =>
  v.toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits })

export function money(value: number | null | undefined, currency: string | null, opts: { sign?: boolean; compact?: boolean } = {}) {
  if (value == null) return '—'
  if (!currency) return num(value)
  return value.toLocaleString('pt-BR', {
    style: 'currency', currency, signDisplay: opts.sign ? 'exceptZero' : 'auto',
    ...(opts.compact && { notation: 'compact', maximumFractionDigits: 1 }),
  })
}
export const pct = (v: number | null | undefined, sign = false) =>
  v == null ? '—' : `${sign && v > 0 ? '+' : ''}${num(v)}%`
export const tone = (v: number | null | undefined) => (!v ? 'text-ink' : v > 0 ? 'text-up' : 'text-down')

/** 'AAAA-MM-DD' vem do servidor já no fuso do usuário: não pode passar por Date com fuso local. */
export const day = (iso: string, opts: Intl.DateTimeFormatOptions = { day: '2-digit', month: '2-digit', year: 'numeric' }) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString('pt-BR', { timeZone: 'UTC', ...opts })
export const dateTime = (iso: string | null, timeZone: string, seconds = false) =>
  iso ? new Date(iso).toLocaleString('pt-BR', { timeZone, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', ...(seconds && { second: '2-digit' }) }) : '—'
export function ago(iso: string | null, now = Date.now()) {
  if (!iso) return 'nunca'
  const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000))
  if (s < 60) return 'agora há pouco'
  if (s < 3600) return `há ${Math.floor(s / 60)} min`
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`
  return `há ${Math.floor(s / 86400)} d`
}
export function duration(s: number | null) {
  if (s == null) return '—'
  const [d, h, m] = [Math.floor(s / 86400), Math.floor((s % 86400) / 3600), Math.floor((s % 3600) / 60)]
  if (d) return `${d}d ${h}h`
  if (h) return `${h}h ${m}min`
  return m ? `${m}min${s % 60 ? ` ${s % 60}s` : ''}` : `${s}s`
}

/** Converte data e hora digitadas no fuso do usuário para ISO com fuso. */
export function zonedToIso(local: string, timeZone: string) {
  const asUtc = Date.parse(`${local}:00Z`)
  const offset = (t: number) => {
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
      timeZone, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric',
    }).formatToParts(t).map((x) => [x.type, Number(x.value)]))
    return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - t
  }
  const guess = asUtc - offset(asUtc)
  return new Date(asUtc - offset(guess)).toISOString()
}
export const todayIn = (timeZone: string) => new Date().toLocaleDateString('sv-SE', { timeZone })

export const BROKERS = { iqoption: 'IQ Option', bullex: 'Bullex' } as const

export const TYPES: Record<string, string> = {
  'binary-option': 'Binária', 'turbo-option': 'Turbo', 'digital-option': 'Digital', 'blitz-option': 'Blitz',
  'fx-option': 'FX Options', forex: 'Forex', cfd: 'CFD', crypto: 'Cripto', 'marginal-forex': 'Forex (margem)',
  'marginal-cfd': 'CFD (margem)', 'marginal-crypto': 'Cripto (margem)',
}
export const typeName = (t: string) => TYPES[t] ?? t
export const RESULTS = { win: 'Ganho', loss: 'Perda', draw: 'Empate', open: 'Aberta' } as const
export const WEEKDAYS = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
export const market = (otc: boolean | null) => (otc == null ? 'Não informado' : otc ? 'OTC' : 'Regular')
