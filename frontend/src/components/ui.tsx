import { CircleAlert, CircleCheck, Info, LoaderCircle, X, type LucideIcon } from 'lucide-react'
import {
  createContext, use, useCallback, useEffect, useId, useRef, useState, type ComponentProps, type ReactNode,
} from 'react'
import { Link } from 'react-router-dom'

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')

const VARIANTS = {
  primary: 'bg-amber text-bg hover:bg-amber/90 font-medium',
  ghost: 'border border-line bg-card hover:bg-hover',
  plain: 'text-mute hover:text-ink hover:bg-hover',
  danger: 'border border-down/40 text-down hover:bg-down/10',
}
const BUTTON = 'inline-flex h-9 items-center justify-center gap-2 rounded-lg px-3 text-[13px] whitespace-nowrap transition-colors disabled:opacity-50'
export const LinkButton = ({ to, variant = 'ghost', children }: { to: string; variant?: keyof typeof VARIANTS; children: ReactNode }) =>
  <Link to={to} className={cx(BUTTON, VARIANTS[variant])}>{children}</Link>
export function Button({ variant = 'ghost', busy, className, children, disabled, icon: Icon, ...p }:
  ComponentProps<'button'> & { variant?: keyof typeof VARIANTS; busy?: boolean; icon?: LucideIcon }) {
  return (
    <button type="button" {...p} disabled={disabled || busy} aria-busy={busy} className={cx(BUTTON, VARIANTS[variant], className)}>
      {busy ? <LoaderCircle size={15} className="animate-spin" /> : Icon && <Icon size={15} />}
      {children}
    </button>
  )
}

export function Card({ title, hint, action, className, children }:
  { title?: ReactNode; hint?: string; action?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section className={cx('min-w-0 rounded-xl border border-line bg-card p-4', className)}>
      {(title || action) && (
        <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-1.5 text-[13px] font-medium">{title}{hint && <Hint text={hint} />}</h2>
          {action}
        </header>
      )}
      {children}
    </section>
  )
}

export function Hint({ text }: { text: string }) {
  const id = useId()
  return (
    <span className="group relative inline-flex">
      <button type="button" aria-label="Explicação" aria-describedby={id} className="rounded-full text-mute/60 hover:text-mute">
        <Info size={13} />
      </button>
      <span role="tooltip" id={id} className="pointer-events-none hidden absolute top-full left-1/2 z-30 mt-1.5 w-52 -translate-x-1/2 max-sm:fixed max-sm:inset-x-4 max-sm:top-auto max-sm:bottom-4 max-sm:w-auto max-sm:translate-x-0 rounded-lg border border-line bg-bg px-2.5 py-2 text-xs leading-snug font-normal text-mute opacity-0 shadow-xl transition-opacity group-focus-within:block group-focus-within:opacity-100 group-hover:block group-hover:opacity-100">
        {text}
      </span>
    </span>
  )
}

const CONTROL = 'h-9 w-full min-w-0 rounded-lg border border-line bg-bg px-3 text-[13px] placeholder:text-mute/60 focus-visible:border-amber focus-visible:outline-none disabled:opacity-50'
export const Input = ({ className, ...p }: ComponentProps<'input'>) => <input {...p} className={cx(CONTROL, className)} />
export const Select = ({ className, ...p }: ComponentProps<'select'>) => <select {...p} className={cx(CONTROL, 'pr-2', className)} />

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block min-w-0">
      <span className="mb-1.5 block text-xs text-mute">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-mute/80">{hint}</span>}
    </label>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex items-center justify-between gap-4 py-2 text-[13px]">
      {label}
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
      <span aria-hidden className="relative h-5 w-9 shrink-0 rounded-full bg-line transition-colors peer-checked:bg-amber peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-amber after:absolute after:top-0.5 after:left-0.5 after:size-4 after:rounded-full after:bg-ink after:transition-transform peer-checked:after:translate-x-4" />
    </label>
  )
}

export function Segmented<T extends string>({ value, options, onChange, label }:
  { value: T; options: Record<T, string>; onChange: (v: T) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex rounded-lg border border-line bg-bg p-0.5">
      {(Object.entries(options) as [T, string][]).map(([k, text]) => (
        <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)}
          className={cx('rounded-md px-2.5 py-1 text-xs transition-colors', value === k ? 'bg-line text-ink' : 'text-mute hover:text-ink')}>
          {text}
        </button>
      ))}
    </div>
  )
}

