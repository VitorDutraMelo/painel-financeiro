# Changelog

Versions follow [Semantic Versioning](https://semver.org) and refer to the Windows application. The web panel is updated continuously.

## Web panel - 20 December 2026

- Support for two brokers, IQ Option and Bullex, in one panel: per-broker filters, combined results with disclosed currency conversion, and the origin of every trade.
- Connection from the website through the brokers' official sign-in, with background synchronisation. Implemented, but inactive until each broker issues a credential.
- Existing IQ Option data and the connector are preserved.
- Terms, Privacy Policy and risk notice revised for both brokers. A new acceptance is required.
- Installable web app for Android, iOS and desktop, with safe updates and no financial data in its cache.
- Terms of Use and Privacy Policy, with mandatory, versioned acceptance, and a separate risk notice before linking a broker account.
- Open registration with name, e-mail, password and mandatory acceptance of the terms. Invitations were removed.
- The Python connector now arrives already linked to the account, with no code to type.
- Getting-started guide, and a single start-up command for the connector.

The Windows application stays at 1.0.0 and receives these changes through the panel.

## 1.0.0 - 2026-12-20

First release.

- Panel and connector in a single Windows application, using the same accounts and data as the web version.
- Automatic synchronisation of a real IQ Option account, read-only, from the system tray.
- Optional start-up with Windows, off by default.
- Update checks, with size and SHA-256 verification before installing.
- Broker session and device token kept in Windows Credential Manager. The broker password is never stored.

**Known limitation:** the installer is not digitally signed. Windows SmartScreen shows a warning and Smart App Control, where enabled, blocks it. Do not turn off Windows protection; use the Python connector offered by the panel instead.
