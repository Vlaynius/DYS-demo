import os
from datetime import date

from django.urls import reverse
from django.utils import timezone

from audit.models import AuditLog
from documents.models import Document, DocumentVersion
from documents.services import add_months_years

from .base import DYSTestCase


class ArchiveTests(DYSTestCase):
    def setUp(self):
        self.doc = self.make_document(self.ik_staff, Document.Confidentiality.INTERNAL, "Arşivlenecek belge")

    def test_tc_ds_01_manager_archives_with_retention(self):
        """TC-DS-01: Birim yöneticisi belgeyi arşivler; saklama süresi kategoriden hesaplanır."""
        self.login(self.ik_manager)
        response = self.client.post(reverse("documents:archive", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, Document.Status.ARCHIVED)
        self.assertEqual(self.doc.archived_by, self.ik_manager)
        self.assertEqual(self.doc.retention_until, add_months_years(timezone.localdate(), 10))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.DOC_ARCHIVE).exists())

    def test_tc_ds_02_staff_cannot_archive(self):
        """TC-DS-02: Personel (belge sahibi olsa da) arşivleme yapamaz."""
        self.login(self.ik_staff)
        response = self.client.post(reverse("documents:archive", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 403)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, Document.Status.ACTIVE)

    def test_tc_ds_03_archived_document_is_read_only(self):
        """TC-DS-03: Arşivdeki belge düzenlenemez, sürüm eklenemez, silinemez."""
        Document.objects.filter(pk=self.doc.pk).update(status=Document.Status.ARCHIVED)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("documents:edit", args=[self.doc.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("documents:version_upload", args=[self.doc.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("documents:trash_document", args=[self.doc.pk])).status_code, 403)

    def test_tc_ds_04_unarchive(self):
        """TC-DS-04: Arşivden çıkarma."""
        Document.objects.filter(pk=self.doc.pk).update(status=Document.Status.ARCHIVED)
        self.login(self.ik_manager)
        self.client.post(reverse("documents:unarchive", args=[self.doc.pk]))
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, Document.Status.ACTIVE)
        self.assertIsNone(self.doc.retention_until)

    def test_tc_ds_05_get_request_not_allowed(self):
        """TC-DS-05: Durum değiştiren işlemler GET ile yapılamaz (CSRF koruması için yalnızca POST)."""
        self.login(self.ik_manager)
        response = self.client.get(reverse("documents:archive", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 405)

    def test_tc_ds_06_retention_leap_year(self):
        """TC-DS-06: 29 Şubat'tan itibaren saklama süresi hesaplaması."""
        self.assertEqual(add_months_years(date(2028, 2, 29), 1), date(2029, 2, 28))
        self.assertEqual(add_months_years(date(2026, 5, 10), 10), date(2036, 5, 10))


class TrashTests(DYSTestCase):
    def setUp(self):
        self.doc = self.make_document(self.ik_staff, Document.Confidentiality.INTERNAL, "Silinecek belge")

    def test_tc_ds_07_owner_moves_to_trash(self):
        """TC-DS-07: Sahibi belgeyi çöp kutusuna taşır; belge listeden kalkar, yönetici görür."""
        self.login(self.ik_staff)
        response = self.client.post(reverse("documents:trash_document", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, Document.Status.TRASHED)
        self.assertIsNotNone(self.doc.trashed_at)
        self.assertEqual(self.client.get(reverse("documents:detail", args=[self.doc.pk])).status_code, 404)

        self.login(self.admin)
        response = self.client.get(reverse("documents:trash"))
        self.assertIn(self.doc.pk, [d.pk for d in response.context["page_obj"].object_list])

    def test_tc_ds_08_admin_restores(self):
        """TC-DS-08: Sistem yöneticisi çöp kutusundan geri yükler."""
        Document.objects.filter(pk=self.doc.pk).update(status=Document.Status.TRASHED)
        self.login(self.admin)
        self.client.post(reverse("documents:restore", args=[self.doc.pk]))
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, Document.Status.ACTIVE)

    def test_tc_ds_09_purge_removes_records_and_files(self):
        """TC-DS-09: Kalıcı silme veritabanı kayıtlarını ve diskteki dosyaları siler; iz kaydı kalır."""
        self.services_add_second_version()
        paths = [v.file.path for v in self.doc.versions.all()]
        self.assertTrue(all(os.path.exists(p) for p in paths))
        Document.objects.filter(pk=self.doc.pk).update(status=Document.Status.TRASHED)

        self.login(self.admin)
        response = self.client.post(reverse("documents:purge", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Document.objects.filter(pk=self.doc.pk).exists())
        self.assertFalse(DocumentVersion.objects.filter(document_id=self.doc.pk).exists())
        self.assertFalse(any(os.path.exists(p) for p in paths))
        log = AuditLog.objects.get(action=AuditLog.Action.DOC_PURGE)
        self.assertEqual(log.object_id, str(self.doc.pk))
        self.assertEqual(log.details["versions"], 2)

    def test_tc_ds_10_purge_only_from_trash(self):
        """TC-DS-10: Çöp kutusunda olmayan belge kalıcı silinemez."""
        self.login(self.admin)
        response = self.client.post(reverse("documents:purge", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())

    def test_tc_ds_11_manager_cannot_purge(self):
        """TC-DS-11: Birim yöneticisi kalıcı silme yapamaz (çöp kutusundaki belgeyi göremez)."""
        Document.objects.filter(pk=self.doc.pk).update(status=Document.Status.TRASHED)
        self.login(self.ik_manager)
        response = self.client.post(reverse("documents:purge", args=[self.doc.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())

    def services_add_second_version(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from documents import services
        from documents.sample_files import make_simple_pdf

        services.add_version(self.doc, self.ik_staff, SimpleUploadedFile("v2.pdf", make_simple_pdf(["v2"])))
