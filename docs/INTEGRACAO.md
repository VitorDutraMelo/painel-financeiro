# Integração com a IQ Option: viabilidade e limites

**Conclusão:** não encontramos API oficial nem autorização do tipo OAuth. O conector usa a mesma interface do site, **sem autorização expressa da corretora**. Avaliação de 19/12/2026.

## Pontos dos termos que pesam
- A senha não deve ser revelada a outra pessoa, e o cliente é o único usuário autorizado. O conector local responde a isso, mas os termos não autorizam ferramentas automáticas de forma explícita.
- Acessos de países diferentes, VPN ou servidores podem levar ao encerramento da conta. Por isso o login nunca parte do nosso servidor.
- O nome da corretora não pode ser usado como marca sem aprovação por escrito. Aqui ele só identifica a integração.

## Conexão sem conector: avaliada e descartada em 20/12/2026
| Caminho | Resultado |
|---|---|
| Login na corretora pelo Web App | **Bloqueado pela corretora.** O serviço de login só autoriza chamadas do navegador vindas de `iqoption.com` (política CORS) |
| Login e sincronização pelo nosso servidor | **Contra os [termos](https://iqoption.com/en/terms-and-conditions/terms-conditions) de 21/10/2026.** A senha não pode ser revelada a terceiros (7.2.c), nem a conta acessada por eles (3.8). IPs de outros países, VPN ou servidores são motivo de encerramento (7.2.f e 15.4.xi) |

Guardar a senha ou a sessão cifrada não muda isso: a pessoa ainda teria de entregá-las. A leitura só pode ir para o servidor com autorização por escrito ou acesso oficial da corretora.

**O cadastro público foi aberto sem essa autorização**, por decisão do mantenedor; os riscos estão nos Termos e no aviso antes do vínculo. Veja [CADASTRO_PUBLICO.md](CADASTRO_PUBLICO.md).

Em 20/04/2020, a CVM publicou o [Ato Declaratório 17.790](https://www.gov.br/cvm/pt-br/assuntos/noticias/2020/alerta-de-atuacao-irregular-no-mercado-forex-f4860d85450b493c9cd6c8fa7ae22005/): a IQ Option Ltd. não está autorizada a captar clientes no Brasil. Em 24/03/2026, o Colegiado [rejeitou a segunda proposta de acordo](https://conteudo.cvm.gov.br/decisoes/2026/20260324_R1/20260324_D2718.html) no processo sancionador 19957.006709/2021-81, que seguiu para julgamento.

## O que é lido
Saldo da conta real, operações abertas e histórico encerrado. Nada além disso está na lista de mensagens permitidas.

## O que não é possível hoje
- **Depósitos e retiradas**: não aparecem nas mensagens analisadas. São registrados à mão; o painel avisa quando o saldo muda sem explicação.
- **Taxas**: só quando a corretora as informa.
- **Sincronizar com o computador desligado.**
- **Bloqueio do Windows**: o conector não tem assinatura digital. O SmartScreen ou o Controle Inteligente de Aplicativos pode impedir a abertura do arquivo baixado. A solução definitiva é um certificado de assinatura, que é pago.
- **Captcha**: se a corretora exigir, o conector para e avisa. Não há contorno.

## Estado da validação
| Item | Situação |
|---|---|
| Conexão ao servidor público e recusa de sessão inválida | Testado no serviço real |
| Login, duas etapas, saldo, histórico, demonstrativa recusada | Testado com simulador local |
| Recusa de e-mail e senha inexistentes no login | Testado no serviço real |
| Login e histórico de uma **conta real** | Confirmado pelo titular, com o conector em Python |
