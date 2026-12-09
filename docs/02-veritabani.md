# 2. Veri Tabanı Yapısı

Veritabanı SQLite 3 üzerinde (`data\dys.sqlite3` dosyası), Django ORM modellerinden üretilen
şema ile oluşturulur (migration dosyaları: `accounts/migrations`, `documents/migrations`,
`audit/migrations`). Aynı şema, ayar değişikliğiyle PostgreSQL üzerinde de oluşturulabilir.
Tasarım üçüncü normal forma (3NF) uygundur: her bilgi tek bir tabloda tutulur, tekrarlayan
gruplar (etiketler, sürümler) ayrı tablolara ayrılmıştır. Tek bilinçli istisna, aramayı
hızlandırmak için tutulan türetilmiş `search_text` alanıdır (bkz. 2.3/7).

SQLite bağlantı ayarları: `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`,
işlemler `IMMEDIATE` kipinde, kilit bekleme süresi 20 sn.

> Aşağıdaki tablolarda tipler mantıksal tip olarak verilmiştir. SQLite'ta `timestamptz`
> değerleri `datetime` (ISO metin, UTC), `jsonb` değerleri JSON metni, `inet` değerleri
> `char(39)` olarak saklanır; PostgreSQL'de doğrudan bu tiplerle oluşturulur.

## 2.1 Varlık–İlişki (ER) diyagramı

```mermaid
erDiagram
    DEPARTMENT ||--o{ USER : "çalışır"
    DEPARTMENT ||--o{ DOCUMENT : "sahiplenir"
    DEPARTMENT |o--o{ CATEGORY : "kullanır"
    USER ||--o{ DOCUMENT : "sahibidir"
    USER ||--o{ DOCUMENT_VERSION : "yükler"
    USER |o--o{ AUDIT_LOG : "gerçekleştirir"
    CATEGORY ||--o{ CATEGORY : "üst kategorisidir"
    CATEGORY ||--o{ DOCUMENT : "sınıflandırır"
    DOCUMENT ||--|{ DOCUMENT_VERSION : "sürümleri"
    DOCUMENT }o--o{ TAG : "etiketlenir"

    DEPARTMENT {
        bigint id PK
        varchar name UK
        varchar code UK
        boolean is_active
        timestamptz created_at
    }
    USER {
        bigint id PK
        varchar username UK
        varchar password "PBKDF2 özeti"
        varchar first_name
        varchar last_name
        varchar email
        varchar role "ADMIN|MANAGER|STAFF|VIEWER"
        bigint department_id FK
        varchar title
        boolean is_active
        timestamptz last_login
    }
    CATEGORY {
        bigint id PK
        varchar name
        bigint parent_id FK "kendine başvuru"
        bigint department_id FK "NULL = kurum geneli"
        text description
        smallint retention_years "saklama süresi"
        boolean is_active
    }
    TAG {
        bigint id PK
        varchar name UK
    }
    DOCUMENT {
        bigint id PK
        varchar document_no UK "DYS-YYYY-NNNNNN"
        varchar title
        text description
        bigint category_id FK
        bigint owner_id FK
        bigint department_id FK
        varchar confidentiality "PUBLIC|INTERNAL|CONFIDENTIAL"
        varchar status "ACTIVE|ARCHIVED|TRASHED"
        timestamptz created_at
        timestamptz updated_at
        timestamptz archived_at
        bigint archived_by_id FK
        date retention_until
        timestamptz trashed_at
        text search_text "normalleştirilmiş arama metni"
    }
    DOCUMENT_VERSION {
        bigint id PK
        bigint document_id FK
        int version_no
        varchar file "UUID ile saklama yolu"
        varchar original_name
        varchar extension
        varchar mime_type
        bigint file_size
        char checksum_sha256
        varchar note
        bigint uploaded_by_id FK
        timestamptz uploaded_at
    }
    AUDIT_LOG {
        bigint id PK
        bigint user_id FK "NULL olabilir"
        varchar username "kullanıcı silinse de korunur"
        varchar action
        varchar object_type
        varchar object_id
        varchar object_repr
        jsonb details
        inet ip_address
        varchar user_agent
        timestamptz created_at
    }
```

> Not: `DOCUMENT }o--o{ TAG` çoktan-çoğa ilişkisi fiziksel olarak `documents_document_tags`
> ara tablosu (document_id, tag_id) ile gerçekleştirilir.

