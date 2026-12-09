"""Veritabanı ve belge dosyalarının yedeği.

    python manage.py backup [--keep 10]

SQLite dosyası WAL kipinde çalışırken dosyayı doğrudan kopyalamak tutarsız
(yarım) bir yedek üretebilir. Bu yüzden SQLite'ın çevrimiçi yedekleme API'si
kullanılır: sistem çalışırken bile tutarlı bir anlık görüntü alınır.
"""
import shutil
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = "Veritabanını ve yüklenen belgeleri yedekler (yedekler/ klasörüne)."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=10, help="Saklanacak en fazla yedek sayısı (eskiler silinir)")
        parser.add_argument("--output-dir", default=None, help="Yedek klasörü (varsayılan: DYS_BACKUP_DIR)")

    def handle(self, *args, **opts):
        if connection.vendor != "sqlite":
            raise CommandError("Bu komut SQLite içindir. PostgreSQL için pg_dump kullanın (bkz. scripts/backup.sh).")

        base = Path(opts["output_dir"] or settings.DYS_BACKUP_DIR)
        stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        target = base / f"dys_yedek_{stamp}"
        counter = 2
        while target.exists():  # aynı saniyede alınan ikinci yedek önceki yedeğin üzerine yazmasın
            target = base / f"dys_yedek_{stamp}_{counter}"
            counter += 1
        target.mkdir(parents=True)

        db_path = Path(connection.settings_dict["NAME"])
        db_copy = target / "dys.sqlite3"
        source = sqlite3.connect(db_path)
        destination = sqlite3.connect(db_copy)
        try:
            with destination:
                source.backup(destination)
            check = destination.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            destination.close()
            source.close()
        if check != "ok":
            raise CommandError(f"Yedeklenen veritabanı bütünlük kontrolünden geçemedi: {check}")
        self.stdout.write(f"Veritabanı yedeklendi: {db_copy} ({db_copy.stat().st_size / 1024:.0f} KB, bütünlük: ok)")

        media = Path(settings.MEDIA_ROOT)
        if media.exists():
            archive = shutil.make_archive(str(target / "belgeler"), "zip", root_dir=media)
            self.stdout.write(f"Belgeler yedeklendi: {archive} ({Path(archive).stat().st_size / 1024:.0f} KB)")
        else:
            self.stdout.write("Belge klasörü henüz yok, atlandı.")

        backups = sorted(p for p in base.glob("dys_yedek_*") if p.is_dir())
        for old in backups[: max(0, len(backups) - opts["keep"])]:
            shutil.rmtree(old, ignore_errors=True)
            self.stdout.write(f"Eski yedek silindi: {old.name}")

        self.stdout.write(self.style.SUCCESS(f"Yedekleme tamamlandı: {target}"))
