from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from audit.services import log_action
from documents.tests.base import DYSTestCase, make_user


class AuditLogTests(DYSTestCase):
    def test_tc_ik_01_logs_are_immutable(self):
        """TC-IK-01: İşlem kayıtları değiştirilemez ve silinemez."""
        log = log_action(None, AuditLog.Action.LOGIN, user=self.ik_staff)
        log.username = "baskasi"
        with self.assertRaises(ValueError):
            log.save()
        with self.assertRaises(ValueError):
            log.delete()
        self.assertEqual(AuditLog.objects.get(pk=log.pk).username, "ik_personel")

    def test_tc_ik_02_log_survives_user_deletion(self):
        """TC-IK-02: Kullanıcı silinse de kayıt ve kullanıcı adı korunur."""
        temp = make_user("gecici", User.Role.STAFF, self.dept_ik)
        log = log_action(None, AuditLog.Action.LOGIN, user=temp)
        temp.delete()
        log = AuditLog.objects.get(pk=log.pk)
        self.assertIsNone(log.user)
        self.assertEqual(log.username, "gecici")

    def test_tc_ik_03_audit_screen_restricted(self):
        """TC-IK-03: İşlem kayıtları ekranına personel ve okuyucu erişemez; deneme kaydedilir."""
        for user in (self.ik_staff, self.ik_viewer):
            self.login(user)
            self.assertEqual(self.client.get(reverse("audit:log_list")).status_code, 403)
            self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.ACCESS_DENIED, user=user).exists())
        self.login(self.ik_manager)
        self.assertEqual(self.client.get(reverse("audit:log_list")).status_code, 200)

    def test_tc_ik_07_manager_sees_only_own_department(self):
        """TC-IK-07: Birim yöneticisi yalnızca kendi birimiyle ilgili kayıtları görür (ekran ve CSV)."""
        ik_doc = self.make_document(self.ik_staff, title="İK belgesi")
        muh_doc = self.make_document(self.muh_staff, title="Muhasebe belgesi")
        log_action(None, AuditLog.Action.LOGIN, user=self.ik_staff)                     # birim kullanıcısı
        log_action(None, AuditLog.Action.LOGIN, user=self.muh_staff)                    # başka birim
        log_action(None, AuditLog.Action.LOGIN_FAILED, user=None, username="ik_personel2")  # birim hesabına deneme
        log_action(None, AuditLog.Action.LOGIN_FAILED, user=None, username="saldirgan")     # tanımsız hesap
        log_action(None, AuditLog.Action.DOC_VIEW, ik_doc, user=self.muh_manager)       # başkası, birimin belgesi
        log_action(None, AuditLog.Action.DOC_VIEW, muh_doc, user=self.muh_staff)        # başka birimin belgesi

        self.login(self.ik_manager)
        response = self.client.get(reverse("audit:log_list"))
        rows = {(log.username, log.action) for log in response.context["page_obj"].object_list}
        self.assertIn(("ik_personel", "LOGIN"), rows)
        self.assertIn(("ik_personel2", "LOGIN_FAILED"), rows)
        self.assertIn(("muh_mudur", "DOC_VIEW"), rows)
        self.assertNotIn(("muh_personel", "LOGIN"), rows)
        self.assertNotIn(("saldirgan", "LOGIN_FAILED"), rows)
        self.assertNotIn(("muh_personel", "DOC_VIEW"), rows)
        self.assertNotIn("department", response.context["form"].fields)  # birim filtresi yalnızca sistem yöneticisinde

        csv_text = self.client.get(reverse("audit:log_list"), {"format": "csv"}).content.decode("utf-8-sig")
        self.assertIn("ik_personel2", csv_text)
        self.assertNotIn("saldirgan", csv_text)

        self.login(self.admin)
        response = self.client.get(reverse("audit:log_list"), {"department": self.dept_muh.pk})
        users = {log.username for log in response.context["page_obj"].object_list}
        self.assertIn("muh_personel", users)
        self.assertNotIn("ik_personel", users)

    def test_tc_ik_08_update_logs_old_and_new_values(self):
        """TC-IK-08: Güncelleme kayıtları eski → yeni değerleri tutar ve ekranda okunur gösterilir."""
        doc = self.make_document(self.ik_staff, title="Taslak sözleşme", description="ilk")
        doc.tags.create(name="taslak")
        self.login(self.ik_staff)
        self.client.post(
            reverse("documents:edit", args=[doc.pk]),
            {
                "title": "Nihai sözleşme",
                "description": "ilk",
                "category": self.subcategory.pk,
                "confidentiality": "PUBLIC",
                "tags_text": "nihai, Sözleşme",
            },
        )
        log = AuditLog.objects.get(action=AuditLog.Action.DOC_UPDATE)
        changes = log.details["changes"]
        self.assertEqual(changes["Başlık"], {"eski": "Taslak sözleşme", "yeni": "Nihai sözleşme"})
        self.assertEqual(changes["Kategori"], {"eski": "Genel", "yeni": "Genel / Alt Kategori"})
        self.assertEqual(changes["Gizlilik"], {"eski": "Birim içi", "yeni": "Kurum geneli"})
        self.assertEqual(changes["Etiketler"], {"eski": "taslak", "yeni": "nihai, Sözleşme"})
        self.assertNotIn("Açıklama", changes)  # değişmeyen alan kaydedilmez

        # Kullanıcı güncellemesi: rol ve aktiflik; şifre hiçbir zaman kaydedilmez.
        self.login(self.admin)
        self.client.post(
            reverse("accounts:user_edit", args=[self.ik_viewer.pk]),
            {"first_name": "", "last_name": "", "email": "", "title": "", "role": "STAFF",
             "department": self.dept_ik.pk, "is_active": "on"},
        )
        user_log = AuditLog.objects.get(action=AuditLog.Action.USER_UPDATE)
        self.assertEqual(user_log.details["changes"]["Rol"], {"eski": "Okuyucu", "yeni": "Personel"})
        self.assertNotIn("password", str(user_log.details).lower())

        response = self.client.get(reverse("audit:log_list"), {"action": "DOC_UPDATE"})
        self.assertContains(response, "Taslak sözleşme")
        self.assertContains(response, "→")
        csv_text = self.client.get(reverse("audit:log_list"), {"format": "csv"}).content.decode("utf-8-sig")
        self.assertIn("Başlık: Taslak sözleşme → Nihai sözleşme", csv_text)

    def test_tc_ik_09_details_are_escaped(self):
        """TC-IK-09: Kayıt ayrıntıları ekrana basılırken HTML kaçışlanır (depolanmış XSS engeli)."""
        doc = self.make_document(self.ik_staff, title="<script>alert(1)</script>")
        self.login(self.ik_staff)
        self.client.post(
            reverse("documents:edit", args=[doc.pk]),
            {"title": "Temiz", "category": self.category.pk, "confidentiality": "INTERNAL", "tags_text": ""},
        )
        self.login(self.admin)
        response = self.client.get(reverse("audit:log_list"), {"action": "DOC_UPDATE"})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_tc_ik_04_filter_by_action(self):
        """TC-IK-04: İşlem türüne göre filtreleme."""
        log_action(None, AuditLog.Action.LOGIN_FAILED, user=None, username="saldirgan")
        log_action(None, AuditLog.Action.LOGIN, user=self.ik_staff)
        self.login(self.admin)
        response = self.client.get(reverse("audit:log_list"), {"action": "LOGIN_FAILED"})
        actions = {log.action for log in response.context["page_obj"].object_list}
        self.assertEqual(actions, {"LOGIN_FAILED"})

    def test_tc_ik_05_csv_export(self):
        """TC-IK-05: CSV dışa aktarma (Excel uyumlu UTF-8 BOM ve Türkçe başlıklar)."""
        log_action(None, AuditLog.Action.LOGIN, user=self.ik_staff)
        self.login(self.admin)
        response = self.client.get(reverse("audit:log_list"), {"format": "csv"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertTrue(response.content.startswith("﻿".encode("utf-8")))
        text = response.content.decode("utf-8-sig")
        self.assertTrue(text.startswith("Zaman;Kullanıcı;İşlem"))
        self.assertIn("ik_personel", text)

    def test_tc_ik_06_document_lifecycle_fully_logged(self):
        """TC-IK-06: Bir belgenin yaşam döngüsündeki tüm işlemler iz kaydında görünür."""
        self.login(self.ik_staff)
        doc = self.make_document(self.ik_staff)
        version = doc.versions.get()
        self.client.get(reverse("documents:detail", args=[doc.pk]))
        response = self.client.get(reverse("documents:download", args=[doc.pk, version.pk]))
        b"".join(response.streaming_content)
        response.close()
        self.login(self.ik_manager)
        self.client.post(reverse("documents:archive", args=[doc.pk]))

        actions = list(
            AuditLog.objects.filter(object_type="document", object_id=str(doc.pk))
            .order_by("created_at", "id")
            .values_list("action", flat=True)
        )
        self.assertEqual(actions, ["DOC_VIEW", "DOC_DOWNLOAD", "DOC_ARCHIVE"])
