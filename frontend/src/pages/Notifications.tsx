import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, CheckCheck, CircleAlert, Plug, RefreshCw, ShieldAlert, Target, Unplug, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { PageHeader } from '../components/shared'
import { Button, Card, cx, Empty, ErrorState, PageSkeleton, Segmented, useAction } from '../components/ui'
import { api, query } from '../lib/api'
import { useUser } from '../lib/context'
import { dateTime } from '../lib/format'
import type { Notices } from '../lib/types'

const ICONS: Record<string, [LucideIcon, string]> = {
  connected: [Plug, 'text-up'], connection_lost: [Unplug, 'text-down'], sync_done: [RefreshCw, 'text-mute'], sync_error: [CircleAlert, 'text-down'],
  session_expired: [CircleAlert, 'text-amber'], limit_reached: [ShieldAlert, 'text-down'], goal_reached: [Target, 'text-up'],
}

export default function Notifications() {
  const client = useQueryClient()
  const { timezone } = useUser()
  const { busy, run } = useAction()
  const [view, setView] = useState<'all' | 'unread'>('all')
  const q = useInfiniteQuery({
    queryKey: ['notices', 'list', view], initialPageParam: '', refetchInterval: 30_000,
    queryFn: ({ pageParam }) => api.get<Notices>(`/notifications?${query({ limit: 30, unread: view === 'unread' ? 'true' : undefined, before: pageParam })}`),
    getNextPageParam: (last) => (last.more ? last.items.at(-1)?.created_at : undefined),
  })
  const read = (ids: string[] | null) => run(ids ? ids[0] : 'all', async () => { await api.post('/notifications/read', { ids }); await client.invalidateQueries({ queryKey: ['notices'] }) })
  const items = q.data?.pages.flatMap((p) => p.items) ?? []
  const unread = q.data?.pages[0]?.unread ?? 0
  return (
    <>
      <PageHeader title="Notificações" text={<>Escolha o que receber em <Link to="/configuracoes" className="text-amber hover:underline">Configurações</Link>.</>}>
        <Segmented label="Mostrar" value={view} options={{ all: 'Todas', unread: 'Não lidas' }} onChange={setView} />
        <Button icon={CheckCheck} disabled={!unread} busy={busy === 'all'} onClick={() => read(null)}>Marcar todas como lidas</Button>
      </PageHeader>
      {q.isPending ? <PageSkeleton /> : q.error && !q.data ? <ErrorState error={q.error} retry={q.refetch} /> : (
        <Card className="!p-0">
          {!items.length ? <Empty icon={Bell} title={view === 'unread' ? 'Tudo lido' : 'Nenhuma notificação ainda'} text="Avisos de conexão, sincronização, metas e limites aparecem aqui." /> : (
            <ul className="divide-y divide-line">
              {items.map((n) => {
                const [Icon, color] = ICONS[n.kind] ?? [Bell, 'text-mute']
                return (
                  <li key={n.id} className={cx('flex items-start gap-3 p-4', n.read && 'opacity-60')}>
                    <Icon size={17} strokeWidth={1.75} className={cx('mt-0.5 shrink-0', color)} />
                    <div className="min-w-0 flex-1">
                      <p className="text-[13px] font-medium">{n.title}{!n.read && <span className="ml-2 inline-block size-1.5 rounded-full bg-amber align-middle"><span className="sr-only">não lida</span></span>}</p>
                      {n.body && <p className="mt-0.5 text-[13px] text-mute">{n.body}</p>}
                      <p className="mt-1 text-xs text-mute">{dateTime(n.created_at, timezone)}</p>
                    </div>
                    {!n.read && <Button variant="plain" busy={busy === n.id} onClick={() => read([n.id])}>Marcar como lida</Button>}
                  </li>
                )
              })}
            </ul>
          )}
          {q.hasNextPage && <div className="border-t border-line p-3 text-center"><Button busy={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>Carregar mais</Button></div>}
        </Card>
      )}
    </>
  )
}
