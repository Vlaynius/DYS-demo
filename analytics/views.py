from django import forms
from django.shortcuts import render

from accounts.decorators import role_required
from accounts.models import Department
from core.forms import BootstrapFormMixin

from .services import PERIOD_CHOICES, build_report


class ReportFilterForm(BootstrapFormMixin, forms.Form):
    days = forms.TypedChoiceField(label="Dönem", choices=PERIOD_CHOICES, coerce=int, required=False)
    department = forms.ModelChoiceField(
        label="Birim", required=False, queryset=Department.objects.order_by("name"), empty_label="Tüm kurum"
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is None or not user.is_system_admin:
            del self.fields["department"]


@role_required(lambda u: u.can_view_department_audit)
def reports(request):
    form = ReportFilterForm(request.GET or None, user=request.user)
    days, department = 90, None
    if form.is_valid():
        days = form.cleaned_data.get("days") or 90
        department = form.cleaned_data.get("department")
    context = build_report(request.user, days=days, department=department)
    context["form"] = form
    return render(request, "analytics/reports.html", context)
