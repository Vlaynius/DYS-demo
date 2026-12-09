from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("belgeler/", views.document_list, name="list"),
    path("belgeler/yeni/", views.document_create, name="create"),
    path("belgeler/<int:pk>/", views.document_detail, name="detail"),
    path("belgeler/<int:pk>/duzenle/", views.document_edit, name="edit"),
    path("belgeler/<int:pk>/surum/", views.version_upload, name="version_upload"),
    path("belgeler/<int:pk>/surum/<int:version_id>/indir/", views.version_download, name="download"),
    path("belgeler/<int:pk>/arsivle/", views.document_archive, name="archive"),
    path("belgeler/<int:pk>/arsivden-cikar/", views.document_unarchive, name="unarchive"),
    path("belgeler/<int:pk>/cop-kutusuna-tasi/", views.document_trash, name="trash_document"),
    path("belgeler/<int:pk>/geri-yukle/", views.document_restore, name="restore"),
    path("belgeler/<int:pk>/kalici-sil/", views.document_purge, name="purge"),
    path("arsiv/", views.archive_list, name="archive_list"),
    path("cop-kutusu/", views.trash_list, name="trash"),
    path("kategoriler/", views.category_list, name="category_list"),
    path("kategoriler/yeni/", views.category_create, name="category_create"),
    path("kategoriler/<int:pk>/duzenle/", views.category_edit, name="category_edit"),
    path("kategoriler/<int:pk>/sil/", views.category_delete, name="category_delete"),
]
