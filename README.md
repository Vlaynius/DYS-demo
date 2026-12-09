# DYS – Web Tabanlı Doküman Yönetim Sistemi

Yönetim Bilişim Sistemleri tez çalışması kapsamında geliştirilen; dokümanların dijital ortamda
saklanması, sınıflandırılması, sürümlenmesi, aranması, arşivlenmesi ve rol bazlı güvenli
erişimini sağlayan web uygulaması.

**Teknolojiler:** Python 3.12+ · Django 5.2 LTS · SQLite · Waitress · Bootstrap 5 · Windows
(isteğe bağlı: PostgreSQL 16, Docker)

**Son test:** 09.12.2026, Windows 11 / Python 3.15.3: 111/111 test başarılı, kod kapsamı %96
(ayrıntı: [docs/06-test-plani.md](docs/06-test-plani.md)).

## Tez dokümanları

| Bölüm | Dosya |
|---|---|
| Kullanılan yazılım teknolojileri | [docs/01-teknolojiler.md](docs/01-teknolojiler.md) |
| Veri tabanı yapısı (ER diyagramı, tablolar) | [docs/02-veritabani.md](docs/02-veritabani.md) |
| Sistem mimarisi | [docs/03-mimari.md](docs/03-mimari.md) |
| Programın modülleri, yetki matrisi | [docs/04-moduller.md](docs/04-moduller.md) |
| Karşılaşılan problemler ve çözümler | [docs/05-problemler-ve-cozumler.md](docs/05-problemler-ve-cozumler.md) |
| Sistem testleri, gerçek test ve performans sonuçları | [docs/06-test-plani.md](docs/06-test-plani.md) |

## Kurulum (Windows – önerilen)

