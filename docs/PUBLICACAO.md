# Publicação

Requer três contas do responsável: **GitHub** (repositório privado), **Neon** (PostgreSQL) e **Render** (aplicação), mais o **Brevo** para os e-mails. Há planos gratuitos; confira os limites ao criar.

1. **Neon**: crie um projeto e copie a *connection string*, mantendo `sslmode=require`.
2. **Brevo**: verifique o remetente e crie uma chave de API (veja [E-mail](#e-mail)).
3. **Render**: New > Blueprint, escolha o repositório (o `render.yaml` já configura o serviço) e preencha as variáveis pedidas. `APP_URL` é o endereço final, com `https://` e sem barra no fim.
4. As migrações rodam a cada início. Confira `https://SEU-ENDERECO/api/health`.

## E-mail
O envio usa a API HTTPS do Brevo, com `BREVO_API_KEY` e `EMAIL_FROM`. Sem a chave do Brevo, vale o SMTP configurado em `SMTP_*`, sempre com TLS.

- **Remetente gratuito** (Gmail e similares): funciona para começar, mas o Brevo troca o endereço visível por um dele, e a chance de cair no spam é maior.
- **Domínio próprio**: o recomendado em produção. Em *Senders, Domains & Dedicated IPs > Domains*, copie os registros DNS para o provedor do domínio e use `nao-responda@seudominio` em `EMAIL_FROM`.
- **IPs autorizados**: se o bloqueio de IP desconhecido estiver ativo no Brevo, autorize o endereço do servidor; senão o envio é recusado.
- **Links**: saem de `APP_URL`. Com `localhost`, só abrem no próprio computador.
- **Falhas**: aparecem no log como `Falha ao enviar e-mail: código`, sem destinatário nem conteúdo. Falhas temporárias são repetidas até 3 vezes; as permanentes pausam novos pedidos por 1 minuto.

## Verificação depois de publicar
- [ ] Cadastro, e-mail de confirmação, login e recuperação de senha
- [ ] Conector baixado do site, pareado e com a conta real sincronizada
- [ ] `TRUSTED_PROXY_HOPS`: o limite de tentativas deve separar visitantes diferentes. Se um IP bloqueado afetar outros, ajuste o número de proxies
- [ ] Um segundo usuário não vê dados do primeiro

No plano gratuito, o serviço pode dormir sem acessos, e a primeira visita demora.

## Backup
`scripts/backup.sh` gera um arquivo criptografado e traz o comando de restauração. Rode ao menos uma vez por semana, guarde a senha fora do servidor e **não envie o arquivo ao GitHub**.

## Voltar uma versão
No Render, use *Rollback*. Se a versão trouxe migração, faça backup antes e rode `alembic downgrade -1`.
