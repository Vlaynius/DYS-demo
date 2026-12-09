# 3. Sistem Mimarisi

## 3.1 Genel bakış

Sistem, **üç katmanlı web mimarisi** üzerine kurulmuş, Django'nun **MVT (Model–View–Template)**
desenini kullanan bir **modüler monolit** uygulamasıdır. Her işlevsel alan ayrı bir Django
uygulaması (modül) olarak geliştirilmiştir.

```mermaid
flowchart TB
    subgraph Istemci["Sunum katmanı (istemci)"]
        B[Web tarayıcısı<br/>HTML + Bootstrap 5]
    end

    subgraph Sunucu["Uygulama katmanı (Windows sunucu bilgisayarı)"]
        G[Waitress WSGI sunucusu<br/>8 iş parçacığı]
        MW[Ara katmanlar<br/>Güvenlik · WhiteNoise · Oturum · CSRF · Kimlik · Clickjacking]
        subgraph Moduller["Django modülleri"]
            ACC[accounts<br/>Kullanıcı · Rol · Birim]
            DOC[documents<br/>Belge · Sürüm · Kategori · Arama · Arşiv]
            AUD[audit<br/>İşlem kayıtları · Kapsam]
            ANA[analytics<br/>Yönetim raporları]
            CORE[core<br/>Ortak bileşenler · Yedekleme]
        end
        PERM[[permissions.py<br/>Merkezi yetki kuralları]]
        SVC[[services.py<br/>İş kuralları · Dosya doğrulama]]
        SIG[[signals.py + text.py<br/>Türkçe arama dizini]]
    end

    subgraph Veri["Veri katmanı (data\ klasörü)"]
        DB[(SQLite<br/>dys.sqlite3 · WAL)]
        FS[(Dosya deposu<br/>data\belgeler)]
    end

    B -- HTTP --> G --> MW --> Moduller
    DOC --> PERM
    DOC --> SVC
    DOC --> SIG
    ACC --> AUD
    DOC --> AUD
    ANA -. okur .-> AUD
    ANA -. okur .-> DOC
    Moduller -- Django ORM --> DB
    SVC -- FileSystemStorage --> FS
```

| Katman | Bileşenler | Sorumluluk |
|---|---|---|
| Sunum | Django şablonları, Bootstrap 5 | Ekranlar, formlar; mobil uyumlu arayüz |
| Uygulama | View (denetleyici), Form, Service, Permission, Signal | İstek işleme, doğrulama, iş kuralları, yetki, arama dizini |
| Veri | Model (ORM), SQLite, dosya deposu | Kalıcı veri, bütünlük kısıtları |

## 3.2 Modül içi katmanlar (documents modülü örneği)

| Dosya | Görev |
|---|---|
| `models.py` | Veri modeli (tablolar, kısıtlar, indeksler) |
| `permissions.py` | **Tek merkezden** görünürlük ve işlem yetkileri |
| `services.py` | İş kuralları: dosya doğrulama, sürüm ekleme, arşivleme, silme |
| `filters.py` | Arama ve filtreleme sorguları |
| `text.py` | Türkçe metin normalleştirme |
| `signals.py` | Belge/etiket/sürüm değiştiğinde arama metnini güncelleme |
| `forms.py` | Girdi doğrulama (sunucu tarafı) |
| `views.py` | HTTP isteğini alır, yetkiyi kontrol eder, servisi çağırır, şablonu döndürür |
| `templates/` | HTML arayüz |
| `tests/` | Otomatik testler |

View katmanı ince tutulmuş, iş kuralları `services.py` içine alınmıştır. Böylece aynı
kurallar hem web arayüzünden hem de yönetim komutlarından (`seed_demo`, `benchmark`)
kullanılabilir ve bağımsız test edilebilir.

## 3.3 Dağıtım (deployment) mimarisi

```mermaid
flowchart LR
    U1[Kurum içi kullanıcılar<br/>tarayıcı] -->|http://sunucu-ip:8000| W
    U2[Sunucu bilgisayarındaki kullanıcı] -->|http://localhost:8000| W
    subgraph Host["Windows bilgisayar (sunucu)"]
        W["Waitress + Django<br/>(.venv sanal ortamı)<br/>calistir.bat"]
        DB[("data\dys.sqlite3")]
        FS[("data\belgeler\")]
        Y[/"yedekler\ (yedekle.bat)"/]
        R[/"reports\ (test.bat)"/]
        E[".env ayar dosyası"]
    end
    W --> DB
    W --> FS
    W -.okur.-> E
    DB -.çevrimiçi yedek.-> Y
    FS -.zip.-> Y
```

