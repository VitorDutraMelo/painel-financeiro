# Third-party licences

Painel Financeiro is released under the MIT Licence. It uses the components below, which keep their own licences. Reviewed on 20 December 2026 from package metadata and lock files.

## Included in the Windows installer

The installer carries every licence text in `app\licencas`. All libraries are installed as separate, unmodified files, so they can be inspected or replaced.

| Component | Licence |
|---|---|
| Python runtime (with OpenSSL, SQLite, libffi and others) | PSF-2.0 and the licences in `runtime\LICENSE.txt` |
| Microsoft WebView2 SDK | BSD-3-Clause |
| Microsoft C runtime, shipped with Python | Microsoft redistributable terms |
| pywebview, proxy_tools, bottle | BSD, MIT |
| pythonnet, clr_loader, cffi, pycparser | MIT, MIT-0, BSD-3-Clause |
| [pystray](https://github.com/moses-palmer/pystray) | **LGPL-3.0** |
| Pillow | MIT-CMU |
| requests, urllib3, idna, charset-normalizer, websocket-client | Apache-2.0, MIT, BSD-3-Clause |
| certifi | MPL-2.0 |
| keyring, jaraco.*, more-itertools, pywin32-ctypes, six, typing_extensions | MIT, BSD-3-Clause, PSF-2.0 |
| NSIS (installer stub) | zlib/libpng |

## Web interface

React, React Router, TanStack Query and Table, Recharts, Tailwind CSS: MIT. Lucide: ISC. Geist typeface: OFL-1.1.

## Server

FastAPI, SQLAlchemy, Pydantic, argon2-cffi, openpyxl: MIT. Starlette, httpx, ReportLab: BSD. certifi: MPL-2.0. psycopg, used only with a local PostgreSQL database: LGPL-3.0. cryptography, used only outside Cloudflare: Apache-2.0 or BSD-3-Clause.

## Development only

Vite, Vitest, Ruff and pytest: MIT. TypeScript and PGlite: Apache-2.0. Wrangler: MIT or Apache-2.0, with an indirect dependency on libvips (LGPL-3.0). Lightning CSS: MPL-2.0. None of these is distributed with the application.

No dependency imposes its licence on this project's own code.
