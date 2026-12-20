# Changelog

Versions follow [Semantic Versioning](https://semver.org) and refer to the Windows application. The web panel is updated continuously.

## 1.0.0 - 2026-12-20

First release.

- Panel and connector in a single Windows application, using the same accounts and data as the web version.
- Automatic synchronisation of a real IQ Option account, read-only, from the system tray.
- Optional start-up with Windows, off by default.
- Update checks, with size and SHA-256 verification before installing.
- Broker session and device token kept in Windows Credential Manager. The broker password is never stored.

**Known limitation:** the installer is not digitally signed. Windows SmartScreen shows a warning and Smart App Control, where enabled, blocks it. Do not turn off Windows protection; use the Python connector offered by the panel instead.