**Gereksinim:** Python 3.12 veya üzeri ([python.org](https://www.python.org/downloads/);
kurulumda "Add python.exe to PATH" işaretlenmeli). Kurulum sırasında paket indirmek için
internet bağlantısı gerekir.

1. Proje klasörünü hedef bilgisayara kopyalayın.
2. **`kur.bat`** dosyasına çift tıklayın. Betik şunları yapar:
   - Python sürümünü kontrol eder, `.venv` sanal ortamını oluşturur, paketleri kurar
   - Rastgele gizli anahtar ve bilgisayarın IP adresleriyle `.env` dosyasını oluşturur
   - Veritabanını (`data\dys.sqlite3`) oluşturur
   - Yönetici hesabı için kullanıcı adı ve şifre sorar

   Demo verisiyle kurmak için PowerShell'den:
   ```powershell
   .\kur.bat -Demo
   ```
3. **`calistir.bat`** ile sunucuyu başlatın. Pencere açık kaldığı sürece sistem çalışır.
4. Tarayıcıda `http://localhost:8000` adresini açın. Diğer bilgisayarlardan erişim adresi
   (`http://<ip>:8000`) başlangıçta ekrana yazılır.

### Ağdaki diğer bilgisayarlardan erişim

Windows Güvenlik Duvarı ilk çalıştırmada izin sorabilir; "Özel ağlar" için izin verin. Sormazsa
yönetici olarak açılmış bir PowerShell penceresinde şu komutu çalıştırın:

```powershell
New-NetFirewallRule -DisplayName "DYS 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

Bilgisayarın IP adresi sonradan değişirse `.env` dosyasındaki `DJANGO_ALLOWED_HOSTS` ve
`DJANGO_CSRF_TRUSTED_ORIGINS` satırlarına yeni adresi ekleyin (veya `.env` dosyasını silip
`kur.bat`'ı yeniden çalıştırın; mevcut veriler korunur).

### Demo kullanıcılar

`-Demo` ile kurulduysa geçerlidir. Şifre `.env` dosyasındaki `DYS_DEMO_PASSWORD` değeridir.

| Kullanıcı | Rol | Birim |
|---|---|---|
| yonetici | Sistem Yöneticisi | Bilgi İşlem |
| ik.mudur | Birim Yöneticisi | İnsan Kaynakları |
| ik.personel | Personel | İnsan Kaynakları |
| muhasebe.mudur | Birim Yöneticisi | Muhasebe ve Finans |
| muhasebe.personel | Personel | Muhasebe ve Finans |
| okuyucu | Okuyucu | İnsan Kaynakları |

Gerçek kullanımda demo hesaplarını yönetim ekranından pasifleştirin veya sistemi `-Demo`
olmadan kurun.

### Betikler

| Dosya | İşlev |
|---|---|
| `kur.bat` | Kurulum / güncelleme (tekrar çalıştırılabilir, verileri silmez) |
| `calistir.bat` | Sunucuyu başlatır (durdurmak için pencerede Ctrl+C) |
| `test.bat` | Tüm otomatik testler; rapor `reports\` klasörüne |
| `yedekle.bat` | Veritabanı ve belgelerin yedeği `yedekler\` klasörüne (son 10 yedek tutulur) |

Performans ölçümü:

```powershell
.venv\Scripts\python.exe manage.py benchmark --docs 5000 --repeat 30
```

### Veriler ve yedekten geri dönme

Tüm kalıcı veriler `data\` klasöründedir: `dys.sqlite3` (veritabanı) ve `belgeler\`
(yüklenen dosyalar). Yedekten geri dönmek için:

1. `calistir.bat` penceresini kapatın.
2. `data\dys.sqlite3` dosyasını (varsa `-wal` ve `-shm` dosyalarını da) silin; yerine
   `yedekler\dys_yedek_<tarih>\dys.sqlite3` dosyasını kopyalayın.
3. `data\belgeler` klasörünü silin; `belgeler.zip` içeriğini `data\belgeler` içine çıkarın.
4. `calistir.bat` ile yeniden başlatın.

Düzenli yedek için `yedekle.bat` Windows Görev Zamanlayıcı'ya günlük görev olarak eklenebilir.

## Kapalı ağda kullanım

Arayüz Bootstrap'i `cdn.jsdelivr.net` üzerinden yükler. İnternet erişimi olmayan bir ağda
`bootstrap.min.css`, `bootstrap.bundle.min.js` ve `bootstrap-icons` dosyalarını `static\vendor\`
altına koyup `templates\base.html` içindeki bağlantıları `{% static %}` ile değiştirin.

## İsteğe bağlı: PostgreSQL / Docker

- **PostgreSQL:** `.venv\Scripts\pip install -r requirements-postgres.txt`, ardından `.env`
  dosyasına `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` ekleyip
  `.venv\Scripts\python.exe manage.py migrate` çalıştırın.
- **Docker:** `.env.example` dosyasını `.env` olarak kopyalayıp düzenleyin, ardından
  `docker compose up -d --build` komutunu çalıştırın. Bu yöntem hazırlanmış ancak bu
  çalışmada test edilmemiştir.

## Proje yapısı

```
config/        Django ayarları ve ana URL tanımları
core/          Ortak bileşenler (form stili, şablon etiketleri, menü yetkileri), yedekleme komutu
accounts/      Kullanıcı, rol, birim yönetimi; giriş/kilitleme; demo verisi komutu
documents/     Belge, sürüm, kategori, etiket; yetki kuralları; Türkçe arama; arşiv; benchmark komutu
audit/         İşlem kayıtları (denetim izi), birim kapsamı, CSV dışa aktarma
analytics/     Yönetim raporları (göstergeler, grafikler)
templates/     HTML şablonları
static/        CSS
scripts/       PowerShell kurulum/çalıştırma betikleri, test raporu üreticisi, Docker betikleri
docs/          Tez dokümanları
data/          Veritabanı ve belgeler (kurulumdan sonra oluşur)
yedekler/      Yedekler (yedekle.bat sonrası oluşur)
reports/       Test ve performans raporları
```
