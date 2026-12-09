from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from documents.models import Document, Tag
from documents.sample_files import make_text

from .base import DYSTestCase

C = Document.Confidentiality


class SearchAndFilterTests(DYSTestCase):
    def setUp(self):
        self.contract = self.make_document(
            self.ik_staff, C.PUBLIC, "Temizlik Hizmet Sözleşmesi", category=self.subcategory, filename="temizlik.pdf"
        )
        self.contract.tags.set([Tag.objects.create(name="tedarikçi"), Tag.objects.create(name="sözleşme")])
        self.budget = self.make_document(
            self.ik_staff,
            C.INTERNAL,
            "Bütçe Raporu 2026",
            description="yıllık mali tablo",
            filename="butce.txt",
            content=make_text(["Bütçe"]),
        )
        self.salary = self.make_document(self.muh_staff, C.CONFIDENTIAL, "Gizli Maaş Listesi", filename="maas.pdf")
        self.login(self.ik_staff)

    def search(self, url_name="documents:list", **params):
        response = self.client.get(reverse(url_name), params)
        self.assertEqual(response.status_code, 200)
        return [doc.pk for doc in response.context["page_obj"].object_list]

    def test_tc_ar_01_search_by_title(self):
        """TC-AR-01: Başlıkta arama."""
        self.assertEqual(self.search(q="sözleşme"), [self.contract.pk])

    def test_tc_ar_02_search_by_description(self):
        """TC-AR-02: Açıklamada arama."""
        self.assertEqual(self.search(q="mali"), [self.budget.pk])

    def test_tc_ar_03_search_by_tag(self):
        """TC-AR-03: Etiket adında arama."""
        self.assertEqual(self.search(q="tedarik"), [self.contract.pk])

    def test_tc_ar_04_search_by_file_name(self):
        """TC-AR-04: Yüklenen dosyanın orijinal adında arama."""
        self.assertEqual(self.search(q="butce"), [self.budget.pk])

    def test_tc_ar_05_search_by_document_number(self):
        """TC-AR-05: Belge numarası ile arama."""
        self.assertEqual(self.search(q=self.budget.document_no), [self.budget.pk])

    def test_tc_ar_06_multiple_terms_are_combined_with_and(self):
        """TC-AR-06: Çok kelimeli aramada tüm kelimeler eşleşmelidir (VE)."""
        self.assertEqual(self.search(q="bütçe 2026"), [self.budget.pk])
        self.assertEqual(self.search(q="bütçe temizlik"), [])

    def test_tc_ar_07_no_duplicate_rows(self):
        """TC-AR-07: Hem başlık hem etiket eşleşse de belge listede bir kez görünür."""
        self.assertEqual(self.search(q="sözleşme").count(self.contract.pk), 1)

    def test_tc_ar_08_category_filter_includes_subcategories(self):
        """TC-AR-08: Üst kategori filtresi alt kategorideki belgeleri de getirir."""
        self.assertEqual(set(self.search(category=self.category.pk)), {self.contract.pk, self.budget.pk})
        self.assertEqual(self.search(category=self.subcategory.pk), [self.contract.pk])

    def test_tc_ar_09_file_type_filter(self):
        """TC-AR-09: Dosya türüne göre filtreleme."""
        self.assertEqual(self.search(file_type="txt"), [self.budget.pk])

    def test_tc_ar_10_date_filter(self):
        """TC-AR-10: Tarih aralığına göre filtreleme."""
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        today = timezone.localdate().isoformat()
        self.assertEqual(self.search(date_from=tomorrow), [])
        self.assertEqual(len(self.search(date_from=today, date_to=today)), 2)

    def test_tc_ar_11_search_respects_permissions(self):
        """TC-AR-11: Arama sonuçları yetki kurallarına uyar (gizli belge sızmaz)."""
        self.assertEqual(self.search(q="maaş"), [])
        self.login(self.admin)
        self.assertEqual(self.search(q="maaş"), [self.salary.pk])

    def test_tc_ar_12_owner_and_tag_filter(self):
        """TC-AR-12: 'Yalnızca benim' ve etiket filtresi."""
        self.login(self.ik_staff2)
        self.assertEqual(self.search(owner="me"), [])
        tag = Tag.objects.get(name="tedarikçi")
        self.assertEqual(self.search(tag=tag.pk), [self.contract.pk])

    def test_tc_ar_13_archived_documents_listed_separately(self):
        """TC-AR-13: Arşivlenen belge aktif listede değil, arşiv listesinde görünür."""
        Document.objects.filter(pk=self.budget.pk).update(status=Document.Status.ARCHIVED)
        self.assertNotIn(self.budget.pk, self.search())
        self.assertEqual(self.search("documents:archive_list"), [self.budget.pk])

    def test_tc_ar_14_sorting(self):
        """TC-AR-14: Başlığa göre sıralama."""
        self.assertEqual(self.search(sort="title"), [self.budget.pk, self.contract.pk])

    def test_tc_ar_15_invalid_filter_values_do_not_crash(self):
        """TC-AR-15: Geçersiz filtre değerleri sistem hatasına yol açmaz."""
        response = self.client.get(reverse("documents:list"), {"category": "abc", "date_from": "31-31-2026", "sort": "drop"})
        self.assertEqual(response.status_code, 200)

    def test_tc_ar_17_turkish_case_and_character_insensitive(self):
        """TC-AR-17: Türkçe büyük/küçük harf ve karakter duyarsız arama (İ/i, I/ı, Ş/ş, ö/o ...)."""
        spec = self.make_document(self.ik_staff, C.PUBLIC, "TEKNİK ŞARTNAME", filename="sartname.pdf")
        izin = self.make_document(self.ik_staff, C.PUBLIC, "İzin Formu")
        isik = self.make_document(self.ik_staff, C.PUBLIC, "IŞIK Tesisatı Raporu")
        cases = {
            "şartname": spec,
            "Şartname": spec,
            "sartname": spec,
            "teknik": spec,
            "izin": izin,
            "İZİN": izin,
            "ışık": isik,
            "isik": isik,
            "tesisati": isik,
            "SÖZLEŞME": self.contract,
            "sozlesme": self.contract,
            "BÜTÇE": self.budget,
        }
        for query, expected in cases.items():
            with self.subTest(q=query):
                self.assertIn(expected.pk, self.search(q=query))

    def test_tc_ar_18_search_index_follows_changes(self):
        """TC-AR-18: Başlık, etiket ve yeni sürüm dosya adı değiştiğinde arama hemen güncellenir."""
        self.assertEqual(self.search(q="yenibaslik"), [])
        self.client.post(
            reverse("documents:edit", args=[self.budget.pk]),
            {
                "title": "Yenibaşlık",
                "description": self.budget.description,
                "category": self.category.pk,
                "confidentiality": "INTERNAL",
                "tags_text": "Öncelikli",
            },
        )
        self.assertEqual(self.search(q="yenibaslik"), [self.budget.pk])
        self.assertEqual(self.search(q="ONCELIKLI"), [self.budget.pk])
        self.assertEqual(self.search(q="mali"), [self.budget.pk])  # açıklama korunur

        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.post(
            reverse("documents:version_upload", args=[self.budget.pk]),
            {"file": SimpleUploadedFile("Revize_Çizelge.txt", b"revize")},
        )
        self.assertEqual(self.search(q="cizelge"), [self.budget.pk])

    def test_tc_ar_16_pagination_keeps_filters(self):
        """TC-AR-16: Sayfalama bağlantıları arama kriterlerini korur."""
        for i in range(25):
            self.make_document(self.ik_staff, C.INTERNAL, f"Toplu belge {i}")
        response = self.client.get(reverse("documents:list"), {"q": "Toplu"})
        self.assertEqual(response.context["page_obj"].paginator.count, 25)
        self.assertContains(response, "q=Toplu&amp;page=2")
