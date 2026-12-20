# Publicação

No ar em **https://painel-financeiro.vitordutra1125.workers.dev**, na Cloudflare, plano gratuito, com HTTPS automático.

| Worker | Função |
|---|---|
| `painel-financeiro` | Endereço público: telas e encaminhamento de `/api` |
| `painel-financeiro-api` | FastAPI e banco (Durable Object). Sem endereço público |

**Nunca apague o `painel-financeiro-api`: os dados vão junto.**

## Segredos
Ficam só na Cloudflare. Cada comando pede o valor e não o mostra:

```powershell
cd cloudflare
npm run secret -- BREVO_API_KEY
npm run secret -- EMAIL_FROM
```

| Segredo | Para quê |
|---|---|
| `TOKEN_KEY` | Cifra os tokens das corretoras (32 bytes em base64). **Trocar ou perder a chave obriga todos a conectar de novo pelo site** |
| `IQOPTION_CLIENT_ID`, `IQOPTION_CLIENT_SECRET` | Ligam a conexão da IQ Option pelo site |
| `BULLEX_CLIENT_ID`, `BULLEX_CLIENT_SECRET` | Ligam a conexão da Bullex |

Como pedir as credenciais: [INTEGRACAO.md](INTEGRACAO.md#o-que-falta-para-ligar).

## Cadastro
É aberto: nome, e-mail, senha, maioridade e aceite dos Termos.

- **Sem os segredos do Brevo** (situação atual): a conta entra na hora, com o e-mail marcado como não confirmado. Não há recuperação de senha.
- **Com os dois segredos:** contas novas passam a confirmar o e-mail, sem outra mudança. Quem já tinha conta continua entrando.

Limites: 10 cadastros por hora e 20 por dia para cada rede, e 50 contas no total. Para mudar o total, crie a variável `MAX_ACCOUNTS` em `cloudflare/api/wrangler.jsonc`. Veja antes as [cotas do plano gratuito](ARQUITETURA.md#cotas-do-plano-gratuito).

## Publicar à mão

Antes, baixe `PainelFinanceiro-Setup.exe` e `versao.json` da última versão publicada no GitHub para `desktop/dist`. Sem ele a publicação para, para não tirar o aplicativo do site.

Requer Node 24, [uv](https://docs.astral.sh/uv/) e `npx wrangler login`.

```powershell
cd cloudflare; npm ci; npm run build; npm test; npm run deploy
```

## Publicação automática
Cada envio ao `main` passa pelo CI do GitHub e, se tudo passar, o trabalho `publicar` (`.github/workflows/ci.yml`) publica os dois Workers.

Ele usa o segredo `CLOUDFLARE_API_TOKEN` do repositório: um token de conta com alcance *Specified Workers* (`painel-financeiro` e `painel-financeiro-api`) e permissão *Individual Workers Editor*. O *Workers Builds* foi descartado porque seu token alcança todos os Workers da conta.

**Renovar o token** (validade de 1 ano): em *Account API tokens*, crie outro igual, troque o segredo no GitHub e apague o antigo. Se vencer, só a publicação automática para; o site continua no ar.

Teste que falha não publica. O `deploy.mjs` publica os dois Workers.

## Mudanças no banco
Em produção as tabelas são atualizadas sozinhas na partida. Ao mudar um modelo, crie a migração Alembic (banco local) **e** acrescente os mesmos comandos em `MIGRATIONS`, em `app/durable.py`.

## E-mail
O envio usa a API HTTPS do Brevo, com `BREVO_API_KEY` e `EMAIL_FROM`. Na Cloudflare só o Brevo funciona; em servidores próprios, vale também o SMTP em `SMTP_*`, sempre com TLS.

- **Remetente gratuito** (Gmail e similares): funciona para começar, mas o Brevo troca o endereço visível por um dele, e a chance de cair no spam é maior.
- **Domínio próprio**: o recomendado em produção. Em *Senders, Domains & Dedicated IPs > Domains*, copie os registros DNS para o provedor do domínio e use `nao-responda@seudominio` em `EMAIL_FROM`.
- **IPs autorizados**: mantenha desligado o bloqueio de IP desconhecido no Brevo (*Security > Authorized IPs*). Os Workers não têm IP fixo, e o envio seria recusado.
- **Links**: saem de `APP_URL`. Com `localhost`, só abrem no próprio computador.
- **Falhas**: aparecem no log como `Falha ao enviar e-mail: código`, sem destinatário nem conteúdo. Falhas temporárias são repetidas até 3 vezes; as permanentes pausam novos pedidos por 1 minuto.

## Documentos e aceite
Os textos ficam em `frontend/src/legal/`. Ao mudar o sentido de um deles, troque a versão (data e, se for o mesmo dia, um número: `2026-12-20.2`) na primeira linha de `termos.md` e `privacidade.md` (aceitos juntos) ou de `risco.md`, e a versão correspondente em `backend/app/legal.py`. Um teste confere se combinam. No acesso seguinte, todos precisam aceitar de novo; o conector continua sincronizando enquanto isso.

## Web App
`frontend/sw.js` guarda só a interface. A lista de arquivos e a versão são geradas na compilação (`frontend/pwa.config.ts`). Quem está com o painel aberto vê **Há uma versão nova** e decide quando atualizar. Para refazer ícones e telas de abertura: `node scripts/icons.mjs`.

## Verificação depois de publicar
- [ ] Cadastro e login; com o Brevo, também confirmação e recuperação de senha
- [ ] Conector baixado do site, pareado e com a conta real sincronizada
- [ ] Um segundo usuário não vê dados do primeiro

## Cópias e restauração
A Cloudflare guarda o histórico do banco e permite voltar a qualquer ponto dos últimos 30 dias (*point-in-time recovery* dos Durable Objects). Não há botão no painel: é preciso publicar uma versão que chame `getBookmarkForTime` e `onNextSessionRestoreBookmark`. Esse procedimento **ainda não foi ensaiado**. Cada usuário também pode baixar os próprios dados em Configurações.

## Voltar uma versão
`npx wrangler rollback -c api/wrangler.jsonc` e `npx wrangler rollback -c wrangler.jsonc`. Isso volta o código, não os dados.

## Limites
Cotas diárias e exportação de até 10 mil operações por arquivo; veja [Arquitetura](ARQUITETURA.md#cotas-do-plano-gratuito).
