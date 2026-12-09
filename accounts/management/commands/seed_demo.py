"""Demo verisi: birimler, her rolden kullanıcı, kategori ağacı ve (isteğe bağlı) örnek belgeler.
Komut tekrar çalıştırılabilir (idempotent): mevcut kayıtları çoğaltmaz, şifreleri değiştirmez.

    python manage.py seed_demo [--with-documents] [--password SIFRE]
"""
import os

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Department, User
from documents import services
from documents.models import Category, Document, Tag
from documents.sample_files import make_simple_pdf, make_text

DEPARTMENTS = [
    ("BIM", "Bilgi İşlem"),
    ("IK", "İnsan Kaynakları"),
    ("MUH", "Muhasebe ve Finans"),
]

USERS = [
    # kullanıcı adı, ad, soyad, rol, birim kodu, unvan
    ("yonetici", "Sistem", "Yöneticisi", User.Role.ADMIN, "BIM", "Bilgi İşlem Sorumlusu"),
    ("ik.mudur", "Ayşe", "Demir", User.Role.MANAGER, "IK", "İK Müdürü"),
    ("ik.personel", "Mehmet", "Kaya", User.Role.STAFF, "IK", "İK Uzmanı"),
    ("muhasebe.mudur", "Fatma", "Şahin", User.Role.MANAGER, "MUH", "Mali İşler Müdürü"),
    ("muhasebe.personel", "Ali", "Yıldız", User.Role.STAFF, "MUH", "Muhasebe Uzmanı"),
    ("okuyucu", "Zeynep", "Arslan", User.Role.VIEWER, "IK", "Stajyer"),
]

CATEGORIES = [
    # ad, üst kategori, saklama süresi (yıl), açıklama, birim kodu (None = kurum geneli)
    ("İdari Belgeler", None, None, "Kurum geneli idari yazışmalar", None),
    ("Yönetmelikler", "İdari Belgeler", None, "Kurum içi yönetmelik ve yönergeler", None),
    ("Genelgeler", "İdari Belgeler", 5, "", None),
    ("İnsan Kaynakları", None, None, "", "IK"),
    ("Personel Özlük Dosyaları", "İnsan Kaynakları", 10, "", "IK"),
    ("İzin Formları", "İnsan Kaynakları", 2, "", "IK"),
    ("Mali İşler", None, None, "", "MUH"),
    ("Faturalar", "Mali İşler", 10, "Vergi mevzuatı gereği saklanır", "MUH"),
    ("Sözleşmeler", "Mali İşler", 10, "", "MUH"),
    ("Teknik Dokümanlar", None, None, "Kullanım kılavuzları, teknik şartnameler", None),
]

DOCUMENTS = [
    # başlık, kategori, sahibi, gizlilik, etiketler, dosya adı, içerik satırları
    (
        "Bilgi Güvenliği Politikası",
        "Yönetmelikler",
        "yonetici",
        Document.Confidentiality.PUBLIC,
        ["politika", "güvenlik"],
        "bilgi_guvenligi_politikasi.pdf",
        ["Bilgi Güvenliği Politikası", "Sürüm 1.0", "Tüm personel için geçerlidir."],
    ),
    (
        "2026 Yıllık İzin Planı",
        "İzin Formları",
        "ik.personel",
        Document.Confidentiality.INTERNAL,
        ["izin", "2026"],
        "yillik_izin_plani_2026.txt",
        ["2026 yılı yıllık izin planı", "Ocak: 3 personel", "Şubat: 2 personel"],
    ),
    (
        "Personel Performans Değerlendirmesi",
        "Personel Özlük Dosyaları",
        "ik.mudur",
        Document.Confidentiality.CONFIDENTIAL,
        ["performans", "gizli"],
        "performans_degerlendirme.pdf",
        ["Personel Performans Değerlendirmesi", "Gizlidir - yalnızca İK yöneticisi"],
    ),
    (
        "Ofis Malzemeleri Faturası - Ocak",
        "Faturalar",
        "muhasebe.personel",
        Document.Confidentiality.INTERNAL,
        ["fatura", "tedarikçi"],
        "fatura_ocak.pdf",
        ["Fatura No: 2026-0001", "Tutar: 12.500 TL"],
    ),
    (
        "Temizlik Hizmeti Sözleşmesi",
        "Sözleşmeler",
        "muhasebe.mudur",
        Document.Confidentiality.INTERNAL,
        ["sözleşme", "tedarikçi"],
        "temizlik_sozlesmesi.pdf",
        ["Hizmet Sözleşmesi", "Süre: 12 ay"],
    ),
    (
        "DYS Kullanım Kılavuzu",
        "Teknik Dokümanlar",
        "yonetici",
        Document.Confidentiality.PUBLIC,
        ["kılavuz", "dys"],
        "dys_kullanim_kilavuzu.txt",
        ["DYS Kullanım Kılavuzu", "1. Giriş yapın", "2. Belge yükle düğmesine basın", "3. Kategori seçin"],
    ),
]


class Command(BaseCommand):
    help = "Demo birim, kullanıcı, kategori ve örnek belgeleri oluşturur."

    def add_arguments(self, parser):
        parser.add_argument("--with-documents", action="store_true", help="Örnek belgeleri de yükle")
        parser.add_argument("--password", default=os.environ.get("DYS_DEMO_PASSWORD", "Demo.Sifre.2026"))

    @transaction.atomic
    def handle(self, *args, **options):
        departments = {}
        for code, name in DEPARTMENTS:
            departments[code], _ = Department.objects.get_or_create(code=code, defaults={"name": name})

        users = {}
        created_users = 0
        for username, first, last, role, dept_code, title in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "role": role,
                    "department": departments[dept_code],
                    "title": title,
                    "email": f"{username}@ornek-kurum.local",
                },
            )
            if created:
                user.set_password(options["password"])
                user.save()
                created_users += 1
            users[username] = user

        categories = {}
        for name, parent_name, retention, description, dept_code in CATEGORIES:
            parent = categories.get(parent_name)
            department = departments[dept_code] if dept_code else None
            category, _ = Category.objects.get_or_create(
                name=name,
                parent=parent,
                defaults={"retention_years": retention, "description": description, "department": department},
            )
            # Birim alanı eklenmeden önce oluşturulmuş demo kategorilerini de birimlerine bağla.
            if department and category.department_id is None:
                category.department = department
                category.save(update_fields=["department"])
            categories[name] = category

        created_docs = 0
        if options["with_documents"]:
            for title, cat_name, owner_name, conf, tags, filename, lines in DOCUMENTS:
                owner = users[owner_name]
                if Document.objects.filter(title=title, owner=owner).exists():
                    continue
                content = make_simple_pdf(lines) if filename.endswith(".pdf") else make_text(lines)
                document = Document.objects.create(
                    title=title,
                    description=f"Demo amaçlı örnek belge: {title}",
                    category=categories[cat_name],
                    owner=owner,
                    department=owner.department,
                    confidentiality=conf,
                )
                document.tags.set([Tag.objects.get_or_create(name=t)[0] for t in tags])
                services.add_version(document, owner, SimpleUploadedFile(filename, content), note="İlk sürüm")
                created_docs += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo verisi hazır: {len(departments)} birim, {created_users} yeni kullanıcı, "
                f"{len(categories)} kategori, {created_docs} yeni belge."
            )
        )
        if created_users:
            self.stdout.write("Demo kullanıcı şifresi: DYS_DEMO_PASSWORD ortam değişkenindeki değer.")
