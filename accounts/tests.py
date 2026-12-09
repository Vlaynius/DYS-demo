from django.test import override_settings
from django.urls import reverse

from accounts.models import Department, User
from audit.models import AuditLog
from documents.tests.base import DYSTestCase

PASSWORD = "Test.Sifre.123"


class AuthenticationTests(DYSTestCase):
    def login_post(self, username, password):
        return self.client.post(reverse("accounts:login"), {"username": username, "password": password})

    def test_tc_kg_01_successful_login(self):
        """TC-KG-01: Doğru bilgilerle giriş; panele yönlendirme ve giriş kaydı."""
        response = self.login_post("ik_personel", PASSWORD)
        self.assertRedirects(response, reverse("documents:dashboard"))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.LOGIN, username="ik_personel").exists())

    def test_tc_kg_02_failed_login_logged(self):
        """TC-KG-02: Hatalı şifre; giriş yapılmaz, başarısız deneme kaydedilir."""
        response = self.login_post("ik_personel", "yanlis-sifre")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED, username="ik_personel").exists())

    @override_settings(DYS_LOCKOUT_THRESHOLD=5, DYS_LOCKOUT_MINUTES=15)
    def test_tc_kg_03_brute_force_lockout(self):
        """TC-KG-03: 5 hatalı denemeden sonra doğru şifre ile bile giriş geçici olarak engellenir."""
        for _ in range(5):
            self.login_post("ik_personel", "yanlis-sifre")
        response = self.login_post("ik_personel", PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "kilitlendi")
        self.assertNotIn("_auth_user_id", self.client.session)
        # Başka bir kullanıcı etkilenmez.
        self.assertEqual(self.login_post("ik_personel2", PASSWORD).status_code, 302)

    def test_tc_kg_04_inactive_user_cannot_login(self):
        """TC-KG-04: Pasif kullanıcı giriş yapamaz."""
        User.objects.filter(username="ik_personel").update(is_active=False)
        response = self.login_post("ik_personel", PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_tc_kg_05_logout_requires_post_and_is_logged(self):
        """TC-KG-05: Çıkış yalnızca POST ile yapılır ve kaydedilir."""
        self.login(self.ik_staff)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        response = self.client.post(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.LOGOUT, username="ik_personel").exists())

    def test_tc_kg_06_password_change(self):
        """TC-KG-06: Kullanıcı kendi şifresini değiştirir."""
        self.login(self.ik_staff)
        response = self.client.post(
            reverse("accounts:password_change"),
            {"old_password": PASSWORD, "new_password1": "Yeni.Guclu.Sifre.42", "new_password2": "Yeni.Guclu.Sifre.42"},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertTrue(User.objects.get(pk=self.ik_staff.pk).check_password("Yeni.Guclu.Sifre.42"))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.PASSWORD_CHANGE).exists())

    def test_tc_kg_07_weak_password_rejected(self):
        """TC-KG-07: Zayıf şifre (kısa / yaygın / yalnızca rakam) kabul edilmez."""
        self.login(self.ik_staff)
        for weak in ("123", "12345678", "password"):
            with self.subTest(password=weak):
                response = self.client.post(
                    reverse("accounts:password_change"),
                    {"old_password": PASSWORD, "new_password1": weak, "new_password2": weak},
                )
                self.assertEqual(response.status_code, 200)


class UserManagementTests(DYSTestCase):
    def test_tc_kk_01_admin_creates_user(self):
        """TC-KK-01: Sistem yöneticisi rol ve birim atayarak kullanıcı oluşturur."""
        self.login(self.admin)
        response = self.client.post(
            reverse("accounts:user_create"),
            {
                "username": "yeni.personel",
                "first_name": "Yeni",
                "last_name": "Personel",
                "email": "yeni@example.com",
                "title": "Uzman",
                "role": User.Role.STAFF,
                "department": self.dept_muh.pk,
                "is_active": "on",
                "password1": "Guclu.Sifre.2026!",
                "password2": "Guclu.Sifre.2026!",
            },
        )
        self.assertRedirects(response, reverse("accounts:user_list"))
        user = User.objects.get(username="yeni.personel")
        self.assertEqual(user.role, User.Role.STAFF)
        self.assertEqual(user.department, self.dept_muh)
        self.assertTrue(user.check_password("Guclu.Sifre.2026!"))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.Action.USER_CREATE, object_id=str(user.pk)).exists())

    def test_tc_kk_02_admin_cannot_deactivate_self(self):
        """TC-KK-02: Yönetici kendi hesabını pasifleştiremez / yetkisini düşüremez."""
        self.login(self.admin)
        response = self.client.post(
            reverse("accounts:user_edit", args=[self.admin.pk]),
            {"role": User.Role.STAFF, "department": self.dept_ik.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_tc_kk_03_admin_changes_role(self):
        """TC-KK-03: Rol değişikliği anında yetkilere yansır."""
        self.login(self.admin)
        self.client.post(
            reverse("accounts:user_edit", args=[self.ik_viewer.pk]),
            {"role": User.Role.STAFF, "department": self.dept_ik.pk, "is_active": "on"},
        )
        self.ik_viewer.refresh_from_db()
        self.assertEqual(self.ik_viewer.role, User.Role.STAFF)
        self.assertTrue(self.ik_viewer.can_upload)

    def test_tc_kk_04_superuser_is_always_admin(self):
        """TC-KK-04: Django süper kullanıcısı otomatik olarak sistem yöneticisi rolü alır."""
        root = User.objects.create_superuser("kok", "kok@example.com", "Kok.Sifre.2026")
        self.assertEqual(root.role, User.Role.ADMIN)
        self.assertTrue(root.is_system_admin)

    def test_tc_kk_05_role_capabilities(self):
        """TC-KK-05: Rol yetenek tablosu."""
        table = {
            self.admin: (True, True, True, True),
            self.ik_manager: (True, True, False, False),
            self.ik_staff: (True, False, False, False),
            self.ik_viewer: (False, False, False, False),
        }
        for user, expected in table.items():
            with self.subTest(user=user.username):
                actual = (user.can_upload, user.can_manage_categories, user.can_manage_users, user.can_view_audit)
                self.assertEqual(actual, expected)

    def test_tc_kk_06_admin_sets_password(self):
        """TC-KK-06: Yönetici kullanıcıya yeni şifre atar."""
        self.login(self.admin)
        self.client.post(
            reverse("accounts:user_set_password", args=[self.ik_staff.pk]),
            {"new_password1": "Atanan.Sifre.2026", "new_password2": "Atanan.Sifre.2026"},
        )
        self.assertTrue(User.objects.get(pk=self.ik_staff.pk).check_password("Atanan.Sifre.2026"))

    def test_tc_kk_07_department_crud(self):
        """TC-KK-07: Birim oluşturma (kod büyük harfe çevrilir)."""
        self.login(self.admin)
        self.client.post(reverse("accounts:department_create"), {"name": "Hukuk", "code": "huk", "is_active": "on"})
        self.assertTrue(Department.objects.filter(code="HUK").exists())
