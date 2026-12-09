import hashlib
import os
import re

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from audit.models import AuditLog
from documents.models import Document
from documents.sample_files import make_simple_pdf

from .base import PDF_BYTES, DYSTestCase, pdf_file


def read_response(response):
    content = b"".join(response.streaming_content)
    response.close()
    return content


class UploadTests(DYSTestCase):
    def post_document(self, file, **overrides):
        data = {
            "title": "Hizmet alım sözleşmesi",
            "description": "Temizlik hizmeti",
            "category": self.category.pk,
            "confidentiality": "INTERNAL",
            "tags_text": "sözleşme, tedarikçi, Sözleşme",
            "file": file,
        }
        data.update(overrides)
        return self.client.post(reverse("documents:create"), data)

    def test_tc_by_01_valid_pdf_upload(self):
        """TC-BY-01: Geçerli PDF yükleme; belge no, sürüm, özet, saklama adı ve kayıt kontrolü."""
        self.login(self.ik_staff)
        response = self.post_document(pdf_file("Sözleşme.pdf"))
        self.assertEqual(response.status_code, 302)

        document = Document.objects.get()
        self.assertRegex(document.document_no, r"^DYS-\d{4}-\d{6}$")
        self.assertEqual(document.owner, self.ik_staff)
        self.assertEqual(document.department, self.dept_ik)
        # Aynı etiket büyük/küçük harf farkıyla iki kez yazıldı; tek etiket oluşmalı.
        self.assertEqual(sorted(document.tags.values_list("name", flat=True)), ["sözleşme", "tedarikçi"])

        version = document.versions.get()
        self.assertEqual(version.version_no, 1)
        self.assertEqual(version.original_name, "Sözleşme.pdf")
        self.assertEqual(version.extension, "pdf")
        self.assertEqual(version.file_size, len(PDF_BYTES))
        self.assertEqual(version.checksum_sha256, hashlib.sha256(PDF_BYTES).hexdigest())
        # Diskte orijinal adla değil UUID ile saklanır.
        self.assertRegex(os.path.basename(version.file.name), r"^[0-9a-f]{32}\.pdf$")
        self.assertTrue(os.path.exists(version.file.path))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.DOC_CREATE, object_id=str(document.pk)).exists())

    def test_tc_by_02_disallowed_extension_rejected(self):
        """TC-BY-02: İzin verilmeyen uzantı (.exe) reddedilir."""
        self.login(self.ik_staff)
        response = self.post_document(SimpleUploadedFile("program.exe", b"MZ\x90\x00binary"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("kabul edilmiyor", str(response.context["form"].errors["file"]))
        self.assertEqual(Document.objects.count(), 0)

    def test_tc_by_03_spoofed_extension_rejected(self):
        """TC-BY-03: Uzantısı .pdf yapılmış çalıştırılabilir dosya içerik imzasından yakalanır."""
        self.login(self.ik_staff)
        response = self.post_document(SimpleUploadedFile("fatura.pdf", b"MZ\x90\x00 this is not a pdf"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("uyuşmuyor", str(response.context["form"].errors["file"]))
        self.assertEqual(Document.objects.count(), 0)

    @override_settings(DYS_MAX_UPLOAD_MB=0.001)  # ~1 KB
    def test_tc_by_04_oversized_file_rejected(self):
        """TC-BY-04: Boyut sınırını aşan dosya reddedilir."""
        self.login(self.ik_staff)
        big = b"%PDF-1.4\n" + b"0" * 5000
        response = self.post_document(SimpleUploadedFile("buyuk.pdf", big))
        self.assertEqual(response.status_code, 200)
        self.assertIn("boyutu", str(response.context["form"].errors["file"]))
        self.assertEqual(Document.objects.count(), 0)

    def test_tc_by_05_empty_file_rejected(self):
        """TC-BY-05: Boş dosya reddedilir."""
        self.login(self.ik_staff)
        response = self.post_document(SimpleUploadedFile("bos.pdf", b""))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors.get("file"))
        self.assertEqual(Document.objects.count(), 0)

    def test_tc_by_06_text_with_binary_content_rejected(self):
        """TC-BY-06: İkili veri içeren .txt dosyası reddedilir."""
        self.login(self.ik_staff)
        response = self.post_document(SimpleUploadedFile("not.txt", b"abc\x00\x01\x02"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Document.objects.count(), 0)

    def test_tc_by_07_required_fields(self):
        """TC-BY-07: Başlık ve kategori zorunludur."""
        self.login(self.ik_staff)
        response = self.post_document(pdf_file(), title="", category="")
        self.assertEqual(response.status_code, 200)
        errors = response.context["form"].errors
        self.assertIn("title", errors)
        self.assertIn("category", errors)


class VersionAndDownloadTests(DYSTestCase):
    def setUp(self):
        self.doc = self.make_document(self.ik_staff, filename="rapor.pdf")

    def test_tc_sr_01_new_version_increments_and_keeps_history(self):
        """TC-SR-01: Yeni sürüm yükleme; numara artar, eski sürüm korunur."""
        self.login(self.ik_staff)
        new_content = make_simple_pdf(["İkinci sürüm"])
        response = self.client.post(
            reverse("documents:version_upload", args=[self.doc.pk]),
            {"file": pdf_file("rapor_v2.pdf", new_content), "note": "Düzeltmeler yapıldı"},
        )
        self.assertEqual(response.status_code, 302)
        versions = list(self.doc.versions.order_by("version_no"))
        self.assertEqual([v.version_no for v in versions], [1, 2])
        self.assertEqual(versions[1].note, "Düzeltmeler yapıldı")
        self.assertTrue(os.path.exists(versions[0].file.path))
        self.assertTrue(os.path.exists(versions[1].file.path))
        self.assertEqual(Document.objects.get(pk=self.doc.pk).current_version.version_no, 2)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.VERSION_UPLOAD).exists())

    def test_tc_sr_02_version_upload_forbidden_for_viewer(self):
        """TC-SR-02: Okuyucu aynı birimdeki belgeye sürüm ekleyemez."""
        self.login(self.ik_viewer)
        response = self.client.post(
            reverse("documents:version_upload", args=[self.doc.pk]), {"file": pdf_file("x.pdf")}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.doc.versions.count(), 1)

    def test_tc_gr_01_download_returns_exact_file(self):
        """TC-GR-01: İndirilen dosya yüklenen dosyayla bayt bayt aynıdır."""
        self.login(self.ik_staff2)
        version = self.doc.versions.get()
        response = self.client.get(reverse("documents:download", args=[self.doc.pk, version.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(hashlib.sha256(read_response(response)).hexdigest(), version.checksum_sha256)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.DOC_DOWNLOAD, username="ik_personel2").exists())

    def test_tc_gr_02_inline_preview(self):
        """TC-GR-02: PDF önizleme satır içi (inline) sunulur ve aynı kaynaklı iframe'e izin verilir."""
        self.login(self.ik_staff)
        version = self.doc.versions.get()
        response = self.client.get(reverse("documents:download", args=[self.doc.pk, version.pk]) + "?inline=1")
        read_response(response)
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.DOC_PREVIEW).exists())

    def test_tc_gr_03_turkish_filename_in_download_header(self):
        """TC-GR-03: Türkçe karakterli dosya adı indirmede bozulmadan iletilir (RFC 5987)."""
        doc = self.make_document(self.ik_staff, filename="Şartname_Öğrenci.pdf")
        self.login(self.ik_staff)
        version = doc.versions.get()
        response = self.client.get(reverse("documents:download", args=[doc.pk, version.pk]))
        read_response(response)
        self.assertIn("filename*=utf-8''", response["Content-Disposition"])
        self.assertIn("%C5%9Eartname", response["Content-Disposition"])

    def test_tc_gr_04_download_unauthorized(self):
        """TC-GR-04: Başka birimin kullanıcısı birim içi belgeyi indiremez."""
        self.login(self.muh_staff)
        version = self.doc.versions.get()
        response = self.client.get(reverse("documents:download", args=[self.doc.pk, version.pk]))
        self.assertEqual(response.status_code, 404)

    def test_tc_gr_05_version_of_other_document_not_reachable(self):
        """TC-GR-05: Başka belgenin sürüm numarası URL'de kullanılarak dosyaya ulaşılamaz."""
        secret = self.make_document(self.muh_staff, Document.Confidentiality.CONFIDENTIAL)
        self.login(self.ik_staff)
        other_version = secret.versions.get()
        response = self.client.get(reverse("documents:download", args=[self.doc.pk, other_version.pk]))
        self.assertEqual(response.status_code, 404)

    def test_tc_gr_06_duplicate_content_warning(self):
        """TC-GR-06: Aynı içerik ikinci kez yüklendiğinde kullanıcı uyarılır."""
        self.login(self.ik_staff)
        response = self.client.post(
            reverse("documents:create"),
            {
                "title": "Kopya",
                "category": self.category.pk,
                "confidentiality": "INTERNAL",
                "file": pdf_file("kopya.pdf", PDF_BYTES),
            },
            follow=True,
        )
        messages = [str(m) for m in response.context["messages"]]
        self.assertTrue(any(self.doc.document_no in m for m in messages), messages)

    def test_tc_gr_07_missing_file_on_disk_returns_404(self):
        """TC-GR-07: Dosya diskten silinmişse sistem hata vermeden 404 döner."""
        version = self.doc.versions.get()
        os.remove(version.file.path)
        self.login(self.ik_staff)
        response = self.client.get(reverse("documents:download", args=[self.doc.pk, version.pk]))
        self.assertEqual(response.status_code, 404)


class SamplePdfTests(DYSTestCase):
    def test_generated_pdf_has_valid_xref_offsets(self):
        """Demo/test PDF üreticisinin çapraz başvuru tablosu doğru ofsetleri gösterir."""
        data = make_simple_pdf(["Deneme"])
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        startxref = int(re.search(rb"startxref\n(\d+)", data).group(1))
        self.assertTrue(data[startxref:].startswith(b"xref"))
        offsets = [int(o) for o in re.findall(rb"(\d{10}) 00000 n", data)]
        for number, offset in enumerate(offsets, start=1):
            self.assertTrue(data[offset:].startswith(b"%d 0 obj" % number))

    def test_allowed_extensions_setting(self):
        """Çalıştırılabilir ve betik içerebilen türler (exe, svg, html) izinli listede yoktur."""
        for ext in ("exe", "svg", "html", "js", "bat"):
            self.assertNotIn(ext, settings.DYS_ALLOWED_EXTENSIONS)
        self.assertIn("pdf", settings.DYS_ALLOWED_EXTENSIONS)
