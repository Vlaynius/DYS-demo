import csv
from datetime import datetime, time, timedelta

from django import forms
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import Department
from core.forms import BootstrapFormMixin

from .models import AuditLog
from .scope import department_condition, visible_logs


class AuditFilterForm(BootstrapFormMixin, forms.Form):
    username = forms.CharField(label="Kullanıcı", required=False)
    action = forms.ChoiceField(label="İşlem", required=False, choices=[("", "Tümü")] + AuditLog.Action.choices)
    object_type = forms.ChoiceField(
        label="Nesne türü",
        required=False,
        choices=[("", "Tümü"), ("document", "Belge"), ("category", "Kategori"), ("user", "Kullanıcı"), ("department", "Birim")],
    )
    department = forms.ModelChoiceField(
        label="Birim", required=False, queryset=Department.objects.order_by("name"), empty_label="Tümü"
    )
    date_from = forms.DateField(label="Başlangıç", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(label="Bitiş", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Birim filtresi yalnızca tüm kayıtları görebilen sistem yöneticisi içindir.
        if user is None or not user.is_system_admin:
            del self.fields["department"]


def start_of_day(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def filter_logs(form, user):
    qs = visible_logs(user, AuditLog.objects.select_related("user"))
    if not form.is_valid():
        return qs
    data = form.cleaned_data
    if data["username"]:
        qs = qs.filter(username__icontains=data["username"])
    if data["action"]:
        qs = qs.filter(action=data["action"])
    if data["object_type"]:
        qs = qs.filter(object_type=data["object_type"])
    if data.get("department"):
        qs = qs.filter(department_condition(data["department"].pk))
    # created_at indeksinin kullanılabilmesi için gün sınırlarıyla aralık karşılaştırması.
    if data["date_from"]:
        qs = qs.filter(created_at__gte=start_of_day(data["date_from"]))
    if data["date_to"]:
        qs = qs.filter(created_at__lt=start_of_day(data["date_to"] + timedelta(days=1)))
    return qs


@role_required(lambda u: u.can_view_department_audit)
def log_list(request):
    form = AuditFilterForm(request.GET or None, user=request.user)
    logs = filter_logs(form, request.user)

    if request.GET.get("format") == "csv":
        return export_csv(logs)

    page = Paginator(logs, 50).get_page(request.GET.get("page"))
    scope = None if request.user.is_system_admin else request.user.department
    return render(request, "audit/log_list.html", {"form": form, "page_obj": page, "scope_department": scope})


def details_as_text(details):
    if not details:
        return ""
    parts = [f"{label}: {v.get('eski') or '(boş)'} → {v.get('yeni') or '(boş)'}" for label, v in details.get("changes", {}).items()]
    parts += [f"{k}: {v}" for k, v in details.items() if k not in ("changes", "changed")]
    return " | ".join(parts)


def export_csv(logs):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    response["Content-Disposition"] = f'attachment; filename="islem_kayitlari_{stamp}.csv"'
    # Excel'in Türkçe karakterleri doğru göstermesi için UTF-8 BOM.
    response.write("﻿")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Zaman", "Kullanıcı", "İşlem", "Nesne türü", "Nesne no", "Nesne", "IP", "Ayrıntılar"])
    for log in logs.iterator():
        writer.writerow(
            [
                timezone.localtime(log.created_at).strftime("%d.%m.%Y %H:%M:%S"),
                log.username,
                log.get_action_display(),
                log.object_type,
                log.object_id,
                log.object_repr,
                log.ip_address or "",
                details_as_text(log.details),
            ]
        )
    return response
