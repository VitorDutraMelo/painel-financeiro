# Arquitetura

```
Computador do usuário                          Servidor                        Navegador
┌────────────────────┐  HTTPS, só dados lidos  ┌──────────────────────┐  HTTPS  ┌───────────┐
│ Conector           │ ──────────────────────► │ FastAPI              │ ◄─────► │ React     │
│ login na IQ Option │  token do dispositivo   │ cálculos · PostgreSQL│ cookie  │           │
└─────────┬──────────┘                         └──────────────────────┘         └───────────┘
          └── HTTPS/WSS direto com a IQ Option (a senha só passa por aqui)
```

## Decisões
- **Conector local.** A senha da corretora nunca chega ao servidor, e o acesso parte do endereço de internet do próprio usuário. O preço: a sincronização só ocorre com o conector aberto.
- **Um serviço só.** A API entrega também a interface. Mesma origem, sem CORS, cookie `SameSite`.
- **Cliente WebSocket próprio.** As bibliotecas não oficiais avaliadas desligam a verificação TLS e incluem envio de ordens. O nosso tem uma lista fixa de consultas permitidas.
- **Cálculos em funções puras** (`app/finance.py`), com `Decimal`, testadas sem banco.

## Conector (`connector/conector`)
`broker.py` protocolo e lista de leitura · `normalize.py` validação e tradução dos registros · `worker.py` laço de sincronização, espera progressiva e reconexão · `panel.py` envio ao painel · `__main__.py` janela.

## Sincronização
1. O usuário gera um código de pareamento de uso único e curta duração; o conector o troca por um token, guardado só como hash no servidor.
2. A cada minuto o conector consulta saldo, operações abertas e histórico novo, com sobreposição para não perder nada.
3. O servidor valida de novo o tipo da conta (`balance_type = 1`), a conta vinculada e os valores. Registro duvidoso é recusado e contado, nunca adivinhado.
4. A unicidade por usuário, conta, tipo e identificador impede duplicatas, mesmo com reenvio.

## Segurança
- Senhas do painel com Argon2id. Tokens de sessão, e-mail e dispositivo guardados apenas como hash.
- Cookie `HttpOnly`, `Secure`, `SameSite`, prefixo `__Host-`; token CSRF e verificação de origem.
- Limite de tentativas por IP e por conta, contado no banco.
- Toda consulta filtra por `user_id`; há testes cruzados entre usuários.
- E-mail: cadastro espera a resposta do provedor e informa falhas; reenvio e recuperação rodam em segundo plano, para o tempo de resposta não revelar contas.
- CSP sem scripts externos. Logs sem corpo de requisição, senha ou token.
- No computador do usuário, a sessão da corretora fica no cofre do sistema operacional.
