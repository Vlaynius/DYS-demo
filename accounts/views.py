from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from audit.models import AuditLog
from audit.services import change_details, log_action, snapshot

from .decorators import role_required
from .forms import (
    AdminSetPasswordForm,
    DepartmentForm,
    DysPasswordChangeForm,
    LoginForm,
    ProfileForm,
    UserCreateForm,
    UserEditForm,
)
from .models import Department, User

is_user_admin = role_required(lambda u: u.can_manage_users)
# Güncelleme kayıtlarında eski → yeni değeri tutulan alanlar (şifre hiçbir zaman kaydedilmez).
USER_AUDIT_FIELDS = ["first_name", "last_name", "email", "title", "role", "department", "is_active"]
DEPARTMENT_AUDIT_FIELDS = ["name", "code", "is_active"]


class DysLoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class DysPasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    form_class = DysPasswordChangeForm
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, AuditLog.Action.PASSWORD_CHANGE, self.request.user)
        messages.success(self.request, "Şifreniz değiştirildi.")
        return response


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profil bilgileriniz güncellendi.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


# --- Kullanıcı yönetimi (yalnızca sistem yöneticisi) --------------------------
@is_user_admin
def user_list(request):
    users = User.objects.select_related("department").order_by("username")
    q = request.GET.get("q", "").strip()
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
        )
    role = request.GET.get("role")
    if role:
        users = users.filter(role=role)
    page = Paginator(users, 25).get_page(request.GET.get("page"))
    return render(request, "accounts/user_list.html", {"page_obj": page, "q": q, "roles": User.Role.choices, "role": role})


@is_user_admin
def user_create(request):
    form = UserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        log_action(request, AuditLog.Action.USER_CREATE, user, details={"role": user.role})
        messages.success(request, f"{user.username} kullanıcısı oluşturuldu.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_form.html", {"form": form, "title": "Yeni kullanıcı"})


@is_user_admin
def user_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    before = snapshot(target, USER_AUDIT_FIELDS)
    form = UserEditForm(request.POST or None, instance=target, acting_user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, AuditLog.Action.USER_UPDATE, target, details=change_details(target, before))
        messages.success(request, "Kullanıcı bilgileri güncellendi.")
        return redirect("accounts:user_list")
    return render(
        request, "accounts/user_form.html", {"form": form, "title": f"Kullanıcı düzenle: {target.username}", "target": target}
    )


@is_user_admin
def user_set_password(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = AdminSetPasswordForm(target, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, AuditLog.Action.USER_PASSWORD_SET, target)
        messages.success(request, f"{target.username} için yeni şifre atandı.")
        return redirect("accounts:user_list")
    return render(request, "accounts/set_password.html", {"form": form, "target": target})


# --- Birim yönetimi -----------------------------------------------------------
@is_user_admin
def department_list(request):
    departments = Department.objects.annotate(user_count=Count("users", distinct=True))
    return render(request, "accounts/department_list.html", {"departments": departments})


@is_user_admin
def department_create(request):
    form = DepartmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        dept = form.save()
        log_action(request, AuditLog.Action.DEPARTMENT_CREATE, dept)
        messages.success(request, "Birim oluşturuldu.")
        return redirect("accounts:department_list")
    return render(request, "accounts/department_form.html", {"form": form, "title": "Yeni birim"})


@is_user_admin
def department_edit(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    before = snapshot(dept, DEPARTMENT_AUDIT_FIELDS)
    form = DepartmentForm(request.POST or None, instance=dept)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, AuditLog.Action.DEPARTMENT_UPDATE, dept, details=change_details(dept, before))
        messages.success(request, "Birim güncellendi.")
        return redirect("accounts:department_list")
    return render(request, "accounts/department_form.html", {"form": form, "title": f"Birim düzenle: {dept.name}"})
