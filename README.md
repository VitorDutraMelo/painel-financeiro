# Painel Financeiro

Plataforma multiusuário para acompanhar os resultados da **conta real** da IQ Option. Somente leitura: não abre nem fecha operações e não movimenta dinheiro. Projeto independente, sem vínculo com a corretora.

| Pasta | Conteúdo |
|---|---|
| `backend/` | API em FastAPI, SQLAlchemy e PostgreSQL, com o motor de cálculos |
| `frontend/` | Interface em React, TypeScript e Tailwind |
| `connector/` | Programa que roda no computador do usuário e lê a IQ Option |
| `cloudflare/` | Publicação: Worker de entrada, servidor Python e testes de ponta a ponta |
| `scripts/` | Banco local e gerador da documentação da API |
| `docs/` | [Bíblia](docs/BIBLIA.md) · [Arquitetura](docs/ARQUITETURA.md) · [Integração](docs/INTEGRACAO.md) · [Publicação](docs/PUBLICACAO.md) · [API](docs/API.md) |

## Rodar localmente

Requer Python 3.12 e Node 24. Não precisa de Docker nem de PostgreSQL instalado.

**No Windows, abra `iniciar-local.cmd`**: ele sobe o banco e o painel. Com `iniciar-local.cmd conector`, abre também o conector ligado ao painel local. Os dados ficam em `%USERPROFILE%\.painel-financeiro`. Depois de alterar a interface, rode `npm run build` em `frontend/`.

**Conector com o painel publicado:** abra `conector-nuvem.cmd`.

Passo a passo manual:

```powershell
# 1. Banco local (deixe aberto)
cd scripts/devdb; npm ci; node server.mjs 55432 ../../.devdata/pg

# 2. Interface (outro terminal)
cd frontend; npm ci; npm run build

# 3. API (outro terminal)
cd backend; py -3.12 -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt
copy ..\.env.example .env
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --port 8000
```

Abra http://localhost:8000.

**E-mail:** com `REQUIRE_EMAIL_VERIFICATION=false` (usado pelo `iniciar-local.cmd`), o cadastro local entra direto, sem confirmação. Com `true`, o padrão, o cadastro exige envio real. Crie uma conta gratuita no Brevo e abra `configurar-email.cmd`; ele valida a chave, envia um teste e confirma a entrega. Sem isso, cadastro e recuperação de senha respondem que o envio está indisponível. Detalhes em [Publicação](docs/PUBLICACAO.md#e-mail).
Para editar a interface com recarga automática, use `APP_URL=http://localhost:5173` no `.env` e `npm run dev` em `frontend/`.
Com a API rodando, `python -m tests.seed_local` (em `backend/`) cria uma conta local com dados sintéticos.

## Testes

```powershell
cd backend; .venv\Scripts\pytest; .venv\Scripts\ruff check . ../connector
cd frontend; npm test; npm run build

# Mesmo código no banco da Cloudflare simulado
cd backend; $env:TEST_DATABASE_URL="durable:"; .venv\Scripts\pytest

# Ponta a ponta no runtime real dos Workers (requer uv)
cd cloudflare; npm ci; npm run build; npm test
```
