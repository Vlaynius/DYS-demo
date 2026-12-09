from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("giris/", views.DysLoginView.as_view(), name="login"),
    path("cikis/", auth_views.LogoutView.as_view(), name="logout"),
    path("profil/", views.profile, name="profile"),
    path("sifre-degistir/", views.DysPasswordChangeView.as_view(), name="password_change"),
    path("kullanicilar/", views.user_list, name="user_list"),
    path("kullanicilar/yeni/", views.user_create, name="user_create"),
    path("kullanicilar/<int:pk>/duzenle/", views.user_edit, name="user_edit"),
    path("kullanicilar/<int:pk>/sifre/", views.user_set_password, name="user_set_password"),
    path("birimler/", views.department_list, name="department_list"),
    path("birimler/yeni/", views.department_create, name="department_create"),
    path("birimler/<int:pk>/duzenle/", views.department_edit, name="department_edit"),
]
