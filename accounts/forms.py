from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError

from audit.services import is_locked_out
from core.forms import BootstrapFormMixin

from .models import Department, User


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def clean(self):
        username = self.cleaned_data.get("username")
        if username and is_locked_out(username):
            raise ValidationError(
                "Çok sayıda başarısız giriş denemesi yapıldı. Hesap %(minutes)s dakika süreyle kilitlendi.",
                code="locked",
                params={"minutes": settings.DYS_LOCKOUT_MINUTES},
            )
        return super().clean()


class DysPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class AdminSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    pass


class UserCreateForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "title", "role", "department", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(is_active=True)


class UserEditForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "title", "role", "department", "is_active")

    def __init__(self, *args, acting_user=None, **kwargs):
        self.acting_user = acting_user
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        if self.instance.is_superuser:
            # Süper kullanıcının rolü her zaman yöneticidir.
            self.fields["role"].disabled = True

    def clean(self):
        cleaned = super().clean()
        if self.acting_user and self.instance.pk == self.acting_user.pk:
            if cleaned.get("is_active") is False:
                raise ValidationError("Kendi hesabınızı pasif yapamazsınız.")
            if cleaned.get("role") and cleaned["role"] != User.Role.ADMIN and not self.instance.is_superuser:
                raise ValidationError("Kendi yönetici yetkinizi kaldıramazsınız.")
        return cleaned


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "title")


class DepartmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Department
        fields = ("name", "code", "is_active")

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()
