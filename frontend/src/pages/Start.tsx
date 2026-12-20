import { Download, EllipsisVertical, MonitorDown, Share } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Alert, Button, Card, cx, Segmented, useAction, useToast } from '../components/ui'
import { install, platform, socialBrowser, useInstalled } from '../lib/pwa'
import { PublicPage } from './Legal'

/** Abre a pergunta do navegador ou, onde ela não existe (iPhone, por exemplo), as instruções. */
export function InstallButton({ className, compact }: { className?: string; compact?: boolean }) {
  const installed = useInstalled()
  const navigate = useNavigate()
  const { run } = useAction()
  if (installed) return null
  const go = () => run('install', async () => { if (!await install()) navigate('/comecar#instalar') })
  return (
    <button type="button" onClick={go} aria-label="Instalar aplicativo" title={compact ? 'Instalar aplicativo' : undefined} className={cx('flex items-center gap-3 text-[13px] text-mute hover:text-ink', className)}>
      <MonitorDown size={17} strokeWidth={1.75} className="shrink-0" />{!compact && 'Instalar aplicativo'}
    </button>
  )
}

const Steps = ({ children }: { children: ReactNode[] }) => (
  <ol className="space-y-3.5">{children.map((c, i) => (
    <li key={i} className="flex gap-3"><span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full border border-line text-xs text-amber">{i + 1}</span><div className="min-w-0 flex-1 pt-0.5 text-[13px] text-mute">{c}</div></li>
  ))}</ol>
)
const B = ({ children }: { children: ReactNode }) => <span className="font-medium text-ink">{children}</span>

function InstallGuide() {
  const toast = useToast()
  const installed = useInstalled()
  const { run } = useAction()
  const { hash } = useLocation()
  const here = platform()
  const [tab, setTab] = useState<'iphone' | 'android' | 'windows'>(here === 'other' ? 'windows' : here)
  const inside = socialBrowser()
  useEffect(() => { if (hash === '#instalar') document.getElementById('instalar')?.scrollIntoView() }, [hash])
  const copy = () => navigator.clipboard.writeText(window.location.origin).then(() => toast('Endereço copiado.'), () => toast('Não foi possível copiar.', 'error'))
  return (
    <div id="instalar" className="scroll-mt-4">
      <Card title="Instalar o aplicativo">
        <div className="space-y-4">
          <p className="text-[13px] text-mute">É opcional: o painel também funciona no navegador. Instalado, ele ganha ícone e abre em tela cheia, sem loja de aplicativos.</p>
          {installed && <Alert kind="ok">O aplicativo já está instalado neste aparelho.</Alert>}
          {inside && <Alert kind="warn" action={<Button onClick={copy}>Copiar endereço</Button>}>Você abriu este link dentro de outro aplicativo, que não permite instalar. Toque no menu dele e escolha abrir no navegador, ou copie o endereço e abra no {here === 'iphone' ? 'Safari' : 'Chrome'}.</Alert>}
          <div className="flex"><Segmented label="Aparelho" value={tab} onChange={setTab} options={{ iphone: 'iPhone e iPad', android: 'Android', windows: 'Computador' }} /></div>
          {tab === 'iphone' && <Steps>{[
            <>Abra este endereço no <B>Safari</B>.</>,
            <>Toque em <B>Compartilhar</B> <Share size={14} className="inline align-[-2px]" aria-hidden />. Se não aparecer, toque antes no menu <B>•••</B>.</>,
            <>Escolha <B>Adicionar à Tela de Início</B> e confirme em <B>Adicionar</B>. Se houver a opção <B>Abrir como App da Web</B>, deixe-a ligada.</>,
            <>Abra pelo novo ícone e entre com seu e-mail e senha. O iPhone separa o aplicativo do Safari, por isso pede o login uma vez.</>,
          ]}</Steps>}
          {tab === 'android' && <Steps>{[
            <>Abra este endereço no <B>Chrome</B>.</>,
            <>Toque em <B>Instalar agora</B>, abaixo, ou no menu <EllipsisVertical size={14} className="inline align-[-2px]" aria-hidden /> e em <B>Instalar aplicativo</B> ou <B>Adicionar à tela inicial</B>.</>,
            <>Confirme e abra pelo novo ícone.</>,
          ]}</Steps>}
          {tab === 'windows' && <Steps>{[
            <>Abra este endereço no <B>Edge</B> ou no <B>Chrome</B>.</>,
            <>Clique em <B>Instalar agora</B>, abaixo, ou no ícone de instalação no fim da barra de endereço.</>,
            <>Abra pelo menu Iniciar. Para receber dados da corretora, o computador também precisa do conector, explicado acima.</>,
          ]}</Steps>}
          {!installed && here !== 'iphone' && !inside && <Button icon={Download} variant="primary" onClick={() => run('install', async () => { if (!await install()) toast('Este navegador não abriu a instalação. Use o menu, como nos passos acima.', 'error') })}>Instalar agora</Button>}
        </div>
      </Card>
    </div>
  )
}

export function Start() {
  return (
    <PublicPage title="Primeiros passos" text="Acompanhe os resultados da sua conta real na IQ Option, no celular e no computador. O painel só lê dados: não opera nem movimenta dinheiro.">
      <div className="space-y-3">
        <Card title="Como começar">
          <Steps>{[
            <><B>Crie sua conta</B> com nome, e-mail e uma senha nova. Não use a senha da IQ Option.</>,
            <><B>No computador, abra Conexão IQ Option</B>, leia o aviso de risco e baixe o conector. Ele já vem vinculado à sua conta, sem código para digitar.</>,
            <><B>Entre na IQ Option pelo conector.</B> Sua senha vai direto do computador para a corretora e nunca chega ao painel.</>,
            <><B>Acompanhe de qualquer aparelho.</B> Com o conector aberto, os dados são atualizados a cada minuto. Com o computador desligado, o painel mostra a última sincronização.</>,
          ]}</Steps>
        </Card>
        <InstallGuide />
        <Card title="Dúvidas comuns">
          <dl className="space-y-3 text-[13px] text-mute [&_dt]:font-medium [&_dt]:text-ink">
            <div><dt>Por que preciso do conector?</dt><dd>A IQ Option não aceita login vindo de outros sites e proíbe entregar a senha a terceiros. Por isso, a leitura acontece no seu computador, e a senha nunca passa pelo painel.</dd></div>
            <div><dt>O Windows bloqueou o instalador</dt><dd>O aplicativo para Windows ainda não tem assinatura digital. Não desative a proteção do Windows: use o conector avulso, que aparece em Conexão IQ Option.</dd></div>
            <div><dt>Preciso deixar o computador ligado?</dt><dd>Só para receber dados novos. O que já foi sincronizado continua disponível com ele desligado.</dd></div>
            <div><dt>Esqueci minha senha</dt><dd>A recuperação depende do envio de e-mails, que pode não estar ativo. Guarde sua senha em um gerenciador.</dd></div>
            <div><dt>Alguém vê meus resultados?</dt><dd>Outros usuários não. Os detalhes estão na Política de Privacidade.</dd></div>
          </dl>
        </Card>
      </div>
    </PublicPage>
  )
}
