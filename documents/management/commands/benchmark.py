"""Performans ölçümü (tez "sistem testleri" bölümü için gerçek ölçüm verisi üretir).

Geçici olarak N adet sentetik belge oluşturur, liste / arama / filtre / yetki
filtreli sorgu ve tam sayfa (HTML) yanıt sürelerini ölçer, sonuçları reports/
klasörüne Markdown ve JSON olarak yazar, ardından sentetik verileri siler.

    python manage.py benchmark --docs 5000 --repeat 30
"""
import json
import platform
import random
import statistics
import time
from datetime import timedelta
from pathlib import Path

import django
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.test import RequestFactory
from django.utils import timezone

from accounts.models import Department, User
from analytics import views as analytics_views
from analytics.services import build_report
from audit.models import AuditLog
from documents import views
from documents.filters import DocumentFilterForm, apply_filters
from documents.models import Category, Document, DocumentVersion, Tag
from documents.permissions import visible_documents
from documents.sample_files import make_text
from documents.text import build_search_text

PREFIX = "BENCH"
LOGS_PER_DOC = 5
WORDS = [
    "rapor", "sözleşme", "fatura", "toplantı", "tutanak", "yönetmelik", "bütçe", "plan", "personel",
    "proje", "teklif", "şartname", "denetim", "envanter", "talep", "onay", "genelge", "kılavuz",
]


def percentile(values, pct):
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(pct / 100 * len(ordered) + 0.5)) - 1))
    return ordered[index]