## 2.2 Tablolar

Fiziksel tablo adları Django kuralına göre `<uygulama>_<model>` biçimindedir.

### accounts_department – Birimler
| Alan | Tip | Kısıt | Açıklama |
|---|---|---|---|
| id | bigint | PK | |
| name | varchar(150) | UNIQUE, NOT NULL | Birim adı |
| code | varchar(20) | UNIQUE, NOT NULL | Kısa kod (IK, MUH) |
| is_active | boolean | NOT NULL | Pasif birim yeni kullanıcıya atanamaz |
| created_at | timestamptz | NOT NULL | |

### accounts_user – Kullanıcılar
Django `AbstractUser` alanlarına (username, password, first_name, last_name, email, is_active,
is_staff, is_superuser, last_login, date_joined) ek olarak:

| Alan | Tip | Kısıt | Açıklama |
|---|---|---|---|
| role | varchar(10) | NOT NULL, varsayılan STAFF | ADMIN, MANAGER, STAFF, VIEWER |
| department_id | bigint | FK → accounts_department, ON DELETE SET NULL | Kullanıcının birimi |
| title | varchar(100) | | Unvan |

Şifreler açık metin olarak değil, PBKDF2-SHA256 (Django varsayılanı, 1.000.000+ iterasyon) özeti olarak saklanır.

### documents_category – Kategoriler (hiyerarşik)
| Alan | Tip | Kısıt | Açıklama |
|---|---|---|---|
| id | bigint | PK | |
| name | varchar(150) | NOT NULL | |
| parent_id | bigint | FK → documents_category, ON DELETE PROTECT | Üst kategori (kök için NULL) |
| department_id | bigint | FK → accounts_department, ON DELETE PROTECT, NULL olabilir | Kategorinin ait olduğu birim. NULL ise kurum geneli (ortak) kategori. Birime bağlı kategoriyi yalnızca o birim (ve sistem yöneticisi) görür ve kullanır. Alt kategori, birime bağlı üst kategorisinin birimini taşır |
| description | text | | |
| retention_years | smallint | NULL olabilir | Arşivde asgari saklama süresi |
| is_active | boolean | | Pasif kategoriye yeni belge yüklenemez |
| created_at | timestamptz | | |

Kısıt: `UNIQUE(parent_id, name)` – aynı üst kategori altında aynı ad kullanılamaz.

### documents_tag – Etiketler
| Alan | Tip | Kısıt |
|---|---|---|
| id | bigint | PK |
| name | varchar(50) | UNIQUE |

### documents_document – Belgeler (üst veri)
| Alan | Tip | Kısıt | Açıklama |
|---|---|---|---|
| id | bigint | PK | |
| document_no | varchar(30) | UNIQUE, NULL olabilir | Okunabilir belge numarası, örn. DYS-2026-000042 |
| title | varchar(255) | NOT NULL | |
| description | text | | |
| category_id | bigint | FK → category, PROTECT | Belgesi olan kategori silinemez |
| owner_id | bigint | FK → user, PROTECT | Belgesi olan kullanıcı silinemez (pasifleştirilir) |
| department_id | bigint | FK → department, SET NULL | Erişim kuralı için belgenin birimi |
| confidentiality | varchar(12) | NOT NULL | PUBLIC, INTERNAL, CONFIDENTIAL |
| status | varchar(10) | NOT NULL | ACTIVE, ARCHIVED, TRASHED |
| created_at / updated_at | timestamptz | | |
| archived_at, archived_by_id, retention_until | | NULL olabilir | Arşiv bilgileri |
| trashed_at | timestamptz | NULL olabilir | Çöp kutusuna taşınma zamanı |
| search_text | text | | Belge no + başlık + açıklama + etiketler + dosya adlarının Türkçe kurallarla küçük harfe çevrilmiş ve sadeleştirilmiş hâli (ş→s, ı→i ...). Sinyallerle otomatik güncellenir |

İndeksler: `(status, confidentiality)`, `(department_id, status)`, `(created_at)` – liste ve yetki filtresi sorgularını hızlandırır.

