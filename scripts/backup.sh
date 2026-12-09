#!/bin/sh
# Veritabanı ve yüklenen belgelerin yedeğini alır (sunucu üzerinde, proje klasöründe çalıştırın).
# Kullanım: sh scripts/backup.sh
set -eu

[ -f .env ] && . ./.env
STAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p backups

echo ">> Veritabanı yedekleniyor..."
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-dys}" "${POSTGRES_DB:-dys}" > "backups/db_$STAMP.sql"

echo ">> Belge dosyaları yedekleniyor..."
docker compose exec -T web tar czf - -C /app media > "backups/media_$STAMP.tar.gz"

echo "Yedekler: backups/db_$STAMP.sql ve backups/media_$STAMP.tar.gz"
