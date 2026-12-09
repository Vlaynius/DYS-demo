# 4. Programın Modülleri

Uygulama, özette belirtilen temel işlevlere karşılık gelen modüllerden oluşur.

| # | Özetteki işlev | Modül / dosya |
|---|---|---|
| 1 | Kullanıcı yönetimi | `accounts` (views, forms, models) |
| 2 | Rol bazlı yetkilendirme | `accounts.models.User.Role`, `documents/permissions.py`, `accounts/decorators.py` |
| 3 | Doküman yükleme | `documents/services.py`, `documents/forms.py` |
| 4 | Doküman görüntüleme | `documents/views.py` (detay, önizleme, indirme) |
| 5 | Kategori yönetimi | `documents` (Category modeli ve görünümleri) |
| 6 | Arama ve filtreleme | `documents/filters.py` |
| 7 | Dijital arşivleme | `documents/services.py` (archive/unarchive, saklama süresi) |
| 8 | İşlem kayıtlarının tutulması | `audit` |
| 9 | Yönetim raporları (karar desteği) | `analytics` (ek modül) |

## 4.1 Kullanıcı Yönetimi Modülü (`accounts`)

- Giriş / çıkış (çıkış yalnızca POST), oturum süresi yönetimi.
- Hatalı giriş denemesi sınırı (hesap geçici kilitleme).
- Profil görüntüleme/güncelleme, şifre değiştirme.
- **Yönetici işlemleri:** kullanıcı oluşturma, rol ve birim atama, pasifleştirme, şifre atama, kullanıcı arama/filtreleme.
- **Birim yönetimi:** birim ekleme/düzenleme/pasifleştirme.
- Kendi hesabını pasifleştirme veya kendi yönetici yetkisini kaldırma engeli.

## 4.2 Rol Bazlı Yetkilendirme

**Roller**

| Rol | Kod | Tanım |
|---|---|---|
| Sistem Yöneticisi | ADMIN | Tüm belgeler, kullanıcılar, kategoriler, çöp kutusu ve işlem kayıtları |
| Birim Yöneticisi | MANAGER | Kendi biriminin tüm belgeleri (gizli dahil); arşivleme; kategori yönetimi |
| Personel | STAFF | Belge yükleme; kendi belgelerini düzenleme/silme |
| Okuyucu | VIEWER | Yalnızca görüntüleme ve indirme |

**Yetki matrisi (işlemler)**

| İşlem | Sistem Yön. | Birim Yön. | Personel | Okuyucu |
|---|:-:|:-:|:-:|:-:|
| Belge yükleme | ✓ | ✓ | ✓ | – |
| Belge düzenleme / yeni sürüm | Tümü | Kendi birimi | Kendi belgesi | – |
| Çöp kutusuna taşıma | Tümü | Kendi birimi | Kendi belgesi | – |
| Arşivleme / arşivden çıkarma | Tümü | Kendi birimi | – | – |
| Çöp kutusundan geri yükleme / kalıcı silme | ✓ | – | – | – |
| Kategori yönetimi | Tümü (ortak + tüm birimler) | Kendi biriminin kategorileri | – | – |
| Kullanıcı ve birim yönetimi | ✓ | – | – | – |
| İşlem kayıtlarını görme / dışa aktarma | Tümü | Kendi birimiyle ilgili | – | – |
| Yönetim raporları | Tüm kurum + birim seçimi | Kendi birimi | – | – |

**Görünürlük matrisi (gizlilik düzeyine göre)**

| | Kurum geneli | Birim içi | Gizli |
|---|:-:|:-:|:-:|
| Sistem yöneticisi | ✓ | ✓ | ✓ |
| Birim yöneticisi | ✓ | Kendi birimi | Kendi birimi |
| Personel | ✓ | Kendi birimi | Yalnızca kendi yüklediği |
| Okuyucu | ✓ | Kendi birimi | – |

**Kategori erişimi (birime göre)**

| | Kurum geneli kategori | Kendi biriminin kategorisi | Başka birimin kategorisi |
|---|:-:|:-:|:-:|
| Listede görme, filtrede seçme, belge yüklerken seçme | ✓ | ✓ | Yalnızca sistem yöneticisi |
| Kategoriyi düzenleme / silme | Yalnızca sistem yöneticisi | Birim yöneticisi + sistem yöneticisi | Yalnızca sistem yöneticisi |

Kategori sınıflandırmayı ve **yüklemeyi** kısıtlar. Bir belgenin **okunmasına** ise gizlilik
düzeyi karar verir. Örneğin İK kategorisindeki "kurum geneli" bir duyuruyu Muhasebe de görür,
"birim içi" bir belgeyi göremez. Muhasebe personeli İK kategorisini hiçbir listede görmez; form
elle değiştirilip İK kategorisi gönderilse de sunucu reddeder (TC-KB-03).

Kurallar `documents/permissions.py` dosyasında tek bir yerde tanımlıdır; liste, arama, detay,
indirme ve panel istatistikleri aynı sorguyu kullanır.

## 4.3 Doküman Yükleme Modülü

