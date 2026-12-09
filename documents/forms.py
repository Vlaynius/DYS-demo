from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError

from core.forms import BootstrapFormMixin

from accounts.models import Department

from . import permissions as perms
from .models import Category, Document, Tag
from .services import validate_upload
from .text import normalize_search

MAX_TAGS = 15


def dropzone_attrs(field, title_target=None):
    """Dosya alanını sürükle-bırak kutusuna çeviren (static/js/dropzone.js) öznitelikler."""
    attrs = {
        "data-dropzone": "1",
        "data-allowed": ",".join(settings.DYS_ALLOWED_EXTENSIONS),
        "data-max-mb": f"{settings.DYS_MAX_UPLOAD_MB:g}",
        "accept": ",".join(f".{ext}" for ext in settings.DYS_ALLOWED_EXTENSIONS),
    }
    if title_target:
        attrs["data-title-target"] = title_target
    field.widget.attrs.update(attrs)


class SortedByLabelIterator(forms.models.ModelChoiceIterator):
    """Seçenekleri tam yola göre ("Mali İşler / Faturalar") sıralar; böylece alt
    kategoriler üst kategorilerinin hemen altında, ağaç düzeninde listelenir."""

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        choices = [self.choice(obj) for obj in self.queryset]
        yield from sorted(choices, key=lambda c: normalize_search(c[1]))


class CategoryChoiceField(forms.ModelChoiceField):
    iterator = SortedByLabelIterator

    def label_from_instance(self, obj):
        return obj.full_path


def category_queryset(active_only=True, user=None):
    """Seçim listelerindeki kategoriler. user verilirse yalnızca kullanıcının
    görebildiği (ortak + kendi birimi) kategoriler döner."""
    qs = Category.objects.select_related("parent__parent__parent")
    if active_only:
        qs = qs.filter(is_active=True)
    if user is not None:
        qs = perms.visible_categories(user, qs)
    return qs


class DocumentForm(BootstrapFormMixin, forms.ModelForm):
    category = CategoryChoiceField(label="Kategori", queryset=Category.objects.none())
    tags_text = forms.CharField(
        label="Etiketler",
        required=False,
        help_text="Virgülle ayırarak yazın. Örn: sözleşme, 2026, tedarikçi",
    )

    class Meta:
        model = Document
        fields = ["title", "description", "category", "confidentiality"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = category_queryset(user=user)
        if self.instance.pk and self.instance.category_id:
            # Belgenin mevcut kategorisi (ör. kullanıcının birimi sonradan değiştiyse) listede kalsın;
            # kayıt sırasında form kendiliğinden geçersiz olmasın.
            qs = qs | Category.objects.filter(pk=self.instance.category_id)
        self.fields["category"].queryset = qs.distinct()
        if self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(self.instance.tags.values_list("name", flat=True))

    def clean_tags_text(self):
        raw = self.cleaned_data.get("tags_text", "")
        names, seen = [], set()
        for part in raw.split(","):
            name = " ".join(part.split())[:50]
            key = name.casefold()
            if name and key not in seen:
                seen.add(key)
                names.append(name)
        if len(names) > MAX_TAGS:
            raise ValidationError(f"En fazla {MAX_TAGS} etiket girilebilir.")
        return names

    def save_tags(self, document):
        tags = []
        for name in self.cleaned_data.get("tags_text", []):
            tag = Tag.objects.filter(name__iexact=name).first() or Tag.objects.create(name=name)
            tags.append(tag)
        document.tags.set(tags)


class DocumentCreateForm(DocumentForm):
    file = forms.FileField(label="Dosya")
    # Dosya en üstte: seçilince başlık boşsa dosya adından önerilir.
    field_order = ["file", "title", "description", "category", "confidentiality", "tags_text"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["file"].help_text = (
            f"İzin verilen türler: {', '.join(settings.DYS_ALLOWED_EXTENSIONS)}. "
            f"En fazla {settings.DYS_MAX_UPLOAD_MB:g} MB."
        )
        dropzone_attrs(self.fields["file"], title_target=self["title"].id_for_label)

    def clean_file(self):
        return validate_upload(self.cleaned_data["file"])


class VersionUploadForm(BootstrapFormMixin, forms.Form):
    file = forms.FileField(label="Yeni sürüm dosyası")
    note = forms.CharField(label="Sürüm notu", max_length=255, required=False, help_text="Bu sürümde ne değişti?")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        dropzone_attrs(self.fields["file"])

    def clean_file(self):
        return validate_upload(self.cleaned_data["file"])


class CategoryForm(BootstrapFormMixin, forms.ModelForm):
    parent = CategoryChoiceField(label="Üst kategori", queryset=Category.objects.none(), required=False)

    class Meta:
        model = Category
        fields = ["name", "parent", "department", "description", "retention_years", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        # Sistem yöneticisi (veya user verilmeyen iç kullanım) birimi serbestçe seçer;
        # birim yöneticisinin kategorileri her zaman kendi birimine bağlanır.
        self.restricted = user is not None and not user.is_system_admin
        qs = category_queryset(active_only=False, user=user)
        if self.instance.pk:
            # Döngüsel hiyerarşiyi önlemek için kendisi ve alt kategorileri üst olarak seçilemez.
            qs = qs.exclude(pk__in=self.instance.descendant_ids())
        self.fields["parent"].queryset = qs
        self.fields["department"].queryset = Department.objects.filter(is_active=True).order_by("name")
        self.fields["department"].empty_label = "Kurum geneli (tüm birimler)"
        if self.restricted:
            del self.fields["department"]

    def clean(self):
        cleaned = super().clean()
        name, parent = cleaned.get("name"), cleaned.get("parent")
        if self.restricted:
            department = self.user.department
        else:
            department = cleaned.get("department")
        if parent is not None and parent.department_id is not None:
            if department is None:
                department = parent.department  # birime bağlı üst kategorinin altı da o birime aittir
            elif department.pk != parent.department_id:
                raise ValidationError("Alt kategori, üst kategorisiyle aynı birime ait olmalıdır.")
        if self.instance.pk and department is not None:
            others = Category.objects.filter(pk__in=self.instance.descendant_ids()).exclude(pk=self.instance.pk)
            if others.exclude(department=department).exists():
                raise ValidationError(
                    "Bu kategorinin farklı birime ait veya kurum geneli alt kategorileri var; "
                    "önce onları düzenleyin."
                )
        cleaned["department"] = department
        self.instance.department = department
        if name:
            # Veritabanında NULL üst kategori benzersizlik kısıtına takılmadığı için
            # aynı adlı kök kategoriler burada uygulama katmanında engellenir.
            dupes = Category.objects.filter(name__iexact=name.strip(), parent=parent)
            if self.instance.pk:
                dupes = dupes.exclude(pk=self.instance.pk)
            if dupes.exists():
                raise ValidationError("Aynı üst kategori altında bu adla bir kategori zaten var.")
        return cleaned
