# Privacy policy

Last updated: 20 December 2026. This covers the Windows application, the Python connector and the panel hosted by the maintainer. If somebody else hosts a copy, that person is responsible for its data.

The binding version for users of the hosted panel is the Portuguese [Política de Privacidade](https://painel-financeiro.vitordutra1125.workers.dev/privacidade), accepted at registration. This page is a summary.

## What is sent, and where

| Destination | Data | When |
|---|---|---|
| IQ Option (connector) | E-mail, password and verification code typed by the user, then read-only queries | Only after the user chooses to sign in to the broker |
| IQ Option or Bullex (website connection) | An access token issued by that broker, with read-only queries sent by the server | Only after the user authorises it on the broker's own page |
| The panel | Trades, real-account balance, currency, account identifier, computer name and connector status | Only after the user links the connector to an account |
| The panel | A request for the latest version number, with no account data | When the Windows app opens and every 12 hours |
| Frankfurter (exchange rates) | Two currency codes, sent by the server, with no user data | Only if a different display currency is chosen or the accounts use different currencies |

The broker password is never sent to the panel and never stored. There are no advertisements, analytics or trackers.

## What is stored

- **On the computer:** the device token and broker session, in the operating system's credential vault, and the panel's sign-in cookie.
- **In the installed web app:** a copy of the interface files. Trades, balances and other account data are never placed in that cache.
- **Broker access tokens:** encrypted on the panel, used only to read data, and erased on disconnection.
- **On the panel (Cloudflare):** name, e-mail, a password hash, settings, imported data, and the version and date of each accepted document. E-mail is used only for signing in and, where enabled, confirmation and password recovery. While sending is not enabled, addresses are not verified.

## Your choices

- **Disconnect:** Conexões ends the access of each broker separately and can erase its imported data.
- **Export or delete:** Configurações exports everything as JSON and deletes the account with all of its data.
- **Uninstall:** the Windows uninstaller offers to erase saved access. Data in the online account is kept until the account is deleted.

Questions can be raised in the repository's issues, without including personal or financial information.
