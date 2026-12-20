# Arquitetura

```
Computador do usuário                          Cloudflare                      Navegador
┌────────────────────┐  HTTPS, só dados lidos  ┌──────────────────────┐  HTTPS  ┌───────────┐
│ Conector           │ ──────────────────────► │ Worker de entrada    │ ◄─────► │ React     │
│ login na IQ Option │  token do dispositivo   │ telas + /api         │ cookie  │           │
└─────────┬──────────┘                         ├──────────────────────┤         └───────────┘
          │                                    │ Durable Object       │
          │                                    │ FastAPI + SQLite     │
          │                                    └──────────────────────┘
          └── HTTPS/WSS direto com a IQ Option (a senha só passa por aqui)
```

## Decisões
- **Conector local.** A senha da corretora nunca chega ao servidor, e o acesso parte do endereço de internet do próprio usuário. O preço: a sincronização só ocorre com o conector aberto.
- **Mesma origem.** Telas e API no mesmo endereço: sem CORS, cookie `SameSite`.
- **FastAPI em um Durable Object.** O mesmo código Python roda na Cloudflare, sem reescrita. Um Worker comum do plano gratuito tem 10 ms de CPU por pedido, pouco para o Argon2id; o Durable Object tem limite de 30 s e banco junto do código.
- **SQLite do Durable Object, não D1 nem Hyperdrive.** O D1 não oferece transações interativas, das quais a sincronização depende. O Hyperdrive exige um PostgreSQL contratado à parte e só tem driver documentado para JavaScript.
- **Dois bancos, um código.** PostgreSQL no computador e SQLite na Cloudflare. `app/types.py` guarda dinheiro e datas como inteiros no SQLite (soma exata); `app/durable.py` traduz as transações. Os testes rodam nos dois.
- **Cliente WebSocket próprio.** As bibliotecas não oficiais avaliadas desligam a verificação TLS e incluem envio de ordens. O nosso tem uma lista fixa de consultas permitidas.
- **Cálculos em funções puras** (`app/finance.py`), com `Decimal`, testadas sem banco.

## Conector (`connector/conector`)
`broker.py` protocolo e lista de leitura · `normalize.py` validação e tradução dos registros · `worker.py` laço de sincronização, espera progressiva e reconexão · `panel.py` envio ao painel · `__main__.py` janela · `tray.py` bandeja do Windows · `instance.py` uma instância por usuário.

O aplicativo para Windows usa estes mesmos módulos: veja [APLICATIVO.md](APLICATIVO.md).

## Sincronização
1. O conector baixado do painel traz um código de uso único, válido por 24 horas; também dá para gerar um código curto, de 10 minutos. O conector o troca por um token, guardado só como hash no servidor.
2. A cada minuto o conector consulta saldo, operações abertas e histórico novo, com sobreposição para não perder nada.
3. O servidor valida de novo o tipo da conta (`balance_type = 1`), a conta vinculada e os valores. Registro duvidoso é recusado e contado, nunca adivinhado.
4. A unicidade por usuário, conta, tipo e identificador impede duplicatas, mesmo com reenvio.

## Cotas do plano gratuito
As cotas valem por dia e são **da conta inteira**, somadas a outros projetos: 100 mil pedidos, 5 milhões de linhas lidas e 100 mil gravadas. Por isso:
- operação igual à já gravada não é regravada, e metas só são reavaliadas quando algo muda;
- totais do histórico ficam em memória até a próxima mudança (`app/memo.py`, chave `data_version`);
- cada operação nova custa de 4 a 5 linhas gravadas: cerca de 20 mil operações novas por dia, somando todos os usuários;
- um conector aberto o dia todo faz uns 4.500 pedidos: perto de 15 a 20 conectores permanentes.

Todos os usuários dividem um só objeto, que atende um pedido por vez. Para crescer além disso, o passo seguinte é um objeto por usuário ou o plano pago.

## Segurança
- Senhas do painel com Argon2id (na Cloudflare, 19 MiB e 3 passagens, acima do mínimo da OWASP, porque há 128 MB de memória). Tokens de sessão, e-mail e dispositivo guardados apenas como hash.
- Aceite dos Termos e do aviso de risco exigido pelo servidor (`app/legal.py`), com versão e data. Sem ele, só é possível exportar, desvincular, sair e excluir a conta.
- O Service Worker não intercepta `/api`: nenhum dado da conta vai para o cache.
- Sessão de 30 dias sem uso, renovada a cada acesso, até 180 dias desde o login.
- Cookie `HttpOnly`, `Secure`, `SameSite`, prefixo `__Host-`; token CSRF e verificação de origem.
- Limite de tentativas por IP e por conta, contado no banco.
- Toda consulta filtra por `user_id`; há testes cruzados entre usuários.
- E-mail: cadastro espera a resposta do provedor e informa falhas; reenvio e recuperação rodam em segundo plano, para o tempo de resposta não revelar contas.
- CSP sem scripts externos. Logs sem corpo de requisição, senha ou token.
- No computador do usuário, a sessão da corretora fica no cofre do sistema operacional.
