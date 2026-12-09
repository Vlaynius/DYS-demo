import json
import sqlite3
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase, override_settings
from unittest import skipUnless

from accounts.models import Department, User
from audit.models import AuditLog
from documents.models import Category, Document
from documents.tests.base import DYSTestCase


class SeedDemoTests(DYSTestCase):
    def test_tc_yk_01_seed_demo_is_idempotent(self):
        """TC-YK-01: Demo verisi komutu tekrar çalıştırıldığında kayıtları çoğaltmaz."""
        out = StringIO()
        call_command("seed_demo", "--with-documents", "--password", "Demo.Test.2026", stdout=out)
        counts = (User.objects.count(), Department.objects.count(), Category.objects.count(), Document.objects.count())
        call_command("seed_demo", "--with-documents", stdout=StringIO())
        self.assertEqual(
            counts,
            (User.objects.count(), Department.objects.count(), Category.objects.count(), Document.objects.count()),
        )
        self.assertTrue(User.objects.get(username="ik.mudur").check_password("Demo.Test.2026"))
        self.assertEqual(Document.objects.filter(document_no__isnull=False).count(), counts[3])
        # Demo belgeleri arama dizinine alınmış olmalı.
        self.assertTrue(Document.objects.filter(search_text__contains="politika").exists())


class BenchmarkCommandTests(DYSTestCase):
    def test_tc_yk_02_benchmark_runs_and_cleans_up(self):
        """TC-YK-02: Performans ölçüm komutu rapor üretir ve sentetik verileri siler."""
        before = Document.objects.count()
        with tempfile.TemporaryDirectory() as tmp:
            call_command("benchmark", "--docs", "40", "--repeat", "2", "--output-dir", tmp, stdout=StringIO())
            reports = list(Path(tmp).glob("benchmark_*.json"))
            self.assertEqual(len(reports), 1)
            data = json.loads(reports[0].read_text(encoding="utf-8"))
            self.assertEqual(len(data["sonuclar"]), 12)
            self.assertGreater(data["ortam"]["islem_kaydi_sayisi"], 0)
            self.assertTrue(all(r["ortalama_ms"] >= 0 for r in data["sonuclar"]))
        self.assertEqual(Document.objects.count(), before)
        self.assertFalse(User.objects.filter(username__startswith="bench_").exists())
        self.assertFalse(AuditLog.objects.filter(username__startswith="bench_").exists())


@skipUnless(connection.vendor == "sqlite", "Yedekleme komutu SQLite içindir")
class BackupCommandTests(TransactionTestCase):
    """Yedekleme gerçek bir veritabanı dosyası gerektirdiği için ayrı bir SQLite dosyası kullanılır."""

    def test_tc_yk_03_backup_creates_consistent_copy(self):
        """TC-YK-03: Yedek, bütünlük kontrolünden geçen veritabanı kopyası ve belge arşivi içerir."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            db_file = tmp / "kaynak.sqlite3"
            con = sqlite3.connect(db_file)
            con.execute("CREATE TABLE ornek (id INTEGER PRIMARY KEY, ad TEXT)")
            con.execute("INSERT INTO ornek (ad) VALUES ('Şartname')")
            con.commit()
            con.close()
            media = tmp / "belgeler"
            (media / "documents").mkdir(parents=True)
            (media / "documents" / "a.txt").write_text("içerik", encoding="utf-8")

            settings_dict = dict(connection.settings_dict)
            original_name = settings_dict["NAME"]
            connection.settings_dict["NAME"] = str(db_file)
            try:
                with override_settings(MEDIA_ROOT=media):
                    for _ in range(3):
                        call_command("backup", "--output-dir", str(tmp / "yedek"), "--keep", "2", stdout=StringIO())
            finally:
                connection.settings_dict["NAME"] = original_name

            backups = sorted((tmp / "yedek").glob("dys_yedek_*"))
            self.assertLessEqual(len(backups), 2)  # en fazla 2 yedek tutulur
            latest = backups[-1]
            copy = sqlite3.connect(latest / "dys.sqlite3")
            self.assertEqual(copy.execute("SELECT ad FROM ornek").fetchone()[0], "Şartname")
            copy.close()
            with zipfile.ZipFile(latest / "belgeler.zip") as zf:
                self.assertIn("documents/a.txt", [n.replace("\\", "/") for n in zf.namelist()])
