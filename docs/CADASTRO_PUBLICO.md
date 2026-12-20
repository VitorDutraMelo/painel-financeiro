# Abrir o cadastro público: avaliação

**Conclusão em 20/12/2026: manter por convite.** A parte técnica está perto; as pendências que impedem são jurídicas. O link pode ser divulgado, mas só cria conta quem tem convite.

## O que impede hoje
| Requisito | Situação |
|---|---|
| Autorização por escrito da IQ Option, ou parecer jurídico sobre seguir sem ela | **Pendente** |
| Revisão dos Termos, da Política e do aviso de risco por advogado | **Pendente**: material em [REVISAO_JURIDICA.md](REVISAO_JURIDICA.md) |
| Avaliar a divulgação no Brasil diante dos alertas da CVM sobre a corretora | **Pendente** |
| Canal público de contato para pedidos da LGPD, com e-mail | **Pendente**: hoje o contato é quem enviou o convite |
| Envio de e-mails (Brevo), para confirmar endereços e recuperar senhas | **Pendente**: sem ele, o servidor já recusa cadastro sem convite |

## Segurança
| Item | Situação |
|---|---|
| Isolamento entre usuários, CSRF, limite de tentativas, senhas e sessões | Testado |
| Aceite obrigatório, maioridade declarada e aviso de risco | Testado |
| Exportação e exclusão pelo próprio usuário | Testado |
| Proteção contra cadastros automáticos (por exemplo, Cloudflare Turnstile) | A fazer antes de abrir |
| Plano de resposta a incidentes e ensaio de restauração do banco | A fazer antes de abrir |

## Capacidade
O plano gratuito atende perto de **15 a 20 conectores abertos o dia todo**, somando os outros projetos da mesma conta Cloudflare. Ao passar da cota diária, o painel inteiro para até o dia seguinte. Todos os usuários dividem um objeto de banco. Para abrir ao público: um objeto por usuário ou plano pago, e limite de contas.

## Ordem sugerida
1. Revisão jurídica e contato com a corretora.
2. Definir o e-mail de contato e ativar o Brevo.
3. Turnstile, limite de contas e ensaio de restauração.
4. Grupo pequeno de convidados por algumas semanas.
5. Só então decidir sobre o cadastro público.
