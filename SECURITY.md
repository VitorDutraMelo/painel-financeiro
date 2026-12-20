# Security policy

## Supported versions

Only the latest release and the hosted panel receive fixes.

## Reporting a vulnerability

Please use **Report a vulnerability** in this repository's Security tab. Do not open a public issue, and never include broker credentials, session tokens, invitation links or real financial data in a report.

## Scope

Of particular interest: access to another user's data, ways of making the server or the connector send anything other than read requests, exposure of a broker token, broker session or device token, and tampering with updates.

Issues in a broker's own platform should be reported to that broker.

## Known risks

- The Windows installer is unsigned. Updates are checked against a SHA-256 digest served by the same site, which detects corruption but not a compromise of the site itself. See the [code signing policy](docs/CODE_SIGNING.md).
- Programs running under the same Windows user can read that user's Credential Manager entries. Disconnecting in the panel revokes the device token immediately.
