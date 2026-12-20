# Integração com a IQ Option e a Bullex

Avaliação de 20/12/2026. Corrige a de 19/12, que dizia não existir autorização do tipo OAuth.

**Conclusão:** existe um caminho oficial, 100% web, para as duas corretoras. Ele está pronto e testado com corretoras simuladas, mas **só funciona com uma credencial que cada corretora precisa emitir**. Até lá, a IQ Option segue pelo conector e a Bullex fica indisponível.

## O caminho oficial
A Quadcode, dona da plataforma, publica um [SDK com licença MIT](https://github.com/quadcode/client-sdk-js) que descreve o login por OAuth 2 com PKCE: a pessoa entra na página da corretora, e o painel recebe só um código de acesso.

| Item | IQ Option | Bullex |
|---|---|---|
| Autorização e tokens | `api.iqoption.com/auth/oauth.v5` | `api.trade.bull-ex.com/auth/oauth.v5` |
| Dados (WebSocket) | `ws.iqoption.com` | `ws.trade.bull-ex.com` |
| Endereços existem e respondem | Verificado em separado | Verificado em separado |
| Token inválido é recusado | Verificado | Verificado |
| Chamada de token pelo navegador | Bloqueada (CORS), por isso é feita no servidor | Igual |
| Login e histórico de conta real pelo site | **Não testado: falta a credencial** | **Não testado: falta a credencial** |
| Login e histórico de conta real pelo conector | Confirmado pelo titular | Não existe conector |
| Bibliotecas não oficiais | Pedem a senha: descartadas | Nenhuma encontrada |

A plataforma é a mesma, mas contas, credenciais, termos e empresas são diferentes. Cada corretora tem adaptador, testes e situação próprios.

**Não há permissão só de leitura.** O escopo oferecido é `full` (com `offline_access` para renovar sem a pessoa presente). A restrição é nossa: `READ_ONLY`, em `brokers/quadcode.py`, recusa qualquer mensagem fora das quatro consultas usadas.

## O que falta para ligar
Um pedido por corretora, no [formulário oficial](https://forms.gle/J8NQxxMQWKXggWet6), feito pelo responsável:

| Campo | Valor |
|---|---|
| Nome do aplicativo | Painel Financeiro |
| Ícone | `https://painel-financeiro.vitordutra1125.workers.dev/icons/icone-512.png` |
| Permissão | Full + Offline Access |
| Endereço de retorno, IQ Option | `https://painel-financeiro.vitordutra1125.workers.dev/api/connections/iqoption/callback` |
| Endereço de retorno, Bullex | `https://painel-financeiro.vitordutra1125.workers.dev/api/connections/bullex/callback` |

Aproveite para perguntar se a corretora aceita **consultas feitas por um servidor fora do Brasil, em nome de vários usuários**. Os termos deixam isso em dúvida.

Com a resposta, dentro de `cloudflare/` (cada comando pede o valor e não o mostra):

```powershell
npm run secret -- IQOPTION_CLIENT_ID
npm run secret -- IQOPTION_CLIENT_SECRET
npm run secret -- BULLEX_CLIENT_ID
npm run secret -- BULLEX_CLIENT_SECRET
```

O botão **Conectar** de cada corretora aparece assim que os dois segredos dela existirem, sem nova publicação.

## Termos de uso
Lidos em separado: [IQ Option](https://static.cdnroute.io/files/storage/public/db/8c/qd2if3ts707ksqfg.pdf) e [Bullex](https://fsms.trade.bull-ex.com/storage/public/cq/m8/lmefu8jqbm98594g/Bullex%20General%20Terms%20and%20Conditions.pdf).

- Nos dois, o titular é o único usuário autorizado, terceiros não podem acessar a conta e a senha não pode ser revelada. O OAuth resolve a senha; a dúvida sobre o acesso de terceiros continua.
- Nos dois, acessos de países diferentes, VPN ou servidores podem ser tratados como irregularidade.
- Os nomes das corretoras aparecem só para identificar a integração.

## CVM
- **IQ Option Ltd.:** [Ato Declaratório 17.790/2020](https://www.gov.br/cvm/pt-br/assuntos/noticias/2020/alerta-de-atuacao-irregular-no-mercado-forex-f4860d85450b493c9cd6c8fa7ae22005/). Em 24/03/2026, o Colegiado [rejeitou a segunda proposta de acordo](https://conteudo.cvm.gov.br/decisoes/2026/20260324_R1/20260324_D2718.html) no processo 19957.006709/2021-81.
- **Digital Smart LLC (Bullex):** [Ato Declaratório 23.539/2025](https://www.gov.br/cvm/pt-br/assuntos/noticias/2025/cvm-alerta-para-atuacao-irregular-da-digital-smart-llc-bullex-e-seu-responsavel).

Os dois alertas estão nos Termos e no aviso de risco, aceito antes de qualquer conexão.

## O que é lido
Saldo da conta real, operações abertas, histórico encerrado e nomes dos ativos.

**Não chegam:** depósitos e retiradas (registro manual, com aviso quando o saldo muda sem explicação) e taxas, salvo quando a corretora as informa.

Se a corretora exigir captcha ou duas etapas, quem responde é a pessoa, na página oficial ou no conector. Não há contorno.
