from django.urls import reverse

from audit.models import AuditLog
from documents.forms import CategoryForm, DocumentCreateForm
from documents.models import Category, Document

from .base import DYSTestCase, pdf_file


class CategoryDepartmentAccessTests(DYSTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.ik_root = Category.objects.create(name="İnsan Kaynakları", department=cls.dept_ik)
        cls.ik_child = Category.objects.create(name="İzin Formları", parent=cls.ik_root, department=cls.dept_ik)
        cls.muh_root = Category.objects.create(name="Mali İşler", department=cls.dept_muh)

    def category_names(self, user, url_name="documents:category_list"):
        self.login(user)
        response = self.client.get(reverse(url_name))
        return {c.name for c in response.context["categories"]}

    def test_tc_kb_01_category_list_by_department(self):
        """TC-KB-01: Kategori listesinde ortak kategoriler + yalnızca kendi biriminin kategorileri görünür."""
        self.assertEqual(
            self.category_names(self.muh_staff), {"Genel", "Alt Kategori", "Mali İşler"}
        )
        self.assertEqual(
            self.category_names(self.ik_staff), {"Genel", "Alt Kategori", "İnsan Kaynakları", "İzin Formları"}
        )
        self.assertEqual(len(self.category_names(self.admin)), 5)

    def test_tc_kb_02_upload_form_only_offers_allowed_categories(self):
        """TC-KB-02: Belge yükleme ve filtre listelerinde başka birimin kategorileri çıkmaz."""
        self.login(self.muh_staff)
        response = self.client.get(reverse("documents:create"))
        offered = set(response.context["form"].fields["category"].queryset.values_list("name", flat=True))
        self.assertEqual(offered, {"Genel", "Alt Kategori", "Mali İşler"})
        response = self.client.get(reverse("documents:list"))
        offered = set(response.context["form"].fields["category"].queryset.values_list("name", flat=True))
        self.assertNotIn("İzin Formları", offered)

    def test_tc_kb_03_upload_to_other_department_category_rejected(self):
        """TC-KB-03: Form elle değiştirilip başka birimin kategorisi gönderilse de belge oluşturulmaz."""
        self.login(self.muh_staff)
        response = self.client.post(
            reverse("documents:create"),
            {
                "title": "Sızma denemesi",
                "category": self.ik_child.pk,
                "confidentiality": Document.Confidentiality.INTERNAL,
                "file": pdf_file(),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("category", response.context["form"].errors)
        self.assertFalse(Document.objects.filter(title="Sızma denemesi").exists())

        # Kendi biriminin kategorisine yükleme başarılı.
        response = self.client.post(
            reverse("documents:create"),
            {
                "title": "Fatura",
                "category": self.muh_root.pk,
                "confidentiality": Document.Confidentiality.INTERNAL,
                "file": pdf_file(),
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_tc_kb_04_manager_cannot_edit_other_or_shared_categories(self):
        """TC-KB-04: Birim yöneticisi başka birimin kategorisini göremez (404), ortak kategoriyi düzenleyemez (403)."""
        self.login(self.muh_manager)
        self.assertEqual(self.client.get(reverse("documents:category_edit", args=[self.ik_root.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("documents:category_delete", args=[self.ik_child.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("documents:category_edit", args=[self.category.pk])).status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.ACCESS_DENIED, user=self.muh_manager).exists())
        self.assertEqual(self.client.get(reverse("documents:category_edit", args=[self.muh_root.pk])).status_code, 200)
        self.assertTrue(Category.objects.filter(pk=self.ik_child.pk).exists())

    def test_tc_kb_05_manager_categories_belong_to_own_department(self):
        """TC-KB-05: Birim yöneticisinin oluşturduğu kategori otomatik olarak kendi birimine bağlanır."""
        self.login(self.muh_manager)
        response = self.client.post(
            reverse("documents:category_create"),
            # Formda birim alanı yoktur; elle gönderilen değer yok sayılır.
            {"name": "Bütçe", "parent": self.category.pk, "department": self.dept_ik.pk, "is_active": "on"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Category.objects.get(name="Bütçe").department, self.dept_muh)

    def test_tc_kb_06_child_inherits_parent_department(self):
        """TC-KB-06: Birime bağlı kategorinin alt kategorisi aynı birime ait olur; farklı birim seçilemez."""
        form = CategoryForm(data={"name": "Bordrolar", "parent": self.ik_root.pk, "is_active": True}, user=self.admin)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().department, self.dept_ik)

        form = CategoryForm(
            data={"name": "Yanlış", "parent": self.ik_root.pk, "department": self.dept_muh.pk, "is_active": True},
            user=self.admin,
        )
        self.assertFalse(form.is_valid())

        # Altında İK kategorisi olan kategori Muhasebe birimine taşınamaz.
        form = CategoryForm(
            instance=self.ik_root,
            data={"name": "İnsan Kaynakları", "department": self.dept_muh.pk, "is_active": True},
            user=self.admin,
        )
        self.assertFalse(form.is_valid())

    def test_tc_kb_07_reading_is_still_governed_by_confidentiality(self):
        """TC-KB-07: Belgenin okunması gizlilik düzeyine bağlıdır: İK kategorisindeki "kurum geneli" belge
        Muhasebe'ye görünür, "birim içi" belge görünmez."""
        public = self.make_document(self.ik_staff, Document.Confidentiality.PUBLIC, "Duyuru", category=self.ik_child)
        internal = self.make_document(self.ik_staff, Document.Confidentiality.INTERNAL, "İç", category=self.ik_child)
        self.login(self.muh_staff)
        self.assertEqual(self.client.get(reverse("documents:detail", args=[public.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("documents:detail", args=[internal.pk])).status_code, 404)

    def test_tc_kb_08_edit_keeps_current_category_valid(self):
        """TC-KB-08: Belge düzenlenirken mevcut kategorisi (artık seçilemese bile) geçerli kalır."""
        document = self.make_document(self.ik_staff, category=self.ik_child)
        self.ik_staff.department = self.dept_muh  # personel birim değiştirdi
        self.ik_staff.save()
        form = DocumentCreateForm(user=self.ik_staff)
        self.assertNotIn(self.ik_child, form.fields["category"].queryset)
        from documents.forms import DocumentForm

        form = DocumentForm(
            instance=document,
            user=self.ik_staff,
            data={"title": "Yeni başlık", "category": self.ik_child.pk, "confidentiality": document.confidentiality},
        )
        self.assertTrue(form.is_valid(), form.errors)


class DropzoneMarkupTests(DYSTestCase):
    def test_tc_by_08_upload_forms_have_dropzone(self):
        """TC-BY-08: Yükleme ve sürüm formlarında sürükle-bırak alanı ve betiği bulunur."""
        self.login(self.ik_staff)
        response = self.client.get(reverse("documents:create"))
        self.assertContains(response, "data-dropzone")
        self.assertContains(response, 'data-title-target="id_title"')
        self.assertContains(response, "js/dropzone.js")
        document = self.make_document(self.ik_staff)
        response = self.client.get(reverse("documents:version_upload", args=[document.pk]))
        self.assertContains(response, "data-dropzone")
