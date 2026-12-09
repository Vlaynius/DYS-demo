from collections import defaultdict

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Subquery, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from audit.models import AuditLog
from audit.services import change_details, log_action, snapshot

from . import permissions as perms
from . import services
from .filters import DocumentFilterForm, apply_filters
from .forms import CategoryForm, DocumentCreateForm, DocumentForm, VersionUploadForm
from .models import Category, Document, DocumentVersion

A = AuditLog.Action
# Güncelleme kayıtlarında eski → yeni değeri tutulan alanlar.
DOCUMENT_AUDIT_FIELDS = ["title", "description", "category", "confidentiality"]
CATEGORY_AUDIT_FIELDS = ["name", "parent", "department", "description", "retention_years", "is_active"]


def tag_list(document):
    return ", ".join(sorted(document.tags.values_list("name", flat=True), key=str.casefold))


# --- Yardımcılar ---------------------------------------------------------------
def get_document_for(request, pk):
    """Belgeyi yalnızca kullanıcının görebildiği kümeden getirir. Görme yetkisi yoksa
    belgenin varlığı da açığa çıkmasın diye 404 döner, deneme kayda geçer."""
    try:
        return perms.visible_documents(request.user).select_related("category", "owner", "department").get(pk=pk)
    except Document.DoesNotExist:
        if Document.objects.filter(pk=pk).exists():
            log_action(request, A.ACCESS_DENIED, details={"document_id": pk, "path": request.path})
        raise Http404("Belge bulunamadı.")


def deny(request, document, reason):
    log_action(request, A.ACCESS_DENIED, document, details={"reason": reason, "path": request.path})
    raise PermissionDenied(reason)


def with_list_annotations(queryset):
    """Listede gösterilecek güncel sürüm bilgilerini alt sorgu ile ekler.
    (Her satır için ayrı sorgu atılmasını - N+1 problemi - önler; GROUP BY gerektirmez.)"""
    latest = DocumentVersion.objects.filter(document_id=OuterRef("pk")).order_by("-version_no")
    return queryset.select_related("category__parent", "owner", "department").annotate(
        latest_version=Subquery(latest.values("version_no")[:1]),
        latest_ext=Subquery(latest.values("extension")[:1]),
        latest_size=Subquery(latest.values("file_size")[:1]),
    )


def render_document_list(request, base_queryset, mode, title):
    form = DocumentFilterForm(request.GET or None, user=request.user)
    queryset = with_list_annotations(apply_filters(base_queryset, form, request.user))
    page = Paginator(queryset, settings.DYS_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "documents/document_list.html",
        {"form": form, "page_obj": page, "mode": mode, "title": title},
    )


# --- Ana panel -----------------------------------------------------------------
@login_required
def dashboard(request):
    visible = perms.visible_documents(request.user)
    active = visible.filter(status=Document.Status.ACTIVE)
    context = {
        "stats": {
            "active": active.count(),
            "archived": visible.filter(status=Document.Status.ARCHIVED).count(),
            "mine": visible.filter(owner=request.user).exclude(status=Document.Status.TRASHED).count(),
            "categories": perms.visible_categories(request.user).filter(is_active=True).count(),
        },
        "recent_documents": with_list_annotations(active).order_by("-updated_at")[:8],
        "by_category": active.values("category__name").annotate(total=Count("id")).order_by("-total")[:6],
    }
    if request.user.can_view_audit:
        context["recent_activity"] = AuditLog.objects.select_related("user")[:8]
        context["storage_bytes"] = DocumentVersion.objects.aggregate(total=Sum("file_size"))["total"] or 0
        context["trashed_count"] = Document.objects.filter(status=Document.Status.TRASHED).count()
    return render(request, "documents/dashboard.html", context)


# --- Listeleme / arama -----------------------------------------------------------
@login_required
def document_list(request):
    base = perms.visible_documents(request.user).filter(status=Document.Status.ACTIVE)
    return render_document_list(request, base, "active", "Belgeler")


@login_required
def archive_list(request):
    base = perms.visible_documents(request.user).filter(status=Document.Status.ARCHIVED)
    return render_document_list(request, base, "archive", "Dijital Arşiv")


@role_required(lambda u: u.is_system_admin)
def trash_list(request):
    base = Document.objects.filter(status=Document.Status.TRASHED)
    return render_document_list(request, base, "trash", "Çöp Kutusu")