### documents_documentversion – Belge sürümleri (dosyalar)
| Alan | Tip | Kısıt | Açıklama |
|---|---|---|---|
| id | bigint | PK | |
| document_id | bigint | FK → document, CASCADE | |
| version_no | int | NOT NULL | 1, 2, 3 ... |
| file | varchar(255) | | Disk üzerindeki yol: `documents/YYYY/MM/<uuid>.<uzantı>` |
| original_name | varchar(255) | | Kullanıcının yüklediği dosya adı |
| extension | varchar(10) | | pdf, docx ... |
| mime_type | varchar(100) | | application/pdf ... |
| file_size | bigint | | Bayt |
| checksum_sha256 | char(64) | INDEX | Bütünlük doğrulama ve mükerrer dosya tespiti |
| note | varchar(255) | | Sürüm notu |
| uploaded_by_id | bigint | FK → user, PROTECT | |
| uploaded_at | timestamptz | | |

Kısıt: `UNIQUE(document_id, version_no)` – aynı belgede aynı sürüm numarası iki kez oluşamaz.

### audit_auditlog – İşlem kayıtları
| Alan | Tip | Açıklama |
|---|---|---|
| id | bigint PK | |
| user_id | bigint FK → user, SET NULL | Kullanıcı silinirse NULL olur |
| username | varchar(150) | Kayıt anındaki kullanıcı adı (kalıcı) |
| action | varchar(30) | LOGIN, LOGIN_FAILED, DOC_CREATE, DOC_VIEW, DOC_DOWNLOAD, DOC_ARCHIVE, ACCESS_DENIED ... (24 tür) |
| object_type / object_id / object_repr | varchar | İşlemin yapıldığı nesne (polimorfik başvuru) |
| details | jsonb | Dosya özeti, sürüm no, yetkisiz erişim nedeni vb. Güncellemelerde eski/yeni değerler: `{"changed": ["Başlık"], "changes": {"Başlık": {"eski": "Taslak", "yeni": "Nihai"}}}` |
| ip_address | inet | İstemci IP |
| user_agent | varchar(255) | Tarayıcı bilgisi |
| created_at | timestamptz, INDEX | |

İndeksler: `(action, created_at)`, `(object_type, object_id)`, `(username, created_at)`.
Kayıtlar uygulama katmanında değiştirilemez ve silinemez (model `save`/`delete` engeli, yönetim panelinde salt okunur).

## 2.3 Tasarım kararları

1. **Üst veri ile dosyanın ayrılması:** Belge (Document) ile dosya (DocumentVersion) ayrı tablolardadır. Böylece sürüm kontrolü yapılır, eski sürümler kaybolmaz; belgenin başlık/kategori bilgisi sürümden bağımsız değiştirilebilir.
2. **Dosyaların veritabanında değil diskte saklanması:** Veritabanında yalnızca dosya yolu ve özet tutulur. Veritabanı küçük kalır, yedekleme hızlıdır; dosyalar ayrı birimde (volume) saklanır.
3. **Mantıksal silme (soft delete):** Silinen belge önce `TRASHED` durumuna alınır; yalnızca sistem yöneticisi kalıcı siler. Yanlışlıkla silmeye karşı koruma sağlar.
4. **PROTECT ilişkileri:** Belgesi olan kategori veya kullanıcı silinemez; bu sayede yetim (sahipsiz) kayıt oluşmaz. Kullanıcılar silinmek yerine pasifleştirilir.
5. **Polimorfik işlem kaydı:** `object_type + object_id` alanları ile tek tablo tüm nesne türlerinin işlemlerini tutar. Belge kalıcı silinse bile kaydı korunur.
6. **Saklama süresi:** Kategori düzeyinde tanımlanır, arşivleme anında belgeye `retention_until` olarak yazılır (sonradan kategori değişse de belge için verilen taahhüt korunur).
7. **Kontrollü denormalizasyon (search_text):** Arama; başlık, açıklama, etiket ve dosya adı tablolarına yayılmıştır. Her aramada bu tabloları birleştirmek ve Türkçe büyük/küçük harf dönüşümünü veritabanına yaptırmak (SQLite bunu yalnızca İngilizce harflerde yapabilir) yerine, bu bilgiler normalleştirilmiş tek bir sütunda tutulur. Tutarlılık, belge/etiket/sürüm her değiştiğinde çalışan Django sinyalleriyle (`documents/signals.py`) sağlanır; mevcut kayıtlar `0002_document_search_text` migration'ı ile doldurulur.
