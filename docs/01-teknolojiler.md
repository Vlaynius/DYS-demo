# 1. Kullanılan Yazılım Teknolojileri

## 1.1 Teknoloji yığını

| Katman | Teknoloji | Sürüm (test edilen) | Kullanım amacı |
|---|---|---|---|
| İşletim sistemi | Windows 10/11 | Windows 11 | Sunucunun çalıştığı ortam |
| Programlama dili | Python | 3.15.3 (en az 3.12) | Sunucu tarafı uygulama mantığı |
| Web çatısı (framework) | Django | 5.2.20 LTS | MVT mimarisi, ORM, kimlik doğrulama, form doğrulama, CSRF/XSS koruması, yönetim paneli, test altyapısı |
| Veritabanı | SQLite | 3.53.4 | Belge üst verisi, kullanıcılar, yetkiler, işlem kayıtları (tek dosya: `data\dys.sqlite3`) |
| Uygulama sunucusu | Waitress | 3.0.2 | Windows'ta çalışan, saf Python, çok iş parçacıklı WSGI sunucusu |
| Statik dosya sunumu | WhiteNoise | 6.12 | CSS/JS dosyalarını sıkıştırarak sunma |
| Arayüz | Django Templates + Bootstrap | 5.3 | Duyarlı (responsive), mobil uyumlu kullanıcı arayüzü |
| İkon seti | Bootstrap Icons | 1.11 | Dosya türü ve işlem ikonları |
| Kurulum/işletim | PowerShell + .bat betikleri | Windows PowerShell 5.1 | Tek tıkla kurulum, çalıştırma, test, yedekleme |
| Test | Django TestCase (unittest) + coverage.py | coverage 7.18 | Birim/entegrasyon testleri ve kod kapsamı ölçümü |
| İsteğe bağlı | PostgreSQL 16, Docker | – | Kurumsal ölçekte kullanım için hazır yapılandırma (bkz. 1.4) |

## 1.2 Seçim gerekçeleri

**Django + Python**
- "Batteries included" yaklaşımı: kimlik doğrulama, oturum yönetimi, şifre özetleme (PBKDF2), form doğrulama, ORM ve yönetim paneli hazır gelir. Tez süresi içinde güvenli ve eksiksiz bir sistem geliştirmeyi mümkün kılar.
- Varsayılan güvenlik önlemleri: CSRF token, şablonlarda otomatik HTML kaçışlama (XSS), ORM ile parametreli sorgular (SQL enjeksiyonu), clickjacking koruması.
- 5.2 sürümü uzun süreli destek (LTS) sürümüdür; güvenlik güncellemeleri Nisan 2028'e kadar sürer.
- Yerleşik test istemcisi ile HTTP seviyesinde entegrasyon testleri yazılabilir.

**SQLite**
- Sunucu kurulumu, servis, kullanıcı/şifre yönetimi gerektirmez; veritabanı tek bir dosyadır. Bir birimin veya küçük/orta ölçekli bir kurumun bilgisayarında ek yazılım kurmadan çalışır.
- Python ile birlikte gelir; ek sürücü gerekmez.
- ACID uyumludur; işlemler (transaction) yarım kalmaz.
- WAL (Write-Ahead Logging) kipiyle okuma işlemleri yazma işlemlerini beklemez; çok kullanıcılı web kullanımında yeterli eşzamanlılık sağlanır (bkz. Problem P4).
- Yedekleme, çevrimiçi yedekleme API'si ile sistem çalışırken tutarlı biçimde alınır.
- **Veritabanından bağımsızlık:** Uygulama Django ORM üzerinden yazıldığı için SQL kodu veritabanına özgü değildir. `.env` dosyasına `POSTGRES_DB` tanımlanması, kod değişikliği olmadan PostgreSQL'e geçmek için yeterlidir.

**Waitress**
- Linux'ta yaygın olan Gunicorn Windows'ta çalışmaz. Waitress, Windows ve Linux'ta aynı şekilde çalışan, üretim kullanımına uygun bir WSGI sunucusudur.

**Docker yerine doğrudan Windows**
- Hedef makinede sanallaştırma, Docker Desktop lisans/ayar gereksinimleri ve konteyner bilgisi gerekmez. Kurulum `kur.bat` ile tek adımdır.
- Docker yapılandırması proje içinde isteğe bağlı olarak korunmuştur.

**Sunucu tarafı şablonlar (SPA yerine)**
- Ayrı bir React/Vue projesi gerektirmez; tek kod tabanı, daha az karmaşıklık.
- Yetki kontrolleri tamamen sunucu tarafında yapılır; istemci tarafı koda güvenilmez.

## 1.3 Değerlendirilen alternatifler

| Alternatif | Avantaj | Neden tercih edilmedi |
|---|---|---|
| PostgreSQL (varsayılan olarak) | Yüksek eşzamanlı yazma, gelişmiş tam metin arama | Windows'ta ayrı servis kurulumu ve yönetimi gerektirir; prototip ve birim ölçeği için gereksiz karmaşıklık. İsteğe bağlı olarak desteklenir |
| Docker ile dağıtım | Ortamdan tam bağımsızlık | Hedef Windows makinede Docker Desktop, WSL2/sanallaştırma gereksinimi |
| ASP.NET Core + SQL Server | Kurumsal ortamlarda yaygın | SQL Server lisansı/kurulumu |
| Node.js + React | Modern SPA deneyimi | İki ayrı proje; kimlik doğrulama/yetki/form doğrulamanın elle yazılması |
| PHP Laravel + MySQL | Paylaşımlı hostingte çalışır | Django'nun yerleşik yönetim paneli ve test altyapısı daha kapsamlı |
| Hazır DYS (Alfresco, Nextcloud vb.) | Zengin özellik | Tezin amacı sistemin analiz-tasarım-geliştirme sürecini göstermektir |

## 1.4 Ölçeklenebilirlik: SQLite'tan PostgreSQL'e geçiş

SQLite aynı anda yalnızca bir yazma işlemine izin verir. Okuma ağırlıklı bir doküman yönetim
sisteminde (belge yükleme sıklığı, görüntüleme/aramaya göre düşüktür) onlarca eşzamanlı
kullanıcı için yeterlidir. Kurum genelinde yüzlerce eşzamanlı kullanıcı beklendiğinde:

1. PostgreSQL kurulur, `pip install -r requirements-postgres.txt` çalıştırılır.
2. `.env` dosyasına `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` eklenir.
3. `python manage.py migrate` ile şema oluşturulur; mevcut veriler `dumpdata`/`loaddata` ile taşınır.

Alternatif olarak proje içindeki `docker-compose.yml` ile PostgreSQL'li kurulum tek komutla yapılabilir.

## 1.5 Geliştirme ve test ortamı

| Bilgi | Değer |
|---|---|
| İşletim sistemi | Windows 11 Pro (10.0.26300) |
| İşlemci | AMD64 Family 25 (AMD Ryzen) |
| Python / Django / SQLite | 3.15.3 / 5.2.20 / 3.53.4 |
| Tarayıcı desteği | Güncel Chrome, Edge, Firefox, Safari |
| Ağ gereksinimi | Kurulumda paket indirmek için internet; arayüz Bootstrap'i CDN'den yükler (kapalı ağ için bkz. README) |

> Not: Django 5.2'nin resmî olarak desteklediği en yeni Python sürümü 3.14'tür. Sistem Python
> 3.15.3 üzerinde 91 otomatik testin tamamını geçmiştir; yine de hedef makinede Python 3.12–3.14
> kurulması resmî destek açısından daha güvenlidir.