- Başlık, açıklama, kategori, gizlilik düzeyi, etiketler (virgülle) ve dosya ile yeni belge.
- **Sürükle-bırak:** dosya, yükleme kutusuna sürüklenip bırakılabilir veya tıklanıp seçilebilir. Dosya adı ve boyutu gösterilir, tür/boyut uygunluğu kaydetmeden önce uyarılır, başlık boşsa dosya adından önerilir. Asıl doğrulama yine sunucuda yapılır; JavaScript kapalıysa standart dosya seçme alanı çalışır.
- **Doğrulama:** izin verilen uzantılar (pdf, doc(x), xls(x), ppt(x), odt/ods/odp, txt, csv, png, jpg, gif, tif), azami boyut (varsayılan 25 MB), boş dosya engeli, **içerik imzası** kontrolü (uzantısı değiştirilmiş dosyalar reddedilir).
- Otomatik **belge numarası** (`DYS-2026-000123`).
- Dosya diskte **UUID** ile saklanır; orijinal ad, MIME türü, boyut ve **SHA-256 özeti** veritabanına yazılır.
- **Sürüm kontrolü:** aynı belgeye yeni sürüm yükleme, sürüm notu, eski sürümlerin korunması.
- **Mükerrer dosya tespiti:** aynı içerik başka bir belgede varsa kullanıcı uyarılır.

## 4.4 Doküman Görüntüleme Modülü

- Belge detay sayfası: üst veriler, etiketler, sürüm geçmişi, bütünlük özeti, işlem geçmişi.
- **Tarayıcı içi önizleme:** PDF ve metin dosyaları için gömülü görüntüleyici, resimler için doğrudan gösterim.
- **Güvenli indirme:** yetki kontrolü, Türkçe karakterli dosya adı desteği, önbelleğe alınmama (`no-store`).
- Her görüntüleme, önizleme ve indirme kayda geçer.

## 4.5 Kategori Yönetimi Modülü

- Sınırsız derinlikte **hiyerarşik kategori ağacı** (ör. Mali İşler › Faturalar).
- Kategori bazında **saklama süresi** (yıl).
- **Birime bağlı kategoriler:** kategori kurum geneli veya bir birime ait olabilir (bkz. 4.2 kategori erişimi).
- Döngüsel hiyerarşi engeli, aynı seviyede aynı ad engeli.
- Kategori seçim listeleri ağaç düzeninde ("Mali İşler", "Mali İşler / Faturalar" ...).
- Belge veya alt kategori içeren kategori silinemez; pasifleştirilebilir.

## 4.6 Arama ve Filtreleme Modülü

- **Serbest metin arama:** başlık, açıklama, belge no, etiket ve dosya adında; çok kelimede tüm kelimeler aranır (VE).
- **Türkçe uyumlu arama:** büyük/küçük harf ve Türkçe karakter duyarsızdır. "İZİN", "izin"; "ŞARTNAME", "şartname", "sartname" aynı sonucu verir.
- **Filtreler:** kategori (alt kategoriler dahil), etiket, gizlilik, dosya türü, sahip ("yalnızca benim"), tarih aralığı.
- **Sıralama:** son güncellenen, en yeni/eski, başlık A–Z/Z–A.
- Sayfalama (filtreler korunarak), sonuçlar her zaman yetki kurallarına tabidir.

## 4.7 Dijital Arşivleme Modülü

- Belge yaşam döngüsü: **Aktif → Arşivde** ve **Aktif → Çöp kutusu → (Geri yükle | Kalıcı sil)**.
- Arşivleme anında kategoriye göre **saklama bitiş tarihi** hesaplanır.
- Arşivdeki belge **salt okunurdur**: düzenlenemez, sürüm eklenemez, silinemez.
- Ayrı "Dijital Arşiv" listesi (aynı arama/filtre özellikleriyle).
- Kalıcı silmede veritabanı kayıtları ve diskteki tüm sürüm dosyaları birlikte silinir.
- Yedekleme: `yedekle.bat` (veritabanının tutarlı kopyası + belgelerin zip arşivi, bütünlük kontrolü, son 10 yedeğin saklanması).

## 4.8 İşlem Kayıtları Modülü (`audit`)

- 24 işlem türü: giriş/çıkış/başarısız giriş, şifre değişikliği, yetkisiz erişim denemesi, belge oluşturma/güncelleme/görüntüleme/önizleme/indirme/sürüm/arşiv/silme/geri yükleme, kategori, kullanıcı ve birim işlemleri.
- Her kayıtta: zaman, kullanıcı, işlem, nesne, IP, tarayıcı, JSON ayrıntı.
- **Eski → yeni değer:** belge, kategori, kullanıcı ve birim güncellemelerinde değişen her alanın önceki ve sonraki değeri saklanır (ör. `Başlık: Taslak sözleşme → Nihai sözleşme`, `Rol: Okuyucu → Personel`, etiket değişiklikleri dahil). Değişmeyen alanlar yazılmaz; şifre hiçbir zaman kaydedilmez. Ekranda üstü çizili eski / yeşil yeni değer olarak, CSV'de düz metin olarak gösterilir. Değerler ekrana basılırken HTML kaçışlanır.
- Kayıtlar **değiştirilemez ve silinemez**; kullanıcı silinse de kullanıcı adı korunur.
- Kayıt ekranı: kullanıcı/işlem/nesne/birim/tarih filtresi, **CSV dışa aktarma** (Excel uyumlu).
- **Kapsam:** sistem yöneticisi tüm kayıtları görür. Birim yöneticisi yalnızca kendi birimiyle ilgili kayıtları görür (`audit/scope.py`):
  - birimindeki kullanıcıların işlemleri (o hesaplara yapılan başarısız giriş denemeleri dahil),
  - kim yaparsa yapsın biriminin belgeleri ve kategorileri üzerindeki işlemler (ör. başka birimden birinin İK belgesini açması),
  - birimindeki kullanıcı hesapları ve biriminin kendisi üzerindeki işlemler.