export const Skeleton = ({ className }: { className?: string }) => <div className={cx('animate-pulse rounded-lg bg-line/60', className)} />

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Carregando" className="space-y-3">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
      <Skeleton className="h-72" /><Skeleton className="h-48" />
    </div>
  )
}

export function Empty({ icon: Icon = Info, title, text, action }: { icon?: LucideIcon; title: string; text?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-4 py-10 text-center">
      <Icon size={22} className="mb-3 text-mute" />
      <p className="text-sm font-medium">{title}</p>
      {text && <p className="mt-1 max-w-md text-[13px] text-mute">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Alert({ kind = 'info', children, action }: { kind?: 'info' | 'error' | 'warn' | 'ok'; children: ReactNode; action?: ReactNode }) {
  const Icon = kind === 'ok' ? CircleCheck : kind === 'info' ? Info : CircleAlert
  const color = { info: 'text-mute', error: 'text-down', warn: 'text-amber', ok: 'text-up' }[kind]
  return (
    <div role={kind === 'error' ? 'alert' : 'status'} className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-card px-3 py-2.5 text-[13px]">
      <Icon size={16} className={cx('shrink-0', color)} />
      <div className="min-w-0 flex-1 basis-52 leading-snug">{children}</div>
      {action}
    </div>
  )
}

export const ErrorState = ({ error, retry }: { error: unknown; retry: () => void }) => (
  <Alert kind="error" action={<Button onClick={retry}>Tentar de novo</Button>}>
    {error instanceof Error ? error.message : 'Não foi possível carregar os dados.'}
  </Alert>
)

/** Estados de carregamento e erro de uma consulta, iguais em todas as páginas. */
export function Loadable<T>({ q, children, fallback }: {
  q: { data: T | undefined; error: unknown; refetch: () => unknown }; children: (data: T) => ReactNode; fallback?: ReactNode
}) {
  if (q.data !== undefined) return <>{children(q.data)}</>
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />
  return <>{fallback ?? <PageSkeleton />}</>
}

export function Dialog({ title, onClose, children, side }: { title: string; onClose: () => void; children: ReactNode; side?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => { ref.current?.showModal() }, [])
  return (
    <dialog ref={ref} aria-labelledby={id} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current?.close()}
      className={cx('border border-line bg-card p-0 text-ink', side
        ? 'm-0 ml-auto h-dvh max-h-none w-full max-w-lg animate-slide border-y-0 border-r-0'
        : 'm-auto w-[calc(100%-2rem)] max-w-md animate-in rounded-xl')}>
      <div className="flex min-h-full flex-col p-5">
        <header className="mb-4 flex items-start justify-between gap-3">
          <h2 id={id} className="text-base font-medium">{title}</h2>
          <button type="button" aria-label="Fechar" onClick={() => ref.current?.close()} className="rounded-md p-1 text-mute hover:bg-hover hover:text-ink"><X size={18} /></button>
        </header>
        {children}
      </div>
    </dialog>
  )
}

// ---------- avisos rápidos ----------
type Toast = (message: string, kind?: 'ok' | 'error') => void
const ToastContext = createContext<Toast>(() => {})
export const useToast = () => use(ToastContext)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; message: string; kind: 'ok' | 'error' }[]>([])
  const push = useCallback<Toast>((message, kind = 'ok') => {
    const id = Math.random()
    setItems((x) => [...x.slice(-2), { id, message, kind }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 5000)
  }, [])
  return (
    <ToastContext value={push}>
      {children}
      <div aria-live="polite" className="fixed right-4 bottom-4 z-50 w-[calc(100%-2rem)] max-w-sm space-y-2">
        {items.map((i) => <div key={i.id} className="animate-in rounded-lg shadow-2xl"><Alert kind={i.kind}>{i.message}</Alert></div>)}
      </div>
    </ToastContext>
  )
}
/** Executa uma ação com aviso de erro e estado "ocupado". */
export function useAction() {
  const toast = useToast()
  const [busy, setBusy] = useState<string | null>(null)
  const run = async (key: string, fn: () => Promise<unknown>, success?: string) => {
    setBusy(key)
    try {
      await fn()
      if (success) toast(success)
      return true
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Algo deu errado.', 'error')
      return false
    } finally {
      setBusy(null)
    }
  }
  return { busy, run }
}
