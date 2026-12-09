from django.urls import reverse

from audit.models import AuditLog
from documents import permissions as perms
from documents.models import Document

from .base import DYSTestCase

C = Document.Confidentiality


class VisibilityMatrixTests(DYSTestCase):
    def setUp(self):
        self.pub = self.make_document(self.ik_staff, C.PUBLIC, "Kurum geneli duyuru")
        self.int_ik = self.make_document(self.ik_staff, C.INTERNAL, "İK iç belge")
        self.conf_ik = self.make_document(self.ik_staff, C.CONFIDENTIAL, "İK gizli belge")
        self.int_muh = self.make_document(self.muh_staff, C.INTERNAL, "Muhasebe iç belge")
        self.conf_muh = self.make_document(self.muh_staff, C.CONFIDENTIAL, "Muhasebe gizli belge")

    def visible(self, user):
        return set(perms.visible_documents(user).values_list("pk", flat=True))

    def test_tc_yt_01_visibility_matrix(self):
        """TC-YT-01: Rol/birim/gizlilik matrisine göre görünürlük."""
        all_docs = {self.pub.pk, self.int_ik.pk, self.conf_ik.pk, self.int_muh.pk, self.conf_muh.pk}
        expected = {
            self.admin: all_docs,
            self.ik_manager: {self.pub.pk, self.int_ik.pk, self.conf_ik.pk},
            self.ik_staff: {self.pub.pk, self.int_ik.pk, self.conf_ik.pk},  # gizli belge kendisinin
            self.ik_staff2: {self.pub.pk, self.int_ik.pk},
            self.ik_viewer: {self.pub.pk, self.int_ik.pk},
            self.muh_staff: {self.pub.pk, self.int_muh.pk, self.conf_muh.pk},
            self.muh_manager: {self.pub.pk, self.int_muh.pk, self.conf_muh.pk},
        }
        for user, docs in expected.items():
            with self.subTest(user=user.username):
                self.assertEqual(self.visible(user), docs)

    def test_tc_yt_02_unauthorized_detail_returns_404_and_is_logged(self):
        """TC-YT-02: Yetkisiz belge URL'si ile erişim (IDOR) engellenir ve kayda geçer."""
        self.login(self.ik_staff2)
        response = self.client.get(reverse("documents:detail", args=[self.conf_ik.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.ACCESS_DENIED, username="ik_personel2").exists()
        )

    def test_tc_yt_03_authorized_detail_ok(self):
        """TC-YT-03: Yetkili kullanıcı belge detayını görür, görüntüleme kaydı oluşur."""
        self.login(self.ik_manager)
        response = self.client.get(reverse("documents:detail", args=[self.conf_ik.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "İK gizli belge")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.DOC_VIEW, object_id=str(self.conf_ik.pk)).exists())

    def test_tc_yt_04_trashed_documents_hidden_from_non_admin(self):
        """TC-YT-04: Çöp kutusundaki belgeyi yalnızca sistem yöneticisi görür."""
        Document.objects.filter(pk=self.pub.pk).update(status=Document.Status.TRASHED)
        self.assertNotIn(self.pub.pk, self.visible(self.ik_staff))
        self.assertIn(self.pub.pk, self.visible(self.admin))

    def test_tc_yt_05_inactive_user_sees_nothing(self):
        """TC-YT-05: Pasif kullanıcı hiçbir belgeyi göremez."""
        self.ik_staff.is_active = False
        self.assertEqual(self.visible(self.ik_staff), set())


class EditPermissionTests(DYSTestCase):
    def setUp(self):
        self.doc = self.make_document(self.ik_staff, C.INTERNAL)

    def test_tc_yt_06_edit_matrix(self):
        """TC-YT-06: Düzenleme yetkisi: sahip, birim yöneticisi, sistem yöneticisi."""
        expected = {
            self.ik_staff: True,
            self.ik_staff2: False,
            self.ik_viewer: False,
            self.ik_manager: True,
            self.muh_manager: False,
            self.admin: True,
        }
        for user, allowed in expected.items():
            with self.subTest(user=user.username):
                self.assertEqual(perms.can_edit(user, self.doc), allowed)

    def test_tc_yt_07_archived_document_not_editable(self):
        """TC-YT-07: Arşivdeki belge kimse tarafından düzenlenemez."""
        self.doc.status = Document.Status.ARCHIVED
        for user in (self.ik_staff, self.ik_manager, self.admin):
            self.assertFalse(perms.can_edit(user, self.doc))

    def test_tc_yt_08_edit_view_forbidden_for_colleague(self):
        """TC-YT-08: Aynı birimdeki başka personel belgeyi görebilir ama düzenleyemez (403)."""
        self.login(self.ik_staff2)
        response = self.client.post(
            reverse("documents:edit", args=[self.doc.pk]),
            {"title": "Değiştirildi", "category": self.category.pk, "confidentiality": "INTERNAL"},
        )
        self.assertEqual(response.status_code, 403)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.title, "Test belgesi")

    def test_tc_yt_09_viewer_cannot_upload(self):
        """TC-YT-09: Okuyucu rolü belge yükleyemez."""
        self.login(self.ik_viewer)
        self.assertEqual(self.client.get(reverse("documents:create")).status_code, 403)

    def test_tc_yt_10_admin_pages_forbidden_for_non_admin(self):
        """TC-YT-10: Yönetim ekranları yalnızca sistem yöneticisine açıktır. (İşlem kayıtları ve
        raporlar birim yöneticisine kendi birimiyle sınırlı açıktır; personelde 403.)"""
        self.login(self.ik_manager)
        for name in ("accounts:user_list", "accounts:department_list", "documents:trash"):
            with self.subTest(url=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.login(self.ik_staff)
        for name in ("audit:log_list", "analytics:reports"):
            with self.subTest(url=name, user="staff"):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.login(self.admin)
        for name in ("accounts:user_list", "accounts:department_list", "audit:log_list", "documents:trash"):
            with self.subTest(url=name, user="admin"):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_tc_yt_11_anonymous_redirected_to_login(self):
        """TC-YT-11: Oturum açmamış kullanıcı giriş sayfasına yönlendirilir."""
        for url in (reverse("documents:dashboard"), reverse("documents:list"), reverse("documents:detail", args=[self.doc.pk])):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("accounts:login"), response["Location"])
