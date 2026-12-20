export function Logo({ compact }: { compact?: boolean }) {
  return <span className="flex items-center gap-2.5 font-semibold tracking-tight"><img src="/icon.svg" alt="" className="size-7" />{!compact && 'Painel Financeiro'}</span>
}
