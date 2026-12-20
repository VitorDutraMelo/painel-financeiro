# Bíblia de Desenvolvimento

Fonte única das regras do projeto. **Toda mudança de regra atualiza este arquivo no mesmo commit.**

## Regras que não mudam
1. Só conta **real**. Demonstrativa e torneio são recusadas em todos os caminhos.
2. Só leitura. Nenhuma ordem, depósito ou retirada. O tipo de conta nunca é alterado na corretora.
3. A senha da corretora não chega ao servidor, não é gravada e não aparece em logs. Tokens de acesso ficam cifrados e nunca saem pela API.
4. Cada corretora tem adaptador, testes e situação próprios. O que funciona em uma não é presumido na outra.
5. Nenhuma conexão simulada é apresentada como real: sem credencial oficial, a tela diz que não está disponível.
6. Sem contorno de captcha, duas etapas ou qualquer proteção.
7. Dados sintéticos só em testes locais. Na dúvida, o registro é recusado e contado.
8. Cada usuário vê apenas os próprios dados.
9. Nenhuma credencial ou informação financeira no repositório.
10. Nenhum serviço pago sem autorização do responsável.
11. Projeto independente: não compartilha código, banco ou serviços com outros.

## E-mails
- O envio é sempre real. Sem provedor, a operação é recusada com aviso; nada é gravado em arquivo no lugar.
- Confirmar o e-mail é obrigatório para entrar. Só o ambiente local pode dispensar, com `REQUIRE_EMAIL_VERIFICATION=false`; em produção, ou com endereço que não seja `localhost`, a aplicação nem inicia assim. Contas criadas sem confirmação continuam marcadas como não confirmadas.
- Link de confirmação vale 24 horas; o de senha, 1 hora. Uso único, e pedir um novo invalida o anterior.
- Limites: 10 cadastros por hora por IP; 3 reenvios e 3 recuperações por hora por endereço; 8 pedidos por dia por endereço.
- Nenhum texto digitado por usuários entra na mensagem, para o painel não servir a spam.
- As respostas não revelam se um e-mail tem conta.

## Definições financeiras
| Termo | Regra |
|---|---|
| Resultado líquido | Retorno − investido, de operações **encerradas** |
| Dia da operação | Data de **encerramento**, no fuso do usuário. Semana começa na segunda |
| Taxa de acerto | Ganhos ÷ (ganhos + perdas). Empates de fora |
| Sequências | Empate não quebra nem aumenta |
| Profit factor | Lucro bruto ÷ perda bruta. Sem perdas, mostra "—" |
| Expectativa | Resultado líquido ÷ operações encerradas |
| Drawdown | Maior queda do pico ao vale seguinte; o percentual usa o pico da banca |
| Saldo da banca | Disponível + investido em operações abertas |
| Rentabilidade | Líquido ÷ (banca inicial do período + depósitos do período) |
| Depósitos e retiradas | Nunca entram no resultado |
| Moeda, uma conta | Cálculos, limites e exportações na moeda original. Conversão só visual, com taxa e data à mostra |
| Moeda, contas diferentes | Os totais usam a moeda de exibição ou, sem ela, a da primeira conta. A taxa do dia vale para todo o histórico e aparece na tela e nos arquivos. Sem taxa, não há soma |
| Operação | Sempre mostrada na moeda da própria conta, com a corretora de origem |
| Metas e limites | Somam as corretoras, na moeda fixada quando foram salvos |

Com menos de 30 operações, as estatísticas avisam que a amostra é pequena. Nenhum texto promete resultado futuro.

## Interface
Fundo `#09090B`, cartões `#18181B`, bordas `#27272A`, destaque `#F59E0B`, ganho `#22C55E`, perda `#EF4444`. Verde e vermelho nunca aparecem sozinhos: levam sinal, rótulo ou posição. Textos em português, frases curtas. Toda tela tem carregamento, vazio e erro, e cabe em 375 px.

## Convenções
- Consultas que dependem de operações usam `queryKey: ['data', …]`; são refeitas a cada sincronização.
- Esquema do banco só muda por migração Alembic; `alembic check` roda no CI.
- Rota nova: teste de isolamento entre usuários e `python scripts/api_docs.py`.
- Correção de bug vem com teste que falhava antes, quando possível.

## Situação
Versão 1.1 publicada na Cloudflare. Pendências: ativar o envio de e-mails em produção e obter a credencial oficial de cada corretora ([INTEGRACAO.md](INTEGRACAO.md), [PUBLICACAO.md](PUBLICACAO.md)). Nome definitivo a definir: troque `APP_NAME`, `index.html` e o componente `Logo`.
