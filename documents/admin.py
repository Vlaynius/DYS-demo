from django.contrib import admin

from .models import Category, Document, DocumentVersion, Tag


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "department", "retention_years", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("name",)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ("name",)


class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    readonly_fields = ("version_no", "original_name", "file_size", "checksum_sha256", "uploaded_by", "uploaded_at")
    fields = readonly_fields + ("note",)
    can_delete = False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("document_no", "title", "category", "owner", "department", "confidentiality", "status", "updated_at")
    list_filter = ("status", "confidentiality", "department", "category")
    search_fields = ("document_no", "title", "description")
    readonly_fields = ("document_no", "created_at", "updated_at", "archived_at", "archived_by", "trashed_at")
    inlines = [DocumentVersionInline]
