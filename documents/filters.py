"""Arama ve filtreleme."""
from datetime import datetime, time, timedelta

from django import forms
from django.utils import timezone
from django.conf import settings
from django.db.models import Exists, OuterRef, Q

from core.forms import BootstrapFormMixin

from .forms import CategoryChoiceField, category_queryset
from .models import Category, Document, DocumentVersion, Tag
from .text import normalize_search

SORT_CHOICES = [
    ("-updated_at", "Son güncellenen"),
    ("-created_at", "En yeni"),
    ("created_at", "En eski"),
    ("title", "Başlık (A-Z)"),
    ("-title", "Başlık (Z-A)"),
]
MAX_SEARCH_TERMS = 8


class DocumentFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(label="Arama", required=False, max_length=200)
    category = CategoryChoiceField(label="Kategori", queryset=Category.objects.none(), required=False)
    tag = forms.ModelChoiceField(label="Etiket", queryset=Tag.objects.all(), required=False)
    confidentiality = forms.ChoiceField(
        label="Gizlilik", required=False, choices=[("", "Tümü")] + Document.Confidentiality.choices
    )
    file_type = forms.ChoiceField(label="Dosya türü", required=False)
    owner = forms.ChoiceField(label="Sahip", required=False, choices=[("", "Tümü"), ("me", "Yalnızca benim")])
    date_from = forms.DateField(label="Başlangıç", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(label="Bitiş", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    sort = forms.ChoiceField(label="Sıralama", required=False, choices=SORT_CHOICES)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = category_queryset(active_only=False, user=user)
        self.fields["file_type"].choices = [("", "Tümü")] + [
            (ext, ext.upper()) for ext in settings.DYS_ALLOWED_EXTENSIONS
        ]

    @property
    def has_filters(self):
        return self.is_bound and any(v for k, v in self.data.items() if k not in ("page", "sort"))


def search_terms(query):
    """Arama ifadesini Türkçe kurallarla normalleştirilmiş kelimelere ayırır."""
    return [t for t in normalize_search(query).split() if t][:MAX_SEARCH_TERMS]


def search_condition(term):
    """Bir terim için: belge no, başlık, açıklama, etiket veya dosya adı eşleşmesi.
    Tüm bu alanlar önceden normalleştirilmiş tek bir sütunda (search_text) tutulur;
    böylece JOIN gerekmez, sonuçlar tekrarlanmaz ve Türkçe karakter/büyük-küçük harf
    farkı sorun olmaz ('ŞARTNAME', 'şartname', 'sartname' aynı sonucu verir)."""
    return Q(search_text__contains=term)


def start_of_day(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def apply_filters(queryset, form, user):
    if not form.is_valid():
        return queryset.order_by("-updated_at")
    data = form.cleaned_data

    for term in search_terms(data.get("q")):
        queryset = queryset.filter(search_condition(term))
    if data.get("category"):
        queryset = queryset.filter(category_id__in=data["category"].descendant_ids())
    if data.get("tag"):
        queryset = queryset.filter(tags=data["tag"])
    if data.get("confidentiality"):
        queryset = queryset.filter(confidentiality=data["confidentiality"])
    if data.get("file_type"):
        queryset = queryset.filter(
            Exists(DocumentVersion.objects.filter(document_id=OuterRef("pk"), extension=data["file_type"]))
        )
    if data.get("owner") == "me":
        queryset = queryset.filter(owner=user)
    # Tarih filtresi, sütuna fonksiyon uygulayan "created_at__date" yerine yerel gün
    # başlangıcına göre aralık karşılaştırmasıyla yapılır; böylece created_at indeksi kullanılır.
    if data.get("date_from"):
        queryset = queryset.filter(created_at__gte=start_of_day(data["date_from"]))
    if data.get("date_to"):
        queryset = queryset.filter(created_at__lt=start_of_day(data["date_to"] + timedelta(days=1)))

    return queryset.order_by(data.get("sort") or "-updated_at", "-id")
