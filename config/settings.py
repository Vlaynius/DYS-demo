"""
DYS - Web Tabanlı Doküman Yönetim Sistemi
Django ayarları. Ortama özgü değerler proje klasöründeki .env dosyasından
veya ortam değişkenlerinden okunur (bkz. .env.example). Böylece aynı kod
geliştirme, test ve sunucu ortamında değişiklik yapılmadan çalışır.
"""
import os
import sys
from pathlib import Path

from django.contrib.messages import constants as message_constants

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path):
    """Basit .env okuyucu (ek kütüphane gerektirmez). Zaten tanımlı ortam
    değişkenlerinin üzerine yazmaz."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "evet"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# --- Temel güvenlik ---------------------------------------------------------
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "gelistirme-icin-guvensiz-anahtar-degistirin")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"

# --- Uygulamalar --------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Proje modülleri
    "core",
    "accounts",
    "documents",
    "audit",
    "analytics",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.dys",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Veritabanı ---------------------------------------------------------------
# Varsayılan: SQLite (tek dosya, kurulum gerektirmez).
# POSTGRES_DB tanımlanırsa kod değişikliği olmadan PostgreSQL kullanılır.
if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "dys"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "db"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": Path(os.environ.get("DYS_DB_PATH", BASE_DIR / "data" / "dys.sqlite3")),
            "OPTIONS": {
                # Eşzamanlı kullanımda "database is locked" hatalarını önlemek için:
                # - WAL günlük kipi: okuyucular yazanı, yazan okuyucuları beklemez.
                # - IMMEDIATE işlem: yazma kilidi işlemin başında alınır (kilit yükseltme çakışması olmaz).
                # - timeout: kilit meşgulse 20 sn'ye kadar bekle.
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;",
            },
        }
    }
    # SQLite veritabanı dosyasının klasörü yoksa oluştur.
    DATABASES["default"]["NAME"].parent.mkdir(parents=True, exist_ok=True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Kimlik doğrulama ---------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "documents:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

if TESTING:
    # Testleri hızlandırmak için zayıf ama hızlı özetleme algoritması (yalnızca test).
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

SESSION_COOKIE_AGE = 8 * 60 * 60  # 8 saat (bir mesai günü)
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# --- Yerelleştirme ------------------------------------------------------------
LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

# --- Statik ve yüklenen dosyalar ----------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# Yüklenen belgeler web sunucusu tarafından doğrudan YAYINLANMAZ;
# yalnızca yetki kontrolü yapan indirme görünümü üzerinden sunulur.
MEDIA_ROOT = Path(os.environ.get("DYS_MEDIA_ROOT", BASE_DIR / "data" / "belgeler"))
DYS_BACKUP_DIR = Path(os.environ.get("DYS_BACKUP_DIR", BASE_DIR / "yedekler"))
MEDIA_URL = "/media-yayinlanmaz/"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Manifest kullanılmayan sürüm: collectstatic çalıştırılmadan da testler çalışır.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

FILE_UPLOAD_PERMISSIONS = 0o640

MESSAGE_TAGS = {message_constants.ERROR: "danger"}

# --- DYS uygulama ayarları ----------------------------------------------------
DYS_APP_NAME = os.environ.get("DYS_APP_NAME", "DYS - Doküman Yönetim Sistemi")
DYS_MAX_UPLOAD_MB = float(os.environ.get("DYS_MAX_UPLOAD_MB", "25"))
DYS_ALLOWED_EXTENSIONS = env_list(
    "DYS_ALLOWED_EXTENSIONS",
    "pdf,doc,docx,xls,xlsx,ppt,pptx,odt,ods,odp,txt,csv,png,jpg,jpeg,gif,tif,tiff",
)
DYS_LOCKOUT_THRESHOLD = int(os.environ.get("DYS_LOCKOUT_THRESHOLD", "5"))
DYS_LOCKOUT_MINUTES = int(os.environ.get("DYS_LOCKOUT_MINUTES", "15"))
DYS_PAGE_SIZE = int(os.environ.get("DYS_PAGE_SIZE", "20"))

DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

# --- Günlükleme ---------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO")},
    "loggers": {
        # Testlerde bilinçli olarak üretilen 403/404 yanıtlarının çıktıyı kirletmemesi için ERROR.
        "django.request": {"handlers": ["console"], "level": "ERROR" if TESTING else "WARNING", "propagate": False},
    },
}
