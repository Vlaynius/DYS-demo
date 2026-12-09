from django import template
from django.utils.html import format_html, format_html_join

register = template.Library()

DETAIL_LABELS = {
    "file": "Dosya",
    "size": "Boyut",
    "sha256": "SHA-256",
    "version": "Sürüm",
    "versions": "Sürüm sayısı",
    "role": "Rol",
    "reason": "Neden",
    "path": "Adres",
    "document_id": "Belge no",
}


@register.filter
def audit_details(details):
    """İşlem kaydı ayrıntılarını okunur HTML'e çevirir. Değişikliklerde eski → yeni değer
    gösterilir. Tüm değerler format_html ile kaçışlanır (kayıt içeriği kullanıcı girdisidir)."""
    if not details:
        return ""
    parts = []
    changes = details.get("changes")
    if changes:
        parts.append(
            format_html_join(
                "",
                '<div><strong>{}:</strong> <span class="text-danger text-decoration-line-through">{}</span>'
                ' → <span class="text-success">{}</span></div>',
                (
                    (label, values.get("eski") or "(boş)", values.get("yeni") or "(boş)")
                    for label, values in changes.items()
                ),
            )
        )
    elif details.get("changed") is not None and not changes:
        parts.append(format_html('<div class="text-muted">{}</div>', "Değişiklik yok" if not details["changed"] else ", ".join(map(str, details["changed"]))))
    others = [(DETAIL_LABELS.get(k, k), v) for k, v in details.items() if k not in ("changes", "changed")]
    if others:
        parts.append(format_html_join("", "<div><strong>{}:</strong> {}</div>", others))
    return format_html("{}", format_html_join("", "{}", ((p,) for p in parts)))


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Mevcut sorgu parametrelerini koruyarak (filtreler) yalnızca verilenleri değiştirir.
    Sayfalama bağlantılarında arama/filtre kriterlerinin kaybolmaması için kullanılır."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()


@register.filter
def confidentiality_class(value):
    return {"PUBLIC": "success", "INTERNAL": "primary", "CONFIDENTIAL": "danger"}.get(value, "secondary")


@register.filter
def status_class(value):
    return {"ACTIVE": "success", "ARCHIVED": "warning", "TRASHED": "secondary"}.get(value, "secondary")


@register.filter
def file_icon(extension):
    ext = (extension or "").lower()
    if ext == "pdf":
        return "bi-file-earmark-pdf text-danger"
    if ext in {"doc", "docx", "odt"}:
        return "bi-file-earmark-word text-primary"
    if ext in {"xls", "xlsx", "ods", "csv"}:
        return "bi-file-earmark-excel text-success"
    if ext in {"ppt", "pptx", "odp"}:
        return "bi-file-earmark-ppt text-warning"
    if ext in {"png", "jpg", "jpeg", "gif", "tif", "tiff"}:
        return "bi-file-earmark-image text-info"
    if ext == "txt":
        return "bi-file-earmark-text"
    return "bi-file-earmark"
