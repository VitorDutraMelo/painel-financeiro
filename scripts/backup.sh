#!/bin/sh
# Backup criptografado (AES-256). Requer pg_dump e openssl.
#   DATABASE_URL=... BACKUP_PASSPHRASE=... sh scripts/backup.sh [pasta]
# Restaurar:
#   openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSPHRASE -in arquivo.enc \
#     | pg_restore --clean --if-exists --no-owner -d "$DATABASE_URL"
set -eu
: "${DATABASE_URL:?Defina DATABASE_URL}" "${BACKUP_PASSPHRASE:?Defina BACKUP_PASSPHRASE}"
umask 077
dir="${1:-.}"; name="painel-$(date -u +%Y%m%dT%H%M%SZ)"
trap 'rm -f "$dir/$name.dump"' EXIT
pg_dump "$DATABASE_URL" -Fc --no-owner -f "$dir/$name.dump"
openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:BACKUP_PASSPHRASE -in "$dir/$name.dump" -out "$dir/$name.enc"
echo "Backup criado: $dir/$name.enc"
