# Painel Financeiro

A multi-user dashboard that tracks the results of a **real** IQ Option account, synchronised automatically by a read-only connector running on the user's own computer.

**[Open the live application](https://painel-financeiro.vitordutra1125.workers.dev)** (free, open registration) · installable as a web app on Android, iOS and desktop · [Download for Windows](https://github.com/VitorDutraMelo/painel-financeiro/releases/latest) · [Changelog](CHANGELOG.md)

![Overview dashboard showing balance, net profit, return, win rate and balance history](docs/screenshots/overview.png)

> Every screenshot in this repository was taken from the running application with **synthetic example data** (the account is named “Dados de exemplo”, Portuguese for “example data”). None of the figures belong to a real person. The interface is in Brazilian Portuguese.

**This is an independent project. It is not affiliated with, endorsed by or supported by IQ Option.** It is a record-keeping tool, not investment advice, and it cannot place trades.

## Contents

[Features](#features) · [Screenshots](#screenshots) · [How it works](#how-it-works) · [Technology](#technology) · [Installation](#installation) · [Testing](#testing) · [Security and privacy](#security-and-privacy) · [Limitations](#limitations) · [Documentation](#documentation) · [Licence](#licence)

## Features

- **Automatic synchronisation.** The full trade history is imported once, then new trades and the balance are refreshed every minute while the connector is running. There are no spreadsheets to upload.
- **Real account only.** Practice and tournament balances are rejected by the connector and again by the server.
- **Dashboard.** Balance, net profit, return, win rate, profit factor, maximum drawdown and winning or losing streaks, for any period.
- **Trade history.** Search, filters, sorting and export to CSV or Excel.
- **Calendar and statistics.** Daily and weekly results, plus performance by hour, weekday, asset and instrument.
- **Risk management.** Profit targets, loss limits, exposure and trade-count alerts. These only notify; nothing is ever executed at the broker.
- **Reports.** PDF, Excel and CSV, grouped by day, week, month or year.
- **Honest data.** Values the broker does not provide are shown as unavailable instead of being estimated. The panel says when the connector is offline and how old the data is.
- **Multi-user.** Open registration, separate accounts, versioned acceptance of the terms, session management, data export and account deletion.
- **Installable web app.** Runs full screen from the home screen. The service worker stores the interface only, never account data.
- **Windows application.** Panel and connector in one program, with system-tray synchronisation, optional start-up with Windows and update checks.

## Screenshots

| Trade history | Calendar |
|---|---|
| ![Trade history table with filters](docs/screenshots/trades.png) | ![Monthly calendar with daily results](docs/screenshots/calendar.png) |
| **Statistics** | **Risk management** |
| ![Statistics with an hour-by-weekday heat map](docs/screenshots/statistics.png) | ![Risk limits and their current usage](docs/screenshots/risk.png) |
| **IQ Option connection** | **Reports** |
| ![Connection page with status and last synchronisation](docs/screenshots/connection.png) | ![Report generation in PDF, Excel and CSV](docs/screenshots/reports.png) |

<p align="center"><img src="docs/screenshots/mobile.png" width="300" alt="Overview dashboard on a mobile screen"></p>

## How it works

```mermaid
flowchart TB
  subgraph PC["User's computer"]
    C["Connector<br/>(Windows app or Python)"]
    V[("OS credential vault")]
  end
  B["IQ Option"]
  subgraph CF["Cloudflare"]
    G["Gateway Worker<br/>static files + /api"]
    A["API Worker<br/>FastAPI in a Durable Object"]
    D[("SQLite")]
  end
  W["Browser"]
  C -- "sign-in and read-only queries" --> B
  C <-- "device token, broker session" --> V
  C -- "trades and balance, HTTPS" --> G
  W -- "HTTPS" --> G
  G --> A
  A --> D
```

1. The user signs in to the panel and downloads the connector, which carries a single-use code and links itself to that account. A short code can be typed instead.
2. The connector signs in **directly** to IQ Option from the user's computer. The broker password never reaches the panel's servers and is never stored.
3. The connector finds the real balance, reads the history and sends normalised trades to the API.
4. The server validates every record again, discards duplicates and recalculates the figures.
5. The panel stays available when the computer is off, showing the last synchronised data.

### Decisions worth noting

- **One backend, two databases.** The same FastAPI code runs on PostgreSQL locally and on SQLite inside a Durable Object in production, through a small SQLAlchemy dialect. The whole test suite runs against both.
- **Local connector.** Keeping broker credentials off the server removes the most valuable target an attacker could have.
- **Signed runtime instead of Tauri.** The Windows app uses the system WebView2 and the official signed Python runtime, so the connector that was validated against a real account ships unchanged. See the [comparison](docs/APLICATIVO.md) (in Portuguese).

## Technology

| Area | Stack |
|---|---|
| Interface | React, TypeScript, Vite, Tailwind CSS, TanStack Query |
| API | Python, FastAPI, SQLAlchemy, Pydantic, Argon2id |
| Data | SQLite in a Cloudflare Durable Object (production), PostgreSQL (local) |
| Connector | Python, WebSocket, operating-system credential vault |
| Windows app | WebView2 through pywebview, NSIS installer |
| Delivery | GitHub Actions, Cloudflare Workers (free plan) |

| Folder | Contents |
|---|---|
| `backend/` | API, calculation engine, migrations and Python tests |
| `frontend/` | Web interface |
| `connector/` | IQ Option reader that runs on the user's computer |
| `desktop/` | Windows application, installer and its tests |
| `cloudflare/` | Workers, deployment scripts and end-to-end tests |
| `scripts/` | Local database and API documentation generator |

## Installation

### Web app

Open the [live application](https://painel-financeiro.vitordutra1125.workers.dev) and choose **Instalar aplicativo**. On iPhone and iPad, use Safari's **Share** menu and **Add to Home Screen**. The panel shows illustrated steps for each device at `/comecar`. The connector is still required on a computer to receive new data.

### Windows application

Download `PainelFinanceiro-Setup.exe` from the [latest release](https://github.com/VitorDutraMelo/painel-financeiro/releases/latest). It installs for the current user and needs no administrator rights. It opens the hosted panel.

**The installer is not digitally signed yet.** Windows SmartScreen will show a warning, and Smart App Control, where enabled, will block it. Please do not turn off Windows protection to install it: use the Python connector instead. Progress is tracked in the [code signing policy](docs/CODE_SIGNING.md).

### Python connector

Requires Python 3.11 or later. In the panel, open **Conexão IQ Option**, download the connector, extract it and run `py iniciar.py` (Windows) or `python3 iniciar.py` (macOS and Linux) in its folder. The download is already linked to your account, so do not share it. Open it within 24 hours, then sign in to the broker.

### Running everything locally

Requires Python 3.12 and Node.js 24. Neither Docker nor PostgreSQL is needed.

On Windows, run `iniciar-local.cmd`. Add the argument `conector` to open the connector as well. Step by step, with one terminal for each block:

```powershell
# 1. Local database (leave it running)
cd scripts/devdb; npm ci; node server.mjs 55432 ../../.devdata/pg
```

```powershell
# 2. Interface
cd frontend; npm ci; npm run build
```

```powershell
# 3. API, then open http://localhost:8000
cd backend; py -3.12 -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt
copy ..\.env.example .env
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --port 8000
```

With the API running, `python -m tests.seed_local` inside `backend/` creates a local account with synthetic data. It refuses to run against anything other than a local address.

### Hosting your own copy

The project runs on Cloudflare's free plan. Change the Worker names and `APP_URL` in `cloudflare/wrangler.jsonc` and `cloudflare/api/wrangler.jsonc`, and the panel address in `desktop/painel_desktop/__init__.py` and `conector-nuvem.cmd`. The [publishing guide](docs/PUBLICACAO.md) (in Portuguese) covers secrets, e-mail and deployment.

## Testing

```powershell
cd backend; .venv\Scripts\pytest; .venv\Scripts\ruff check . ../connector ../desktop
cd ../frontend; npm test; npm run build
cd ../cloudflare; npm ci; npm run build; npm test
```

| What | Result on 20 December 2026 |
|---|---|
| Backend, connector and Windows app logic | 142 tests passed, on PostgreSQL and again on the simulated Durable Object database |
| End to end on the real Workers runtime | 17 of 17 checks passed |
| Interface | 7 unit tests passed. 12 screens at 9 sizes, from 320 to 1920 pixels wide, with no sideways scrolling |
| Web app in Microsoft Edge | Offline start, recovery, update on request and manifest passed. The cache held interface files only |
| Published site, with temporary accounts later deleted | Open sign-up, sign-in and sign-out, isolation between users, reports and mobile layout passed |
| Windows installer on a clean Windows machine | Installation, update with the app open and removal passed |
| Dependency audit (pip-audit and npm audit) | No known vulnerabilities |
| **Real IQ Option account** | Connection and synchronisation confirmed by the maintainer with a personal account, using the Python connector. Figures are withheld for privacy |

**Not yet verified:** installation on physical iPhone and Android devices, and the Windows application against a real broker account. It uses the same connector modules, and its interface was tested with a simulated broker.

## Security and privacy

- The connector only sends read requests. A test fails if it ever emits any other kind of message.
- Passwords for the panel are hashed with Argon2id. Session, device and pairing tokens are stored only as SHA-256 digests.
- The device token and the broker session live in the operating system's credential vault.
- Users must be 18 or over and accept the current terms before using the panel. A separate risk notice must be accepted before linking a broker account. Both are enforced by the server and recorded with version and date.
- CSRF protection, a strict Content Security Policy, rate limiting and per-user data isolation are covered by tests.
- The connector does not bypass CAPTCHA, two-factor authentication or any other broker protection.

Read the [privacy policy](PRIVACY.md), and report vulnerabilities as described in the [security policy](SECURITY.md).

## Limitations

- **E-mail confirmation is not active yet.** Until a mail provider is configured, accounts open immediately, addresses are unverified and passwords cannot be recovered. Registration is rate-limited and capped at 50 accounts.
- **There is no official public API.** The connector relies on the same interface as the IQ Option website, which may change or stop working without notice. When the format is not recognised, nothing is imported.
- **Check the broker's terms.** IQ Option has not authorised this integration. Automated access may not be permitted, and the broker could restrict, suspend or close an account that uses it. You are responsible for confirming that before use.
- **Regulation varies.** In 2020, Brazil's securities regulator (CVM) warned that IQ Option was not authorised to seek clients in the country. Administrative proceedings were still open in March 2026. This project does not promote the broker or its products.
- **Deposits and withdrawals are entered manually.** They do not appear in the messages the connector reads. The panel warns when the balance changes without an explanation.
- **Synchronisation needs the connector.** New trades arrive only while the computer is on and the connector is open. Signing in from the web app or the server was assessed and rejected: the broker refuses browser requests from other sites, and its terms forbid sharing the password and penalise access from servers. See the [assessment](docs/INTEGRACAO.md) (in Portuguese).
- **Past results do not guarantee future performance.**

## Documentation

In English: [changelog](CHANGELOG.md), [privacy policy](PRIVACY.md), [security policy](SECURITY.md), [code signing policy](docs/CODE_SIGNING.md) and [third-party licences](THIRD_PARTY.md).

In Portuguese: [product and calculation rules](docs/BIBLIA.md), [architecture](docs/ARQUITETURA.md), [broker integration](docs/INTEGRACAO.md), [Windows application](docs/APLICATIVO.md), [publishing](docs/PUBLICACAO.md), [opening public registration](docs/CADASTRO_PUBLICO.md), [legal review pack](docs/REVISAO_JURIDICA.md) and [API reference](docs/API.md).

## Licence

Released under the [MIT Licence](LICENSE). Dependencies keep their own licences. IQ Option is a trade mark of its respective owner and is mentioned only to describe compatibility.
