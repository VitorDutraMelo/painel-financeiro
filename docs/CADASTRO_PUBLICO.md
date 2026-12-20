# Cadastro público

**Aberto em 20/12/2026 por decisão do mantenedor.** Os convites foram removidos. As pendências abaixo continuam valendo.

## Pendências
| Item | Situação |
|---|---|
| Credencial oficial da IQ Option e da Bullex, com resposta sobre o acesso por servidor, ou parecer jurídico sobre seguir sem ela | Pendente |
| Revisão dos Termos, da Política e do aviso de risco por advogado | Pendente: [REVISAO_JURIDICA.md](REVISAO_JURIDICA.md) |
| Avaliar a divulgação no Brasil diante dos alertas da CVM sobre as duas corretoras | Pendente |
| Envio de e-mails, para confirmar endereços e recuperar senhas | Pendente: faltam os segredos do Brevo. Ver [PUBLICACAO.md](PUBLICACAO.md#cadastro) |
| Proteção contra robôs (por exemplo, Cloudflare Turnstile) | Pendente. Hoje há limite por rede e de 50 contas |
| Ensaio de restauração do banco | Pendente |

## Riscos aceitos enquanto não há envio de e-mails
- Alguém pode criar conta com o e-mail de outra pessoa. Isso não dá acesso a nenhum dado dela, mas impede que ela use o próprio e-mail.
- O cadastro responde se um e-mail já tem conta. O limite por rede dificulta consultas em massa.
- Quem esquece a senha não consegue recuperá-la.

## Capacidade
O plano gratuito atende perto de **15 a 20 conectores abertos o dia todo**, somando os outros projetos da mesma conta Cloudflare. Ao passar da cota diária, o painel inteiro para até o dia seguinte. Por isso o limite de 50 contas.
