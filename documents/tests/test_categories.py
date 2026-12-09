from django.urls import reverse

from documents.forms import CategoryForm
from documents.models import Category

from .base import DYSTestCase


class CategoryTests(DYSTestCase):
    def test_tc_kt_01_manager_creates_category(self):
        """TC-KT-01: Birim yöneticisi alt kategori oluşturur."""
        self.login(self.ik_manager)
        response = self.client.post(
            reverse("documents:category_create"),
            {"name": "Bordrolar", "parent": self.category.pk, "retention_years": 10, "is_active": "on"},
        )
        self.assertEqual(response.status_code, 302)
        created = Category.objects.get(name="Bordrolar")
        self.assertEqual(created.parent, self.category)
        self.assertEqual(created.full_path, "Genel / Bordrolar")

    def test_tc_kt_02_staff_cannot_manage_categories(self):
        """TC-KT-02: Personel kategori oluşturamaz."""
        self.login(self.ik_staff)
        self.assertEqual(self.client.get(reverse("documents:category_create")).status_code, 403)
        # Ama kategori listesini görebilir.
        self.assertEqual(self.client.get(reverse("documents:category_list")).status_code, 200)

    def test_tc_kt_03_duplicate_root_name_rejected(self):
        """TC-KT-03: Aynı seviyede aynı adlı kategori (büyük/küçük harf duyarsız) oluşturulamaz."""
        form = CategoryForm(data={"name": "genel", "is_active": True})
        self.assertFalse(form.is_valid())
        form = CategoryForm(data={"name": "Genel", "parent": self.category.pk, "is_active": True})
        self.assertTrue(form.is_valid(), form.errors)  # farklı seviyede aynı ad serbest

    def test_tc_kt_04_cycle_prevented(self):
        """TC-KT-04: Kategori kendi alt kategorisinin altına taşınamaz (döngü engeli)."""
        form = CategoryForm(
            instance=self.category, data={"name": "Genel", "parent": self.subcategory.pk, "is_active": True}
        )
        self.assertFalse(form.is_valid())
        self.assertIn("parent", form.errors)

    def test_tc_kt_05_delete_rules(self):
        """TC-KT-05: Belge/alt kategori içeren kategori silinemez; boş kategori silinir."""
        self.make_document(self.ik_staff, category=self.subcategory)
        empty = Category.objects.create(name="Boş")
        self.login(self.admin)

        self.client.post(reverse("documents:category_delete", args=[self.subcategory.pk]))
        self.assertTrue(Category.objects.filter(pk=self.subcategory.pk).exists())
        self.client.post(reverse("documents:category_delete", args=[self.category.pk]))
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())

        self.client.post(reverse("documents:category_delete", args=[empty.pk]))
        self.assertFalse(Category.objects.filter(pk=empty.pk).exists())

    def test_tc_kt_06_descendant_ids(self):
        """TC-KT-06: Alt kategori ağacı tek sorguyla doğru hesaplanır."""
        deeper = Category.objects.create(name="Derin", parent=self.subcategory)
        with self.assertNumQueries(1):
            ids = self.category.descendant_ids()
        self.assertEqual(set(ids), {self.category.pk, self.subcategory.pk, deeper.pk})

    def test_tc_kt_08_category_dropdown_is_hierarchical(self):
        """TC-KT-08: Kategori seçim listesi ağaç düzeninde (üst kategori, hemen altında alt kategorileri)."""
        mali = Category.objects.create(name="Mali İşler")
        Category.objects.create(name="Faturalar", parent=mali)
        Category.objects.create(name="Ziraat", parent=None)
        labels = [label for value, label in CategoryForm().fields["parent"].choices if value != ""]
        self.assertEqual(
            labels, ["Genel", "Genel / Alt Kategori", "Mali İşler", "Mali İşler / Faturalar", "Ziraat"]
        )

    def test_tc_kt_07_category_tree_page(self):
        """TC-KT-07: Kategori ağacı sayfası hiyerarşiyi gösterir."""
        self.login(self.ik_staff)
        response = self.client.get(reverse("documents:category_list"))
        names = [c.name for c in response.context["categories"]]
        self.assertEqual(names, ["Genel", "Alt Kategori"])  # önce üst, sonra alt kategori
        self.assertEqual([c.depth for c in response.context["categories"]], [0, 1])
