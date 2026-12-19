# Publicação

Requer três contas do responsável: **GitHub** (repositório privado), **Neon** (PostgreSQL) e **Render** (aplicação), mais um provedor de **e-mail SMTP**, como o Brevo. Há planos gratuitos; confira os limites ao criar.

1. **Neon**: crie um projeto e copie a *connection string*, mantendo `sslmode=require`.
2. **E-mail**: valide o remetente e gere a chave SMTP. O plano gratuito do Render pode bloquear as portas 25, 465 e 587; use a **2525**.
3. **Render**: New > Blueprint, escolha o repositório (o `render.yaml` já configura o serviço) e preencha as variáveis pedidas. `APP_URL` é o endereço final, com `https://` e sem barra no fim.
4. As migrações rodam a cada início. Confira `https://SEU-ENDERECO/api/health`.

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
