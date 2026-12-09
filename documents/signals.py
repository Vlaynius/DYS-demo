"""Arama metninin (Document.search_text) her değişiklikte otomatik güncellenmesi.

Belge, etiket veya sürüm hangi ekrandan/komuttan değişirse değişsin arama
dizini tutarlı kalır. Güncelleme QuerySet.update() ile yapıldığı için
post_save sinyalini yeniden tetiklemez (sonsuz döngü oluşmaz).
"""
from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver

from .models import Document, DocumentVersion, Tag
from .text import build_search_text


def refresh_search_text(document_ids):
    for doc in Document.objects.filter(pk__in=list(document_ids)).prefetch_related("tags", "versions"):
        text = build_search_text(
            doc, [t.name for t in doc.tags.all()], [v.original_name for v in doc.versions.all()]
        )
        if text != doc.search_text:
            Document.objects.filter(pk=doc.pk).update(search_text=text)


@receiver(post_save, sender=Document)
def document_saved(sender, instance, raw=False, **kwargs):
    if not raw:
        refresh_search_text([instance.pk])


@receiver(post_save, sender=DocumentVersion)
def version_saved(sender, instance, raw=False, **kwargs):
    if not raw:
        refresh_search_text([instance.document_id])


@receiver(m2m_changed, sender=Document.tags.through)
def tags_changed(sender, instance, action, reverse, pk_set, **kwargs):
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    if not reverse:
        refresh_search_text([instance.pk])
    elif pk_set:
        refresh_search_text(pk_set)


@receiver(post_save, sender=Tag)
def tag_renamed(sender, instance, created, raw=False, **kwargs):
    if not created and not raw:
        refresh_search_text(instance.documents.values_list("pk", flat=True))