# --- Belge işlemleri -------------------------------------------------------------
@role_required(lambda u: u.can_upload)
def document_create(request):
    form = DocumentCreateForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        document = services.create_document(form, request.user, form.cleaned_data["file"])
        version = document.current_version
        log_action(
            request,
            A.DOC_CREATE,
            document,
            details={"file": version.original_name, "size": version.file_size, "sha256": version.checksum_sha256},
        )
        warn_duplicates(request, version)
        messages.success(request, f"{document.document_no} numaralı belge oluşturuldu.")
        return redirect("documents:detail", pk=document.pk)
    return render(request, "documents/document_form.html", {"form": form, "title": "Yeni belge yükle"})


def warn_duplicates(request, version):
    duplicates = services.find_duplicates(version).filter(
        document__in=perms.visible_documents(request.user)
    )[:3]
    if duplicates:
        numbers = ", ".join(d.document.document_no for d in duplicates)
        messages.warning(request, f"Bu dosyanın aynısı başka belgelerde de mevcut: {numbers}")


@login_required
def document_detail(request, pk):
    document = get_document_for(request, pk)
    versions = list(document.versions.select_related("uploaded_by"))
    current = versions[0] if versions else None
    document._current_version = current
    log_action(request, A.DOC_VIEW, document)

    document_perms = perms.document_permissions(request.user, document)
    context = {
        "document": document,
        "versions": versions,
        "current": current,
        "can": document_perms,
        "previewable": bool(current and current.extension in services.PREVIEWABLE_EXTENSIONS),
        "tags": document.tags.all(),
    }
    if current:
        context["duplicates"] = services.find_duplicates(current).filter(
            document__in=perms.visible_documents(request.user)
        )[:5]
    if document_perms["edit"] or request.user.is_system_admin:
        context["history"] = AuditLog.objects.filter(object_type="document", object_id=str(document.pk)).exclude(
            action=A.DOC_VIEW
        )[:15]
    return render(request, "documents/document_detail.html", context)


