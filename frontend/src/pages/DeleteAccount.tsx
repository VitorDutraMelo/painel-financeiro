import { useQueryClient } from '@tanstack/react-query'
import { Button, Dialog, Field, Input, useAction } from '../components/ui'
import { api } from '../lib/api'
import { switchUser } from '../lib/context'

export function DeleteAccount({ onClose }: { onClose: () => void }) {
  const client = useQueryClient()
  const { busy, run } = useAction()
  return (
    <Dialog title="Excluir conta" onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault()
        const d = Object.fromEntries(new FormData(e.currentTarget))
        run('delete', async () => { await api.post('/account/delete', d); switchUser(client, null) }, 'Conta excluída.')
      }}>
        <p className="text-[13px] text-mute">Todos os seus dados neste painel serão apagados para sempre. Sua conta na IQ Option não muda.</p>
        <Field label="Digite sua senha para confirmar"><Input name="password" type="password" autoComplete="current-password" required /></Field>
        <div className="flex justify-end"><Button type="submit" variant="danger" busy={busy === 'delete'}>Excluir definitivamente</Button></div>
      </form>
    </Dialog>
  )
}
