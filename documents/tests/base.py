import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from accounts.models import Department, User
from documents import services
from documents.models import Category, Document
from documents.sample_files import make_simple_pdf

PDF_BYTES = make_simple_pdf(["Test belgesi"])


def make_user(username, role, department=None, **extra):
    user = User.objects.create_user(username=username, password="Test.Sifre.123", role=role, department=department, **extra)
    return user


def pdf_file(name="belge.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


class DYSTestCase(TestCase):
    """Her test sınıfı yüklenen dosyalar için geçici, izole bir klasör kullanır."""

    @classmethod
    def setUpClass(cls):
        cls._media_dir = tempfile.mkdtemp(prefix="dys_test_media_")
        cls._media_override = override_settings(MEDIA_ROOT=cls._media_dir)
        cls._media_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._media_override.disable()
        shutil.rmtree(cls._media_dir, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.dept_ik = Department.objects.create(name="İnsan Kaynakları", code="IK")
        cls.dept_muh = Department.objects.create(name="Muhasebe", code="MUH")
        cls.admin = make_user("admin1", User.Role.ADMIN, cls.dept_ik)
        cls.ik_manager = make_user("ik_mudur", User.Role.MANAGER, cls.dept_ik)
        cls.ik_staff = make_user("ik_personel", User.Role.STAFF, cls.dept_ik)
        cls.ik_staff2 = make_user("ik_personel2", User.Role.STAFF, cls.dept_ik)
        cls.ik_viewer = make_user("ik_okuyucu", User.Role.VIEWER, cls.dept_ik)
        cls.muh_staff = make_user("muh_personel", User.Role.STAFF, cls.dept_muh)
        cls.muh_manager = make_user("muh_mudur", User.Role.MANAGER, cls.dept_muh)
        cls.category = Category.objects.create(name="Genel", retention_years=10)
        cls.subcategory = Category.objects.create(name="Alt Kategori", parent=cls.category)

    def make_document(
        self,
        owner,
        confidentiality=Document.Confidentiality.INTERNAL,
        title="Test belgesi",
        category=None,
        filename="belge.pdf",
        content=PDF_BYTES,
        description="",
        status=Document.Status.ACTIVE,
    ):
        document = Document.objects.create(
            title=title,
            description=description,
            category=category or self.category,
            owner=owner,
            department=owner.department,
            confidentiality=confidentiality,
        )
        services.add_version(document, owner, SimpleUploadedFile(filename, content))
        if status != Document.Status.ACTIVE:
            Document.objects.filter(pk=document.pk).update(status=status)
            document.refresh_from_db()
        return document

    def login(self, user):
        self.client.force_login(user)
