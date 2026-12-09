from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from analytics.services import build_report, heat_color, month_starts, HEAT_EMPTY, HEAT_STEPS
from audit.models import AuditLog
from audit.services import log_action
from documents.models import Document
from documents.tests.base import DYSTestCase

A = AuditLog.Action


class ReportTests(DYSTestCase):
    def setUp(self):
        self.ik_doc = self.make_document(self.ik_staff, title="İK yönetmeliği")
        self.ik_doc2 = self.make_document(self.ik_manager, title="Bordro listesi")
        self.muh_doc = self.make_document(self.muh_staff, title="Fatura")
        for _ in range(3):
            log_action(None, A.DOC_VIEW, self.ik_doc, user=self.ik_staff)
        log_action(None, A.DOC_DOWNLOAD, self.ik_doc, user=self.ik_manager)
        log_action(None, A.DOC_VIEW, self.muh_doc, user=self.muh_staff)
        log_action(None, A.LOGIN, user=self.ik_staff)
        log_action(None, A.LOGIN, user=self.muh_staff)
        log_action(None, A.LOGIN_FAILED, user=None, username="ik_personel")

    def test_tc_rp_01_access_control(self):
        """TC-RP-01: Raporlar sayfasına sistem yöneticisi ve birim yöneticisi erişir; personel/okuyucu 403."""
        for user, expected in ((self.admin, 200), (self.ik_manager, 200), (self.ik_staff, 403), (self.ik_viewer, 403)):
            self.login(user)
            self.assertEqual(self.client.get(reverse("analytics:reports")).status_code, expected, user.username)

    def test_tc_rp_02_manager_report_is_department_scoped(self):
        """TC-RP-02: Birim yöneticisinin raporu yalnızca kendi biriminin belgelerini ve erişimlerini içerir."""
        report = build_report(self.ik_manager, days=30)
        self.assertEqual(report["kpis"]["active"], 2)
        self.assertEqual(report["kpis"]["accesses"], 4)  # 3 görüntüleme + 1 indirme, muhasebe belgesi hariç
        self.assertEqual(report["kpis"]["active_users"], 1)
        self.assertEqual(report["security"]["failed_logins"], 1)
        top = report["top_documents"]
        self.assertEqual([row["doc"] for row in top], [self.ik_doc])
        self.assertEqual((top[0]["total"], top[0]["downloads"]), (4, 1))
        self.assertEqual(report["departments"], [])  # birim karşılaştırması yalnızca kurum geneli görünümde
        # Yönetici, form elle değiştirilse de başka birimi seçemez.
        self.login(self.ik_manager)
        response = self.client.get(reverse("analytics:reports"), {"department": self.dept_muh.pk})
        self.assertEqual(response.context["kpis"]["active"], 2)

    def test_tc_rp_03_admin_report_and_department_comparison(self):
        """TC-RP-03: Sistem yöneticisi tüm kurumu ve birim karşılaştırmasını görür; birime süzebilir."""
        report = build_report(self.admin, days=30)
        self.assertEqual(report["kpis"]["active"], 3)
        self.assertEqual(report["kpis"]["accesses"], 5)
        rows = {d["dept"].code: d for d in report["departments"]}
        self.assertEqual((rows["IK"]["active"], rows["IK"]["accesses"]), (2, 4))
        self.assertEqual((rows["MUH"]["active"], rows["MUH"]["accesses"]), (1, 1))
        self.assertEqual(rows["IK"]["width"], 100.0)
        self.assertEqual(build_report(self.admin, days=30, department=self.dept_muh)["kpis"]["active"], 1)

    def test_tc_rp_04_unused_and_retention(self):
        """TC-RP-04: 1 yıldır açılmayan eski belgeler ve saklama süresi dolan/dolacak arşiv belgeleri bulunur."""
        old = timezone.now() - timedelta(days=400)
        Document.objects.filter(pk__in=[self.ik_doc.pk, self.ik_doc2.pk]).update(created_at=old)
        # ik_doc bu yıl açıldı → kullanılıyor; ik_doc2 hiç açılmadı → aday.
        report = build_report(self.ik_manager, days=30)
        self.assertEqual(report["unused"]["count"], 1)
        self.assertEqual(report["unused"]["items"], [self.ik_doc2])

        today = timezone.localdate()
        Document.objects.filter(pk=self.ik_doc.pk).update(status="ARCHIVED", retention_until=today - timedelta(days=1))
        Document.objects.filter(pk=self.ik_doc2.pk).update(status="ARCHIVED", retention_until=today + timedelta(days=30))
        retention = build_report(self.ik_manager, days=30)["retention"]
        self.assertEqual((retention["expired"], retention["soon"]), (1, 1))
        self.assertEqual(retention["items"][0], Document.objects.get(pk=self.ik_doc.pk))

    def test_tc_rp_05_trends_and_heatmap(self):
        """TC-RP-05: Aylık eğilim ve kullanım yoğunluğu doğru hesaplanır; dönem dışı kayıtlar sayılmaz."""
        old_log = log_action(None, A.DOC_VIEW, self.ik_doc, user=self.ik_staff)
        AuditLog.objects.filter(pk=old_log.pk).update(created_at=timezone.now() - timedelta(days=60))
        report = build_report(self.ik_manager, days=30)
        self.assertEqual(report["kpis"]["accesses"], 4)  # 60 gün önceki erişim 30 günlük dönemde yok
        self.assertEqual(build_report(self.ik_manager, days=90)["kpis"]["accesses"], 5)
        bars = report["monthly_new"]["bars"]
        self.assertEqual(len(bars), 12)
        self.assertEqual(bars[-1]["value"], 2)
        self.assertEqual(bars[-1]["height"], 100.0)
        self.assertEqual(report["monthly_access"]["total"], 5)  # aylık grafik son 12 ayı gösterir
        cells = sum(c["value"] for row in report["heatmap"]["rows"] for c in row["cells"])
        self.assertGreaterEqual(cells, 5)
        self.assertIsNotNone(report["heatmap"]["peak"])

    def test_tc_rp_06_helpers(self):
        """TC-RP-06: Yardımcı hesaplar: ay listesi yıl geçişi ve ısı haritası renk basamakları."""
        from datetime import date

        months = month_starts(date(2026, 2, 15))
        self.assertEqual((months[0], months[-1]), (date(2025, 3, 1), date(2026, 2, 1)))
        self.assertEqual(heat_color(0, 10), HEAT_EMPTY)
        self.assertEqual(heat_color(10, 10), HEAT_STEPS[-1])
        self.assertEqual(heat_color(1, 70), HEAT_STEPS[0])

    def test_tc_rp_08_fast_time_grouping_matches_django(self):
        """TC-RP-08: SQLite hızlı zaman gruplaması (ay, gün, saat) Django'nun standart saat dilimi
        hesabıyla aynı sonucu verir; gün sınırına yakın (UTC 21:30 = İstanbul 00:30) kayıtlar dahil."""
        from collections import Counter
        from datetime import datetime, timezone as dt_timezone

        from django.db.models import Count
        from django.db.models.functions import ExtractHour, ExtractIsoWeekDay, TruncMonth

        from analytics.sqlfuncs import fixed_offset_minutes, month_key, weekday_hour

        moments = [
            datetime(2026, 11, 30, 21, 30, tzinfo=dt_timezone.utc),  # İstanbul: 1 Aralık 00:30 (Salı)
            datetime(2026, 12, 6, 20, 59, tzinfo=dt_timezone.utc),   # İstanbul: Pazar 23:59
            datetime(2026, 12, 6, 21, 0, tzinfo=dt_timezone.utc),    # İstanbul: Pazartesi 00:00
        ]
        for moment in moments:
            log = log_action(None, A.LOGIN, user=self.ik_staff)
            AuditLog.objects.filter(pk=log.pk).update(created_at=moment)
        qs = AuditLog.objects.filter(created_at__in=moments)
        start, end = moments[0] - timedelta(days=40), moments[-1] + timedelta(days=1)
        self.assertEqual(fixed_offset_minutes(start, end), 180)

        wd, hr = weekday_hour("created_at", start, end)
        fast = Counter((r["w"], r["h"]) for r in qs.annotate(w=wd, h=hr).values("w", "h"))
        slow = Counter(
            (r["w"], r["h"])
            for r in qs.annotate(w=ExtractIsoWeekDay("created_at"), h=ExtractHour("created_at")).values("w", "h")
        )
        self.assertEqual(fast, slow)
        self.assertIn((2, 0), fast)  # Salı 00:00–01:00
        self.assertIn((7, 23), fast)
        self.assertIn((1, 0), fast)

        expr, is_text = month_key("created_at", start, end)
        self.assertTrue(is_text)
        months = sorted(qs.annotate(m=expr).values_list("m", flat=True))
        self.assertEqual(months, ["2026-12", "2026-12", "2026-12"])
        self.assertEqual(
            {timezone.localtime(m).strftime("%Y-%m") for m in qs.annotate(m=TruncMonth("created_at")).values_list("m", flat=True)},
            {"2026-12"},
        )

    def test_tc_rp_07_page_renders_with_table_views(self):
        """TC-RP-07: Sayfa grafikleri, bilgi kutusu betiğini ve erişilebilir tablo görünümünü içerir."""
        self.login(self.admin)
        response = self.client.get(reverse("analytics:reports"), {"days": 365})
        self.assertContains(response, "Aylık yeni belge")
        self.assertContains(response, "Tablo olarak göster", count=2)
        self.assertContains(response, "Birim karşılaştırması")
        self.assertContains(response, "js/charts.js")
        self.assertContains(response, 'data-tip="')
        # CSS ölçüleri Türkçe ondalık virgülüyle yazılmamalı ("100,0%" geçersiz CSS'tir).
        self.assertContains(response, "height: 100.0%")
        self.assertNotRegex(response.content.decode(), r"(height|width): \d+,\d+%")
