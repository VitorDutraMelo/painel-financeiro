# Code signing policy

**Current status: releases are not signed.** The project has not yet applied to, or been accepted by, a signing programme. The GitHub Actions integration with [SignPath](https://signpath.org) is ready but inactive.

## Rules

- Binaries are built only by GitHub Actions, on GitHub-hosted runners, from this repository's `main` branch.
- Only files produced by this project are submitted for signing: the installer and its uninstaller. The bundled Python runtime keeps the Python Software Foundation's signature.
- Every release needs manual approval.
- Product name and version are set in the installer's metadata and checked before signing.

| Role | Member |
|---|---|
| Author, reviewer and approver | [Vitor Dutra Melo](https://github.com/VitorDutraMelo) |

Privacy: see the [privacy policy](../PRIVACY.md). The software contacts IQ Option and the panel only as described there.

## SignPath Foundation requirements

Reviewed on 20 December 2026 against the [terms](https://signpath.org/terms.html) and the [application form](https://signpath.org/apply.html).

| Requirement | Status |
|---|---|
| OSI-approved licence, no dual licensing | Met: MIT |
| No proprietary components, except system libraries | Believed met. The only exception is the Microsoft C runtime that ships with Python, so SignPath should confirm |
| Public repository | **Pending** the maintainer's decision |
| Already released in the form to be signed | Met once the repository is public |
| Actively maintained and documented | Met |
| Uninstaller, and warning before system changes | Met |
| Privacy policy | Met |
| Built on GitHub-hosted runners, with verifiable origin | Met |
| Product name and version metadata | Met |
| Multi-factor authentication on GitHub and SignPath | To be confirmed by the maintainer |
| Evidence of reputation (users, press, downloads) | **Not met.** The project is new |
| Name that clearly identifies the project in a web search | **At risk.** “Painel Financeiro” is a generic phrase |

Acceptance is at SignPath's discretion. The pages reviewed do not say whether its certificate satisfies Smart App Control; this must be tested with the first signed build.

## Activating the integration

After acceptance, the maintainer:

1. Creates a SignPath project with the slug `painel-financeiro`, linked to this repository and to the GitHub trusted build system.
2. Adds two artifact configurations, `installer` and `uninstaller`, from [`desktop/signpath`](../desktop/signpath).
3. Creates a `release-signing` policy restricted to `main`, with origin verification and manual approval.
4. Adds the repository variable `SIGNPATH_ORGANIZATION_ID` and the secret `SIGNPATH_API_TOKEN`.
5. Adds SignPath's required attribution to this page, the README and the download page.

The next run of the **Release** workflow will then request both signatures, refuse to publish anything without a valid one, and note in the release that it is signed. Until step 4 it publishes unsigned installers and says so.
