"""Yönetim raporları: belgeler ve işlem kayıtlarından iş süreçlerine dair göstergeler.

Yeni tablo gerekmez; tüm göstergeler documents_document, documents_documentversion ve
audit_auditlog tablolarından hesaplanır. Kapsam:
  - Sistem yöneticisi: tüm kurum (isteğe bağlı tek birim),
  - Birim yöneticisi: yalnızca kendi birimi (belgeleri ve ilgili işlem kayıtları).
"""
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, CharField, Count, Sum
from django.template.defaultfilters import filesizeformat
from django.db.models.functions import Cast

from .sqlfuncs import month_key, weekday_hour
from django.utils import timezone

from accounts.models import Department
from audit.models import AuditLog
from audit.scope import ids_as_text, department_condition, visible_logs
from documents.models import Document, DocumentVersion

A = AuditLog.Action
ACCESS_ACTIONS = [A.DOC_VIEW, A.DOC_PREVIEW, A.DOC_DOWNLOAD]
PERIOD_CHOICES = [(30, "Son 30 gün"), (90, "Son 90 gün"), (365, "Son 1 yıl")]
UNUSED_AFTER_DAYS = 365
RETENTION_WARNING_DAYS = 90
WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
# Ardışık (sequential) tek renk tonu: açık → koyu mavi. Sıfır değer nötr gri.
HEAT_STEPS = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
HEAT_EMPTY = "#f1f1f1"


def heat_color(value, maximum):
    if not value or not maximum:
        return HEAT_EMPTY
    index = min(len(HEAT_STEPS) - 1, int((value / maximum) * len(HEAT_STEPS) - 1e-9))
    return HEAT_STEPS[max(index, 0)]


def month_starts(today, count=12):
    """Bu ay dahil son `count` ayın ilk günleri (eskiden yeniye)."""
    year, month = today.year, today.month
    result = []
    for _ in range(count):
        result.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(result))


def bar_series(rows, months):
    """{ay: sayı} → şablonda çizilecek çubuk listesi (yükseklik yüzdesiyle)."""
    maximum = max(rows.values(), default=0)
    series = []
    for m in months:
        value = rows.get(m, 0)
        series.append(
            {
                "label": f"{MONTHS[m.month - 1]} {m:%y}",
                "full_label": f"{MONTHS[m.month - 1]} {m.year}",
                "value": value,
                "height": round(value * 100 / maximum, 1) if maximum else 0,
            }
        )
    return {"bars": series, "max": maximum, "total": sum(rows.values())}


def monthly_counts(queryset, field, months):
    start = timezone.make_aware(datetime.combine(months[0], time.min))
    expression, is_text = month_key(field, start, timezone.now())
    rows = queryset.filter(**{f"{field}__gte": start}).annotate(month=expression).values("month").annotate(n=Count("id"))
    result = {}
    for row in rows:
        month = row["month"]
        if is_text:
            key = date(int(month[:4]), int(month[5:7]), 1)
        else:
            key = (timezone.localtime(month) if timezone.is_aware(month) else month).date().replace(day=1)
        result[key] = result.get(key, 0) + row["n"]
    return result


