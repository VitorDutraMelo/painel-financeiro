#!/bin/sh
set -e
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Instale o Python 3.11 ou mais novo."; exit 1; }
[ -f .venv/ok ] || { python3 -m venv .venv; .venv/bin/python -m pip install --quiet -r requirements.txt; touch .venv/ok; }
exec .venv/bin/python -m conector
