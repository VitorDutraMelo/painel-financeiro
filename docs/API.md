# API

Gerado por `python scripts/api_docs.py`. Em desenvolvimento, a versão interativa fica em `/api/docs`.

- **Sessão**: cookie `HttpOnly`. Toda alteração exige o cabeçalho `X-CSRF-Token`, devolvido em `/api/auth/me`.
- **Conector**: rotas `/api/agent/*` usam `Authorization: Bearer <token do dispositivo>`.
- **Erros**: `{"detail": {"code", "message"}}`. **Valores**: decimais; datas em UTC (ISO 8601).
- **Período**: `period` = today, yesterday, 7d, 30d, month, last_month, year, all ou custom (com `start` e `end`).

| Método | Rota | Parâmetros | Corpo |
|---|---|---|---|
| POST | `/api/auth/register` | — | `name`, `email`, `password`, `terms_version`, `adult` |
| POST | `/api/auth/resend-verification` | — | `email` |
| POST | `/api/auth/verify-email` | — | `token` |
| POST | `/api/auth/login` | — | `email`, `password` |
| POST | `/api/auth/logout` | — | — |
| GET | `/api/auth/me` | — | — |
| POST | `/api/auth/accept` | — | `kind`, `version`, `adult` |
| POST | `/api/auth/forgot-password` | — | `email` |
| POST | `/api/auth/reset-password` | — | `token`, `password` |
| POST | `/api/auth/change-password` | — | `current_password`, `new_password` |
| GET | `/api/auth/sessions` | — | — |
| DELETE | `/api/auth/sessions/{session_id}` | `session_id` | — |
| POST | `/api/auth/logout-others` | — | — |
| GET | `/api/connections` | — | — |
| GET | `/api/connections/{broker}` | `broker` | — |
| DELETE | `/api/connections/{broker}` | `broker`, `erase` | — |
| POST | `/api/connections/{broker}/authorize` | `broker` | — |
| POST | `/api/connection/pairing-code` | — | — |
| POST | `/api/connections/{broker}/command` | `broker` | `command` |
| GET | `/api/connector/download` | — | — |
| POST | `/api/agent/pair` | — | `code`, `device_name` |
| POST | `/api/agent/heartbeat` | — | `event` |
| POST | `/api/agent/sync` | — | `account`, `started_at`, `trades`, `final`, `open_ids`, `rejected` |
| PUT | `/api/account` | — | `name`, `timezone`, `display_currency`, `notification_prefs` |
| GET | `/api/account/options` | — | — |
| GET | `/api/account/fx` | `broker` | — |
| GET | `/api/account/export` | — | — |
| POST | `/api/account/delete` | — | `password` |
| GET | `/api/dashboard` | `broker`, `period`, `start`, `end` | — |
| GET | `/api/statistics` | `broker`, `period`, `start`, `end` | — |
| GET | `/api/calendar` | `month`, `broker` | — |
| GET | `/api/trades` | `page`, `size`, `search`, `asset`, `instrument_type`, `direction`, `result`, `market`, `sort`, `order`, `broker`, `period`, `start`, `end` | — |
| GET | `/api/trades/facets` | `broker` | — |
| GET | `/api/trades/{trade_id}` | `trade_id` | — |
| GET | `/api/risk` | — | — |
| PUT | `/api/risk` | — | `daily_profit_goal`, `daily_loss_limit`, `weekly_loss_limit`, `monthly_loss_limit`, `consecutive_losses_limit`, `exposure_limit`, `daily_trades_limit` |
| GET | `/api/movements` | `broker` | — |
| POST | `/api/movements` | — | `broker`, `kind`, `amount`, `occurred_at`, `note` |
| DELETE | `/api/movements/{movement_id}` | `movement_id` | — |
| GET | `/api/notifications` | `unread`, `before`, `limit` | — |
| POST | `/api/notifications/read` | — | `ids` |
| GET | `/api/export/trades` | `format`, `search`, `asset`, `instrument_type`, `direction`, `result`, `market`, `sort`, `order`, `broker`, `period`, `start`, `end` | — |
| GET | `/api/reports` | `format`, `by`, `broker`, `period`, `start`, `end` | — |
| GET | `/api/health` | — | — |