| Bileşen | Açıklama |
|---|---|
| `kur.bat` | Python'u kontrol eder, sanal ortam oluşturur, paketleri kurar, rastgele gizli anahtar ve bilgisayarın IP adresleriyle `.env` üretir, veritabanını oluşturur, yönetici hesabını açar (`-Demo` ile örnek veri yükler) |
| `calistir.bat` | Waitress sunucusunu 0.0.0.0:8000'de başlatır; yerel ve ağ adreslerini ekrana yazar |
| `test.bat` | Tüm otomatik testleri çalıştırır, `reports\` altına rapor üretir |
| `yedekle.bat` | Veritabanının tutarlı kopyasını ve belgelerin zip arşivini `yedekler\` altına alır (son 10 yedek tutulur) |
| `.env` | Gizli anahtar, izinli adresler, port, yükleme sınırı vb. Kod içinde gizli bilgi bulunmaz |

Kurum genelinde kullanım için isteğe bağlı alternatif: veritabanı olarak PostgreSQL
(bkz. docs/01 – 1.4). Arayüz kütüphaneleri (Bootstrap, Bootstrap Icons) `static\vendor\` altında
projeyle birlikte gelir; sistem çalışırken dış ağa hiçbir istek yapmaz.

## 3.4 İstek akışı: belge yükleme

```mermaid
sequenceDiagram
    actor K as Kullanıcı
    participant V as documents.views
    participant F as DocumentCreateForm
    participant S as services
    participant DB as SQLite
    participant FS as Dosya deposu
    participant SG as signals
    participant A as audit

    K->>V: POST /belgeler/yeni/ (form + dosya, CSRF token)
    V->>V: Giriş yapılmış mı? Rol yükleme yapabilir mi?
    V->>F: is_valid()
    F->>S: validate_upload(dosya)
    S-->>F: uzantı ✓ boyut ✓ içerik imzası ✓
    V->>S: create_document()
    S->>DB: BEGIN IMMEDIATE (yazma kilidi); INSERT document; belge no üret
    S->>S: sürüm no = en büyük + 1 (kilit altında)
    S->>S: SHA-256 özeti hesapla
    S->>FS: dosyayı UUID adıyla kaydet
    S->>DB: INSERT document_version
    DB-->>SG: post_save sinyali
    SG->>DB: UPDATE search_text (Türkçe normalleştirilmiş)
    S->>DB: COMMIT
    V->>A: log_action(DOC_CREATE, ayrıntılar)
    V->>S: find_duplicates() (aynı özet var mı?)
    V-->>K: 302 → belge detay sayfası (+ uyarı mesajı)
```

## 3.5 Güvenlik mimarisi

| Tehdit | Önlem |
|---|---|
| Yetkisiz erişim | Tüm sayfalarda oturum zorunluluğu; rol tabanlı erişim (RBAC) + birim + gizlilik düzeyi |
| URL'de numara değiştirerek başkasının belgesine erişim (IDOR) | Belgeler yalnızca `visible_documents()` sorgusu ile getirilir; yetkisiz istekte 404 döner ve kaydedilir |
| Dosyaya doğrudan bağlantı ile erişim | Yüklenen dosyalar web sunucusu tarafından yayınlanmaz; yalnızca yetki kontrolü yapan indirme görünümü sunar |
| Zararlı dosya yükleme | Uzantı beyaz listesi, boyut sınırı, içerik imzası (magic bytes) kontrolü; SVG/HTML önizlemesi yok |
| Dizin geçişi (path traversal), dosya adı çakışması | Dosyalar UUID ile adlandırılır; orijinal ad yalnızca veritabanında tutulur |
| Kaba kuvvet (brute-force) şifre denemesi | 15 dakikada 5 hatalı denemeden sonra hesap geçici kilitlenir |
| Zayıf şifre | Django şifre doğrulayıcıları: en az 8 karakter, yaygın şifre ve yalnızca rakam engeli |
| CSRF | Tüm POST formlarında CSRF token; durum değiştiren işlemler yalnızca POST |
| XSS | Şablonlarda otomatik kaçışlama; `X-Content-Type-Options: nosniff` |
| Clickjacking | `X-Frame-Options: DENY` (yalnızca PDF önizlemesi için `SAMEORIGIN`) |
| Oturum çalınması | HttpOnly çerez, tarayıcı kapanınca oturum sonu, 8 saatlik azami süre, HTTPS'te Secure çerez |
| İnkâr edilebilirlik | Tüm kritik işlemler IP ve tarayıcı bilgisiyle değiştirilemez kayda yazılır |
| Veri bütünlüğü | Her dosyanın SHA-256 özeti saklanır; yedekler `PRAGMA integrity_check` ile doğrulanır |
| Veri kaybı | Çevrimiçi yedekleme (`yedekle.bat`), mantıksal silme (çöp kutusu) |
