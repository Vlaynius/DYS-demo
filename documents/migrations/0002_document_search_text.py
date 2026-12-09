from django.db import migrations, models

from documents.text import build_search_text


def fill_search_text(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    batch = []
    for doc in Document.objects.prefetch_related("tags", "versions").iterator(chunk_size=500):
        doc.search_text = build_search_text(
            doc, [t.name for t in doc.tags.all()], [v.original_name for v in doc.versions.all()]
        )
        batch.append(doc)
        if len(batch) >= 500:
            Document.objects.bulk_update(batch, ["search_text"])
            batch = []
    if batch:
        Document.objects.bulk_update(batch, ["search_text"])


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="search_text",
            field=models.TextField(blank=True, default="", editable=False, verbose_name="Arama metni"),
        ),
        migrations.RunPython(fill_search_text, migrations.RunPython.noop),
    ]