## 4.12 Yönetim Raporları Modülü (`analytics`)

Mevcut belge ve işlem kaydı verilerinden (yeni tablo olmadan) iş süreçlerine dair göstergeler üretir.
Dönem seçilebilir (30 / 90 / 365 gün); sistem yöneticisi tüm kurumu veya tek birimi, birim
yöneticisi yalnızca kendi birimini görür.

| Gösterge | Yanıtladığı iş sorusu |
|---|---|
| Özet kartlar: aktif/arşiv belge, dönemde yeni belge ve sürüm, belge erişimi, aktif kullanıcı, ortalama sürüm, depolama | Sistem ne ölçüde kullanılıyor? |
| Aylık yeni belge ve aylık belge erişimi (son 12 ay, çubuk grafik) | Kullanım artıyor mu, mevsimsellik var mı? |
| En çok kullanılan 10 belge (erişim ve indirme) | Hangi belgeler süreçlerde kritik? |
| Kullanım yoğunluğu ısı haritası (haftanın günü × saat) | Yoğun saatler; bakım/yedekleme ne zaman yapılmalı? |
| Kullanılmayan belgeler (1 yıldan eski, 1 yıldır açılmamış) | Hangi belgeler arşivlenmeye aday? |
| Saklama süresi dolmuş / 90 gün içinde dolacak arşiv belgeleri | İmha / yeniden değerlendirme planlaması |
| Başarısız giriş ve yetkisiz erişim denemeleri, en çok deneyen hesaplar | Güvenlik riski var mı? |
| Kategoriye göre aktif belge, en çok revize edilen kategoriler | Belge üretimi hangi süreçlerde yoğun? |
| Birim karşılaştırması (aktif belge, dönemde yeni belge, erişim) – yalnızca kurum geneli görünümde | Birimler arası benimseme farkı |

Grafikler kütüphanesiz HTML/CSS ile çizilir. Tek renk tonu (mavi) kullanılır. Her grafikte
fareyle veya klavyeyle odaklanınca değer kutusu çıkar; aylık grafiklerde "Tablo olarak göster"
seçeneği vardır. Durum göstergeleri (süresi dolmuş, uyarı) yalnızca renkle değil, ikon ve
metinle de belirtilir.

## 4.9 Ana Panel (Dashboard)

- Aktif, arşivdeki ve kullanıcının kendi belge sayıları, kategori sayısı.
- Son güncellenen belgeler, kategoriye göre dağılım, hızlı arama.
- Yöneticiye ek olarak: depolama kullanımı, çöp kutusu, son işlemler.

## 4.10 Yardımcı komutlar

| Komut | Açıklama |
|---|---|
| `kur.bat [-Demo]` | Kurulum (sanal ortam, paketler, .env, veritabanı, yönetici; isteğe bağlı demo verisi) |
| `calistir.bat` | Sunucuyu başlatır |
| `test.bat` | Tüm testler + kod kapsamı; rapor `reports\` klasörüne |
| `yedekle.bat` | Veritabanı ve belge yedeği (`manage.py backup`) |
| `manage.py seed_demo --with-documents` | Demo birim, kullanıcı (her rolden), kategori ve örnek belgeler |
| `manage.py benchmark --docs 5000` | Performans ölçümü; rapor `reports\` klasörüne |

## 4.11 URL haritası

| Adres | Ekran |
|---|---|
| `/` | Ana panel |
| `/belgeler/` | Belge listesi, arama, filtre |
| `/belgeler/yeni/` | Belge yükleme |
| `/belgeler/<no>/` | Belge detay ve önizleme |
| `/belgeler/<no>/duzenle/`, `/surum/` | Düzenleme, yeni sürüm |
| `/arsiv/` | Dijital arşiv |
| `/cop-kutusu/` | Çöp kutusu (yönetici) |
| `/kategoriler/` | Kategori ağacı ve yönetimi |
| `/hesap/giris/`, `/hesap/profil/` | Giriş, profil |
| `/hesap/kullanicilar/`, `/hesap/birimler/` | Kullanıcı ve birim yönetimi |
| `/denetim/` | İşlem kayıtları (yönetici: tümü, birim yöneticisi: kendi birimi) |
| `/raporlar/` | Yönetim raporları |
| `/django-admin/` | Teknik yönetim paneli |
