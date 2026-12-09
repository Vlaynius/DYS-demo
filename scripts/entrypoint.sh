#!/bin/sh
set -e

echo ">> Veritabanı şeması güncelleniyor (migrate)..."
python manage.py migrate --noinput

echo ">> Statik dosyalar toplanıyor (collectstatic)..."
python manage.py collectstatic --noinput --verbosity 0

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    echo ">> Yönetici hesabı kontrol ediliyor..."
    python manage.py createsuperuser --noinput >/dev/null 2>&1 \
        && echo "   Yönetici hesabı oluşturuldu: $DJANGO_SUPERUSER_USERNAME" \
        || echo "   Yönetici hesabı zaten mevcut."
fi

if [ "$DYS_SEED_DEMO" = "1" ]; then
    echo ">> Demo verileri yükleniyor..."
    python manage.py seed_demo --with-documents
fi

exec "$@"
