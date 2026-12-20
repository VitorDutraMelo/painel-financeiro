import { useQuery } from '@tanstack/react-query'
import { Copy, Share2, Trash2, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Alert, Button, Card, Field, Input, Loadable, useAction, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useUser } from '../lib/context'
import { dateTime } from '../lib/format'
import type { Invite } from '../lib/types'

const STATUS = { open: 'Em aberto', used: 'Usado', expired: 'Vencido' }

/** Só aparece para quem administra o painel. */
export function Invites() {
  const { timezone } = useUser()
  const toast = useToast()
  const { busy, run } = useAction()
  const q = useQuery({ queryKey: ['invites'], queryFn: () => api.get<Invite[]>('/invites') })
  const [made, setMade] = useState<Invite | null>(null)
  const text = `Seu convite para o Painel Financeiro. Vale para uma pessoa, por 7 dias: ${made?.link}`
  return (
    <Card title="Convites" hint="Cada convite cria uma conta independente. Você não vê os dados de quem entrar.">
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
        e.preventDefault()
        const form = e.currentTarget
        run('new', async () => { setMade(await api.post<Invite>('/invites', { label: new FormData(form).get('label') })); form.reset(); await q.refetch() })
      }}>
        <div className="min-w-40 flex-1"><Field label="Para quem é"><Input name="label" maxLength={60} autoComplete="off" placeholder="Nome ou apelido" required /></Field></div>
        <Button type="submit" variant="primary" icon={UserPlus} busy={busy === 'new'}>Criar convite</Button>
      </form>
      {made?.link && (
        <div className="mt-3 space-y-2 rounded-lg border border-amber/40 bg-bg p-3 text-[13px]">
          <p>Convite de <span className="font-medium">{made.label}</span>. Copie agora: o link não aparece de novo.</p>
          <output className="block text-xs break-all text-mute">{made.link}</output>
          <div className="flex flex-wrap gap-2">
            <Button icon={Copy} onClick={() => navigator.clipboard.writeText(made.link!).then(() => toast('Link copiado.'), () => toast('Não foi possível copiar.', 'error'))}>Copiar link</Button>
            {'share' in navigator && <Button icon={Share2} onClick={() => navigator.share({ text }).catch(() => {})}>Compartilhar</Button>}
          </div>
        </div>
      )}
      <div className="mt-3"><Loadable q={q}>{(rows) => !rows.length ? <Alert>Nenhum convite criado pelo painel.</Alert> : (
        <ul className="divide-y divide-line text-[13px]">
          {rows.map((i) => (
            <li key={i.id} className="flex items-center gap-3 py-2">
              <span className="min-w-0 flex-1"><span className="block truncate">{i.label}</span><span className="block text-xs text-mute">{STATUS[i.status]} · {i.status === 'used' ? dateTime(i.used_at!, timezone) : `${i.status === 'open' ? 'vale até' : 'venceu em'} ${dateTime(i.expires_at, timezone)}`}</span></span>
              <Button variant="plain" className="!px-2" aria-label={i.status === 'open' ? `Cancelar convite de ${i.label}` : `Tirar ${i.label} da lista`} title={i.status === 'open' ? 'Cancelar convite' : 'Tirar da lista'} busy={busy === i.id} onClick={() => run(i.id, async () => { await api.delete(`/invites/${i.id}`); if (made?.id === i.id) setMade(null); await q.refetch() })}><Trash2 size={15} /></Button>
            </li>
          ))}
        </ul>
      )}</Loadable></div>
    </Card>
  )
}
