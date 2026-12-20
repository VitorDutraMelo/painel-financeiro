# Integração com a IQ Option: viabilidade e limites

**Conclusão:** não encontramos API oficial nem autorização do tipo OAuth. O conector usa a mesma interface do site, **sem autorização expressa da corretora**. Avaliação de 19/12/2026.

## Pontos dos termos que pesam
- A senha não deve ser revelada a outra pessoa, e o cliente é o único usuário autorizado. O conector local responde a isso, mas os termos não autorizam ferramentas automáticas de forma explícita.
- Acessos de países diferentes, VPN ou servidores podem levar ao encerramento da conta. Por isso o login nunca parte do nosso servidor.
- O nome da corretora não pode ser usado como marca sem aprovação por escrito. Aqui ele só identifica a integração.

**Antes de abrir a plataforma ao público**, peça autorização por escrito à corretora e orientação jurídica. Em 2020 a CVM alertou que a IQ Option não tinha autorização para captar clientes no Brasil.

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
| Login e histórico de uma **conta real** | **Pendente**: exige o titular da conta |