@login_required
def document_edit(request, pk):
    document = get_document_for(request, pk)
    if not perms.can_edit(request.user, document):
        deny(request, document, "Belgeyi düzenleme yetkiniz yok.")
    before = snapshot(document, DOCUMENT_AUDIT_FIELDS)
    tags_before = {"Etiketler": tag_list(document)}
    form = DocumentForm(request.POST or None, instance=document, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        form.save_tags(document)
        details = change_details(document, before, tags_before, {"Etiketler": tag_list(document)})
        log_action(request, A.DOC_UPDATE, document, details=details)
        messages.success(request, "Belge bilgileri güncellendi.")
        return redirect("documents:detail", pk=document.pk)
    return render(
        request, "documents/document_form.html", {"form": form, "title": "Belge bilgilerini düzenle", "document": document}
    )


@login_required
def version_upload(request, pk):
    document = get_document_for(request, pk)
    if not perms.can_edit(request.user, document):
        deny(request, document, "Bu belgeye sürüm ekleme yetkiniz yok.")
    form = VersionUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        version = services.add_version(document, request.user, form.cleaned_data["file"], form.cleaned_data["note"])
        log_action(
            request,
            A.VERSION_UPLOAD,
            document,
            details={"version": version.version_no, "file": version.original_name, "sha256": version.checksum_sha256},
        )
        warn_duplicates(request, version)
        messages.success(request, f"Sürüm {version.version_no} yüklendi.")
        return redirect("documents:detail", pk=document.pk)
    return render(request, "documents/version_form.html", {"form": form, "document": document})


@login_required
@xframe_options_sameorigin  # PDF önizlemesi aynı sitedeki iframe içinde gösterilebilsin.
def version_download(request, pk, version_id):
    document = get_document_for(request, pk)
    version = get_object_or_404(DocumentVersion, pk=version_id, document=document)
    inline = request.GET.get("inline") == "1" and version.extension in services.PREVIEWABLE_EXTENSIONS
    try:
        handle = version.file.storage.open(version.file.name, "rb")
    except FileNotFoundError:
        raise Http404("Dosya depolama alanında bulunamadı.")
    log_action(
        request,
        A.DOC_PREVIEW if inline else A.DOC_DOWNLOAD,
        document,
        details={"version": version.version_no},
    )
    response = FileResponse(
        handle,
        as_attachment=not inline,
        filename=version.original_name,
        content_type=version.mime_type or "application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    return response


def _post_action(request, pk, check, action, service, success_message, redirect_to="detail"):
    document = get_document_for(request, pk)
    if not check(request.user, document):
        deny(request, document, "Bu işlem için yetkiniz yok veya belge durumu uygun değil.")
    service(document)
    log_action(request, action, document)
    messages.success(request, success_message)
    if redirect_to == "detail":
        return redirect("documents:detail", pk=document.pk)
    return redirect(redirect_to)


@require_POST
@login_required
def document_archive(request, pk):
    return _post_action(
        request,
        pk,
        perms.can_archive,
        A.DOC_ARCHIVE,
        lambda d: services.archive_document(d, request.user),
        "Belge arşivlendi.",
    )


@require_POST
@login_required
def document_unarchive(request, pk):
    return _post_action(
        request, pk, perms.can_unarchive, A.DOC_UNARCHIVE, services.unarchive_document, "Belge arşivden çıkarıldı."
    )


@require_POST
@login_required
def document_trash(request, pk):
    return _post_action(
        request,
        pk,
        perms.can_trash,
        A.DOC_TRASH,
        services.trash_document,
        "Belge çöp kutusuna taşındı.",
        redirect_to="documents:list",
    )


@require_POST
@login_required
def document_restore(request, pk):
    return _post_action(
        request, pk, perms.can_restore, A.DOC_RESTORE, services.restore_document, "Belge geri yüklendi."
    )


@require_POST
@login_required
def document_purge(request, pk):
    document = get_document_for(request, pk)
    if not perms.can_purge(request.user, document):
        deny(request, document, "Kalıcı silme yetkiniz yok.")
    # Kayıt, belge silinmeden önce yazılır; nesne bilgileri kayıtta korunur.
    log_action(request, A.DOC_PURGE, document, details={"versions": document.versions.count()})
    services.purge_document(document)
    messages.success(request, "Belge ve tüm sürümleri kalıcı olarak silindi.")
    return redirect("documents:trash")


# --- Kategori yönetimi -----------------------------------------------------------
can_manage_categories = role_required(lambda u: u.can_manage_categories)


def category_tree(user):
    """Kullanıcının görebildiği kategorileri ağaç sırasıyla (derinlik bilgisiyle) döndürür."""
    categories = list(
        perms.visible_categories(user)
        .select_related("department")
        .annotate(document_count=Count("documents", distinct=True))
        .order_by("name")
    )
    children = defaultdict(list)
    for category in categories:
        category.can_manage = perms.can_manage_category(user, category)
        children[category.parent_id].append(category)
    ordered = []

    def walk(parent_id, depth):
        for category in children[parent_id]:
            category.depth = depth
            ordered.append(category)
            walk(category.pk, depth + 1)

    walk(None, 0)
    return ordered


def get_managed_category(request, pk):
    """Görülemeyen kategori için 404, görülen ama yönetilemeyen için 403 (kayıtlı)."""
    category = get_object_or_404(perms.visible_categories(request.user), pk=pk)
    if not perms.can_manage_category(request.user, category):
        log_action(
            request,
            A.ACCESS_DENIED,
            category,
            details={"reason": "Kategori başka birime ait veya kurum geneli", "path": request.path},
        )
        raise PermissionDenied("Bu kategoriyi yalnızca sistem yöneticisi veya ilgili birimin yöneticisi düzenleyebilir.")
    return category


@login_required
def category_list(request):
    return render(request, "documents/category_list.html", {"categories": category_tree(request.user)})


@can_manage_categories
def category_create(request):
    form = CategoryForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        category = form.save()
        log_action(request, A.CATEGORY_CREATE, category)
        messages.success(request, "Kategori oluşturuldu.")
        return redirect("documents:category_list")
    return render(request, "documents/category_form.html", {"form": form, "title": "Yeni kategori"})


@can_manage_categories
def category_edit(request, pk):
    category = get_managed_category(request, pk)
    before = snapshot(category, CATEGORY_AUDIT_FIELDS)
    form = CategoryForm(request.POST or None, instance=category, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, A.CATEGORY_UPDATE, category, details=change_details(category, before))
        messages.success(request, "Kategori güncellendi.")
        return redirect("documents:category_list")
    return render(request, "documents/category_form.html", {"form": form, "title": f"Kategori düzenle: {category.name}"})


@can_manage_categories
def category_delete(request, pk):
    category = get_managed_category(request, pk)
    in_use = category.documents.exists() or category.children.exists()
    if request.method == "POST":
        if in_use:
            messages.error(request, "Belge veya alt kategori içeren kategori silinemez. Pasif hale getirebilirsiniz.")
            return redirect("documents:category_list")
        log_action(request, A.CATEGORY_DELETE, category)
        category.delete()
        messages.success(request, "Kategori silindi.")
        return redirect("documents:category_list")
    return render(request, "documents/category_confirm_delete.html", {"category": category, "in_use": in_use})