class Command(BaseCommand):
    help = "Sentetik veri ile performans ölçümü yapar ve rapor üretir."

    def add_arguments(self, parser):
        parser.add_argument("--docs", type=int, default=2000, help="Oluşturulacak sentetik belge sayısı")
        parser.add_argument("--repeat", type=int, default=20, help="Her senaryonun tekrar sayısı")
        parser.add_argument("--keep", action="store_true", help="Sentetik verileri silme")
        parser.add_argument("--output-dir", default="reports")

    def handle(self, *args, **opts):
        random.seed(42)
        self.stdout.write(f"{opts['docs']} sentetik belge oluşturuluyor...")
        started = time.perf_counter()
        ctx = self.create_data(opts["docs"])
        self.log_count = ctx["log_count"]
        setup_seconds = time.perf_counter() - started
        self.stdout.write(f"Veri hazırlandı ({setup_seconds:.1f} sn). Ölçümler başlıyor...")

        try:
            results = self.run_scenarios(ctx, opts["repeat"])
        finally:
            if not opts["keep"]:
                self.cleanup(ctx)
                self.stdout.write("Sentetik veriler silindi.")

        self.write_report(results, opts, setup_seconds)

    # --- Veri hazırlığı ---------------------------------------------------------
    @transaction.atomic
    def create_data(self, count):
        dept_a, _ = Department.objects.get_or_create(code=f"{PREFIX}A", defaults={"name": "Benchmark Birim A"})
        dept_b, _ = Department.objects.get_or_create(code=f"{PREFIX}B", defaults={"name": "Benchmark Birim B"})
        admin, _ = User.objects.get_or_create(
            username="bench_admin", defaults={"role": User.Role.ADMIN, "department": dept_a}
        )
        staff, _ = User.objects.get_or_create(
            username="bench_staff", defaults={"role": User.Role.STAFF, "department": dept_a}
        )
        other, _ = User.objects.get_or_create(
            username="bench_other", defaults={"role": User.Role.STAFF, "department": dept_b}
        )
        root, _ = Category.objects.get_or_create(name=f"{PREFIX} Kök", parent=None)
        subs = [Category.objects.get_or_create(name=f"{PREFIX} Alt {i}", parent=root)[0] for i in range(5)]
        tags = [Tag.objects.get_or_create(name=f"{PREFIX.lower()}-{w}")[0] for w in WORDS[:8]]

        # Tüm sentetik sürümler tek bir küçük dosyayı paylaşır (disk şişmesin).
        shared = DocumentVersion._meta.get_field("file").storage.save(
            "benchmark/ornek.txt", ContentFile(make_text(["benchmark"]))
        )

        owners = [(staff, dept_a), (other, dept_b), (admin, dept_a)]
        confs = [c for c, _ in Document.Confidentiality.choices]
        now = timezone.now()

        # Toplu kayıt (bulk_create) sinyalleri tetiklemez; bu yüzden arama metni burada üretilir.
        plans, documents = [], []
        for i in range(count):
            owner, dept = random.choice(owners)
            ext = random.choice(["pdf", "docx", "xlsx", "txt"])
            doc_tags = random.sample(tags, 2)
            doc = Document(
                document_no=f"{PREFIX}-{i:07d}",
                title=" ".join(random.sample(WORDS, 3)).capitalize() + f" {i}",
                description=f"Sentetik belge {i}: " + " ".join(random.sample(WORDS, 6)),
                category=random.choice(subs),
                owner=owner,
                department=dept,
                confidentiality=random.choice(confs),
            )
            file_name = f"belge_{i}.{ext}"
            doc.search_text = build_search_text(doc, [t.name for t in doc_tags], [file_name])
            documents.append(doc)
            plans.append((ext, file_name, doc_tags))
        Document.objects.bulk_create(documents, batch_size=1000)
        created = dict(
            Document.objects.filter(document_no__startswith=f"{PREFIX}-").values_list("document_no", "id")
        )

        # Oluşturulma tarihlerini son 3 yıla yay (tarih filtresi anlamlı olsun).
        # bulk_update, auto_now_add alanını ezmeden değer yazmayı sağlar.
        dated = []
        for doc in documents:
            doc.pk = doc.id = created[doc.document_no]
            doc.created_at = now - timedelta(days=random.randint(0, 1095))
            dated.append(doc)
        Document.objects.bulk_update(dated, ["created_at"], batch_size=1000)

        versions, through = [], []
        for doc, (ext, file_name, doc_tags) in zip(documents, plans):
            versions.append(
                DocumentVersion(
                    document_id=doc.pk,
                    version_no=1,
                    file=shared,
                    original_name=file_name,
                    extension=ext,
                    mime_type="application/octet-stream",
                    file_size=random.randint(10_000, 5_000_000),
                    checksum_sha256=f"{random.getrandbits(256):064x}",
                    uploaded_by=admin,
                )
            )
            for tag in doc_tags:
                through.append(Document.tags.through(document_id=doc.pk, tag_id=tag.pk))
        DocumentVersion.objects.bulk_create(versions, batch_size=1000)
        Document.tags.through.objects.bulk_create(through, batch_size=2000)

        # Raporlar için sentetik işlem kayıtları: belge başına ortalama LOGS_PER_DOC erişim,
        # son 1 yıla ve günün saatlerine yayılmış. (bulk_create, kayıtların değiştirilemezlik
        # kontrolünü atlamaz; yalnızca yeni kayıt ekler.)
        actions = [AuditLog.Action.DOC_VIEW, AuditLog.Action.DOC_VIEW, AuditLog.Action.DOC_PREVIEW, AuditLog.Action.DOC_DOWNLOAD]
        users = [admin, staff, other]
        logs = []
        for doc in documents:
            for _ in range(random.randint(0, LOGS_PER_DOC * 2)):
                user = random.choice(users)
                logs.append(
                    AuditLog(
                        user=user,
                        username=user.username,
                        action=random.choice(actions),
                        object_type="document",
                        object_id=str(doc.pk),
                        object_repr=f"{PREFIX} {doc.pk}",
                        created_at=now - timedelta(days=random.randint(0, 365), minutes=random.randint(0, 1439)),
                    )
                )
        AuditLog.objects.bulk_create(logs, batch_size=2000)

        return {
            "log_count": len(logs),
            "admin": admin, "staff": staff, "other": other, "root": root, "tags": tags,
            "shared_file": shared, "departments": [dept_a, dept_b], "count": len(documents),
        }

    # --- Senaryolar -------------------------------------------------------------
    def measure(self, func, repeat):
        func()  # ısınma (önbellek / bağlantı)
        samples = []
        for _ in range(repeat):
            t0 = time.perf_counter()
            func()
            samples.append((time.perf_counter() - t0) * 1000)
        return {
            "ortalama_ms": round(statistics.mean(samples), 2),
            "medyan_ms": round(statistics.median(samples), 2),
            "p95_ms": round(percentile(samples, 95), 2),
            "min_ms": round(min(samples), 2),
            "max_ms": round(max(samples), 2),
        }

    def query_page(self, user, params):
        base = visible_documents(user).filter(document_no__startswith=f"{PREFIX}-")
        form = DocumentFilterForm(params)
        qs = views.with_list_annotations(apply_filters(base, form, user))
        total = qs.count()
        rows = list(qs[: settings.DYS_PAGE_SIZE])
        return total, rows

    def http_list(self, user, params):
        request = RequestFactory().get("/belgeler/", params)
        request.user = user
        response = views.document_list(request)
        assert response.status_code == 200
        return len(response.content)

    def http_reports(self, user, params):
        request = RequestFactory().get("/raporlar/", params)
        request.user = user
        response = analytics_views.reports(request)
        assert response.status_code == 200
        return len(response.content)

    def run_scenarios(self, ctx, repeat):
        admin, staff, root, tag = ctx["admin"], ctx["staff"], ctx["root"], ctx["tags"][0]
        last_year = (timezone.localdate() - timedelta(days=365)).isoformat()
        scenarios = [
            ("Liste – ilk sayfa (sistem yöneticisi, yetki filtresi yok)", lambda: self.query_page(admin, {})),
            ("Liste – ilk sayfa (personel, rol/birim/gizlilik filtresi)", lambda: self.query_page(staff, {})),
            ("Arama – tek kelime (\"sözleşme\")", lambda: self.query_page(staff, {"q": "sözleşme"})),
            ("Arama – iki kelime (\"rapor bütçe\")", lambda: self.query_page(staff, {"q": "rapor bütçe"})),
            ("Arama – belge no ile", lambda: self.query_page(staff, {"q": f"{PREFIX}-0000123"})),
            ("Filtre – kategori (alt kategoriler dahil)", lambda: self.query_page(staff, {"category": root.pk})),
            ("Filtre – etiket", lambda: self.query_page(staff, {"tag": tag.pk})),
            (
                "Filtre – kategori + dosya türü + son 1 yıl",
                lambda: self.query_page(staff, {"category": root.pk, "file_type": "pdf", "date_from": last_year}),
            ),
            ("Tam HTML sayfası – belge listesi (personel)", lambda: self.http_list(staff, {})),
            ("Tam HTML sayfası – arama sonucu (personel)", lambda: self.http_list(staff, {"q": "fatura"})),
            ("Rapor hesaplama – tüm kurum, son 90 gün (sistem yöneticisi)", lambda: build_report(admin, days=90)),
            ("Tam HTML sayfası – raporlar, son 1 yıl (sistem yöneticisi)", lambda: self.http_reports(admin, {"days": 365})),
        ]
        results = []
        for name, func in scenarios:
            stats = self.measure(func, repeat)
            stats["senaryo"] = name
            results.append(stats)
            self.stdout.write(f"  {name}: ort {stats['ortalama_ms']} ms, p95 {stats['p95_ms']} ms")
        return results

    # --- Temizlik ve rapor --------------------------------------------------------
    def cleanup(self, ctx):
        with transaction.atomic():
            # Yalnızca bu komutun ürettiği sentetik kayıtlar silinir (QuerySet.delete, model düzeyindeki
            # silme engelini çağırmaz). Gerçek işlem kayıtlarına dokunulmaz.
            AuditLog.objects.filter(object_type="document", object_repr__startswith=f"{PREFIX} ",
                                    username__in=["bench_admin", "bench_staff", "bench_other"]).delete()
            Document.objects.filter(document_no__startswith=f"{PREFIX}-").delete()
            Category.objects.filter(parent=ctx["root"]).delete()
            ctx["root"].delete()
            Tag.objects.filter(name__startswith=f"{PREFIX.lower()}-").delete()
            User.objects.filter(username__in=["bench_admin", "bench_staff", "bench_other"]).delete()
            Department.objects.filter(code__in=[f"{PREFIX}A", f"{PREFIX}B"]).delete()
        storage = DocumentVersion._meta.get_field("file").storage
        if storage.exists(ctx["shared_file"]):
            storage.delete(ctx["shared_file"])

    def write_report(self, results, opts, setup_seconds):
        out_dir = Path(opts["output_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        env = {
            "tarih": timezone.localtime().strftime("%d.%m.%Y %H:%M"),
            "belge_sayisi": opts["docs"],
            "islem_kaydi_sayisi": self.log_count,
            "tekrar": opts["repeat"],
            "veri_hazirlama_sn": round(setup_seconds, 1),
            "python": platform.python_version(),
            "django": django.get_version(),
            "veritabani": connection.vendor,
            "isletim_sistemi": platform.platform(),
            "islemci": platform.processor() or platform.machine(),
        }
        (out_dir / f"benchmark_{stamp}.json").write_text(
            json.dumps({"ortam": env, "sonuclar": results}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        lines = [
            "# DYS performans ölçümü",
            "",
            *[f"- **{k}**: {v}" for k, v in env.items()],
            "",
            "| Senaryo | Ortalama (ms) | Medyan (ms) | p95 (ms) | Min (ms) | Maks (ms) |",
            "|---|---:|---:|---:|---:|---:|",
            *[
                f"| {r['senaryo']} | {r['ortalama_ms']} | {r['medyan_ms']} | {r['p95_ms']} | {r['min_ms']} | {r['max_ms']} |"
                for r in results
            ],
            "",
        ]
        md_path = out_dir / f"benchmark_{stamp}.md"
        md_path.write_text("\n".join(lines), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Rapor yazıldı: {md_path}"))