def build_report(user, days=90, department=None):
    now = timezone.now()
    today = timezone.localdate()
    since = now - timedelta(days=days)

    # --- Kapsam ---------------------------------------------------------------
    if user.is_system_admin:
        dept_id = department.pk if department else None
    else:
        dept_id = user.department_id
    documents = Document.objects.exclude(status=Document.Status.TRASHED)
    logs = visible_logs(user)
    if dept_id:
        documents = documents.filter(department_id=dept_id)
        logs = logs.filter(department_condition(dept_id))
    # Belge erişimi kayıtları yalnızca kapsamdaki belgeler için sayılır (alt sorgu ile;
    # büyük kimlik listeleri SQL'e gömülmez).
    doc_access = logs.filter(
        action__in=ACCESS_ACTIONS, object_type="document", object_id__in=ids_as_text(documents)
    )
    period_logs = logs.filter(created_at__gte=since)
    access_logs = doc_access.filter(created_at__gte=since)

    # --- Özet göstergeler -------------------------------------------------------
    active = documents.filter(status=Document.Status.ACTIVE)
    versions = DocumentVersion.objects.filter(document__in=documents)
    access_by_doc = Counter(
        dict(access_logs.values("object_id").annotate(n=Count("id")).values_list("object_id", "n"))
    )
    kpis = {
        "active": active.count(),
        "archived": documents.filter(status=Document.Status.ARCHIVED).count(),
        "new_documents": documents.filter(created_at__gte=since).count(),
        "new_versions": versions.filter(uploaded_at__gte=since, version_no__gt=1).count(),
        "active_users": period_logs.filter(action=A.LOGIN).values("username").distinct().count(),
        "accesses": sum(access_by_doc.values()),
        "storage": versions.aggregate(total=Sum("file_size"))["total"] or 0,
        "avg_versions": round(
            active.annotate(v=Count("versions")).aggregate(avg=Avg("v"))["avg"] or 0, 2
        ),
    }

    # --- Aylık eğilim (son 12 ay) ----------------------------------------------------
    months = month_starts(today)
    monthly_new = bar_series(monthly_counts(documents, "created_at", months), months)
    monthly_access = bar_series(monthly_counts(doc_access, "created_at", months), months)

    # --- En çok kullanılan belgeler ----------------------------------------------------
    top_ids = [int(pk) for pk, _ in access_by_doc.most_common(10)]
    top_docs = {d.pk: d for d in Document.objects.filter(pk__in=top_ids).select_related("category__parent", "department")}
    downloads = Counter(
        dict(
            access_logs.filter(action=A.DOC_DOWNLOAD, object_id__in=[str(i) for i in top_ids])
            .values("object_id")
            .annotate(n=Count("id"))
            .values_list("object_id", "n")
        )
    )
    top_documents = [
        {"doc": top_docs[pk], "total": access_by_doc[str(pk)], "downloads": downloads.get(str(pk), 0)}
        for pk in top_ids
        if pk in top_docs
    ]

    # --- Kullanılmayan belgeler (arşivlemeye aday) ------------------------------------------
    unused_since = now - timedelta(days=UNUSED_AFTER_DAYS)
    recently_used = doc_access.filter(created_at__gte=unused_since).values("object_id")
    unused_qs = (
        active.filter(created_at__lt=unused_since)
        .annotate(_sid=Cast("pk", CharField()))
        .exclude(_sid__in=recently_used)
    )
    unused = {
        "count": unused_qs.count(),
        "items": list(unused_qs.select_related("category__parent", "department").order_by("created_at")[:10]),
    }

    # --- Saklama süreleri -----------------------------------------------------------
    archived = documents.filter(status=Document.Status.ARCHIVED, retention_until__isnull=False)
    retention = {
        "expired": archived.filter(retention_until__lt=today).count(),
        "soon": archived.filter(
            retention_until__gte=today, retention_until__lte=today + timedelta(days=RETENTION_WARNING_DAYS)
        ).count(),
        "items": list(
            archived.filter(retention_until__lte=today + timedelta(days=RETENTION_WARNING_DAYS))
            .select_related("category__parent")
            .order_by("retention_until")[:10]
        ),
        "warning_days": RETENTION_WARNING_DAYS,
    }

    # --- Güvenlik -------------------------------------------------------------------
    failed = period_logs.filter(action=A.LOGIN_FAILED)
    denied = period_logs.filter(action=A.ACCESS_DENIED)
    security = {
        "failed_logins": failed.count(),
        "access_denied": denied.count(),
        "top_failed": list(failed.values("username").annotate(n=Count("id")).order_by("-n", "username")[:5]),
        "top_denied": list(denied.values("username").annotate(n=Count("id")).order_by("-n", "username")[:5]),
    }

    # --- Kullanım yoğunluğu (haftanın günü × saat) ----------------------------------------
    weekday_expr, hour_expr = weekday_hour("created_at", since, now)
    grid = {
        (row["wd"], row["hr"]): row["n"]
        for row in period_logs.exclude(action=A.LOGIN_FAILED)
        .annotate(wd=weekday_expr, hr=hour_expr)
        .values("wd", "hr")
        .annotate(n=Count("id"))
    }
    heat_max = max(grid.values(), default=0)
    peak = None
    if heat_max:
        (peak_wd, peak_hr), peak_value = max(grid.items(), key=lambda item: item[1])
        peak = {"day": WEEKDAYS[peak_wd - 1], "hour": peak_hr, "value": peak_value}
    heatmap = {
        "rows": [
            {
                "label": WEEKDAYS[wd - 1],
                "cells": [
                    {"hour": hr, "value": grid.get((wd, hr), 0), "color": heat_color(grid.get((wd, hr), 0), heat_max)}
                    for hr in range(24)
                ],
            }
            for wd in range(1, 8)
        ],
        "max": heat_max,
        "peak": peak,
        "legend": [{"color": c} for c in HEAT_STEPS],
        "hours": list(range(0, 24, 3)),
    }

    # --- Birim karşılaştırması (yalnızca kurum geneli görünümde) ------------------------------
    departments = []
    if user.is_system_admin and not dept_id:
        doc_dept = dict(Document.objects.exclude(status=Document.Status.TRASHED).values_list("pk", "department_id"))
        access_by_dept = Counter()
        for pk, n in access_by_doc.items():
            access_by_dept[doc_dept.get(int(pk))] += n
        active_counts = dict(active.values("department").annotate(n=Count("id")).values_list("department", "n"))
        new_counts = dict(
            documents.filter(created_at__gte=since).values("department").annotate(n=Count("id")).values_list("department", "n")
        )
        for dept in Department.objects.order_by("name"):
            departments.append(
                {
                    "dept": dept,
                    "active": active_counts.get(dept.pk, 0),
                    "new": new_counts.get(dept.pk, 0),
                    "accesses": access_by_dept.get(dept.pk, 0),
                }
            )
        max_active = max((d["active"] for d in departments), default=0)
        for d in departments:
            d["width"] = round(d["active"] * 100 / max_active, 1) if max_active else 0

    # --- Kategoriye göre (aktif belge ve dönemdeki revizyonlar) ---------------------------------
    categories = list(
        active.values("category__name").annotate(n=Count("id")).order_by("-n", "category__name")[:8]
    )
    max_cat = max((c["n"] for c in categories), default=0)
    for c in categories:
        c["width"] = round(c["n"] * 100 / max_cat, 1) if max_cat else 0
    revised = list(
        versions.filter(uploaded_at__gte=since, version_no__gt=1)
        .values("document__category__name")
        .annotate(n=Count("id"))
        .order_by("-n")[:5]
    )

    kpi_tiles = [
        {"label": "Aktif belge", "value": kpis["active"], "note": f"Arşivde: {kpis['archived']}"},
        {"label": "Yeni belge (dönem)", "value": kpis["new_documents"], "note": f"Yeni sürüm: {kpis['new_versions']}"},
        {"label": "Belge erişimi (dönem)", "value": kpis["accesses"], "note": "Görüntüleme, önizleme, indirme"},
        {"label": "Aktif kullanıcı (dönem)", "value": kpis["active_users"], "note": "En az bir kez giriş yapan"},
        {"label": "Belge başına ortalama sürüm", "value": str(kpis["avg_versions"]).replace(".", ","), "note": "Aktif belgelerde"},
        {"label": "Kullanılmayan belge", "value": unused["count"], "note": f"{UNUSED_AFTER_DAYS} gündür açılmamış"},
        {"label": "Saklama süresi dolan", "value": retention["expired"], "note": f"{RETENTION_WARNING_DAYS} gün içinde: {retention['soon']}"},
        {"label": "Depolama", "value": filesizeformat(kpis["storage"]), "note": "Tüm sürümler"},
    ]

    return {
        "kpi_tiles": kpi_tiles,
        "days": days,
        "since": timezone.localtime(since).date(),
        "today": today,
        "scope_department": Department.objects.filter(pk=dept_id).first() if dept_id else None,
        "kpis": kpis,
        "monthly_new": monthly_new,
        "monthly_access": monthly_access,
        "top_documents": top_documents,
        "unused": unused,
        "unused_after_days": UNUSED_AFTER_DAYS,
        "retention": retention,
        "security": security,
        "heatmap": heatmap,
        "departments": departments,
        "categories": categories,
        "revised": revised,
    }
