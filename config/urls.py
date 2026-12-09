from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "DYS Yönetim Paneli"
admin.site.site_title = "DYS"
admin.site.index_title = "Teknik yönetim"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("hesap/", include("accounts.urls")),
    path("denetim/", include("audit.urls")),
    path("raporlar/", include("analytics.urls")),
    path("", include("documents.urls")),
]
