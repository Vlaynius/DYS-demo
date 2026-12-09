# 6. Sistem Testleri

## 6.1 Test yaklaşımı

| Test türü | Araç | Kapsam |
|---|---|---|
| Birim testleri | Django `TestCase` | Yetki kuralları, dosya doğrulama, tarih hesapları, kategori ağacı |
| Entegrasyon testleri | Django test istemcisi (HTTP) | Uçtan uca istek–yanıt: giriş, yükleme, indirme, arama, arşiv, yönetim ekranları |
| Güvenlik testleri | Django test istemcisi | IDOR, yetkisiz erişim, uzantı sahteciliği, kaba kuvvet, CSRF/GET engeli |
| Performans testi | `manage.py benchmark` | Sentetik veriyle sorgu ve sayfa yanıt süreleri |
| Kullanıcı kabul testi | Manuel senaryolar (6.5) | Gerçek kullanıcıların arayüzü denemesi |
| Kod kapsamı | coverage.py | Testlerin çalıştırdığı kod satırı oranı |

Testler her çalıştırmada boş bir test veritabanı ve geçici dosya klasörü kullanır; gerçek
verilere dokunmaz.

## 6.2 Testlerin çalıştırılması

Proje klasöründe `test.bat` dosyasına çift tıklanır (veya `.venv\Scripts\python.exe scripts\run_tests.py`).
Betik sırasıyla `manage.py check`, `makemigrations --check` (şema–model tutarlılığı) ve
kod kapsamı ölçümüyle tüm testleri çalıştırır.

Rapor dosyaları `reports\` klasörüne yazılır:
- `test_ozeti_<tarih>.md` – tez için hazır özet: ortam bilgisi ve test bazında sonuç tablosu
- `test_sonuclari_<tarih>.txt` – ayrıntılı çıktı, her testin sonucu (ok/FAIL/ERROR), süre, kapsam tablosu
- `coverage_html_<tarih>\index.html` – satır satır kod kapsamı raporu

Performans ölçümü:

```powershell
.venv\Scripts\python.exe manage.py benchmark --docs 5000 --repeat 30
```

Sonuç: `reports\benchmark_<tarih>.md` ve `.json`.

## 6.3 Otomatik test senaryoları

Kod: `accounts/tests.py`, `audit/tests.py`, `documents/tests/*.py`. Her test metodunun
açıklama satırı (docstring) aşağıdaki numarayla başlar.

### Kimlik doğrulama (KG) – `accounts/tests.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-KG-01 | Doğru bilgilerle giriş | Panele yönlendirme, LOGIN kaydı |
| TC-KG-02 | Hatalı şifre | Oturum açılmaz, LOGIN_FAILED kaydı |
| TC-KG-03 | 5 hatalı denemeden sonra doğru şifre | "kilitlendi" mesajı, oturum açılmaz; başka kullanıcı etkilenmez |
| TC-KG-04 | Pasif kullanıcı girişi | Oturum açılmaz |
| TC-KG-05 | GET ile çıkış / POST ile çıkış | 405 / çıkış + LOGOUT kaydı |
| TC-KG-06 | Şifre değiştirme | Yeni şifre geçerli, kayıt oluşur |
| TC-KG-07 | Zayıf şifre (123, 12345678, password) | Reddedilir |

### Kullanıcı yönetimi (KK) – `accounts/tests.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-KK-01 | Yönetici rol/birim atayarak kullanıcı oluşturur | Kullanıcı oluşur, USER_CREATE kaydı |
| TC-KK-02 | Yönetici kendi hesabını pasifleştirmeye çalışır | Engellenir |
| TC-KK-03 | Rol değişikliği | Yetkiler hemen değişir |
| TC-KK-04 | Süper kullanıcı oluşturma | Rol otomatik ADMIN |
| TC-KK-05 | Rol yetenek tablosu | Matrise uygun |
| TC-KK-06 | Yönetici şifre atar | Yeni şifre geçerli |
| TC-KK-07 | Birim oluşturma | Kod büyük harfe çevrilir |

### Yetkilendirme (YT) – `documents/tests/test_permissions.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-YT-01 | 7 kullanıcı × 5 belge görünürlük matrisi | Her kullanıcı yalnızca matristeki belgeleri görür |
| TC-YT-02 | Yetkisiz belgenin URL'sini doğrudan açma (IDOR) | 404 + ACCESS_DENIED kaydı |
| TC-YT-03 | Birim yöneticisi gizli birim belgesini açar | 200 + DOC_VIEW kaydı |
| TC-YT-04 | Çöp kutusundaki belge | Yalnızca yönetici görür |
| TC-YT-05 | Pasif kullanıcı | Hiçbir belge görünmez |
| TC-YT-06 | Düzenleme yetki matrisi | Sahip, birim yön., sistem yön. düzenler |
| TC-YT-07 | Arşivdeki belgeyi düzenleme | Kimse düzenleyemez |
| TC-YT-08 | Aynı birimdeki başka personelin düzenleme denemesi | 403, belge değişmez |
| TC-YT-09 | Okuyucunun yükleme sayfasını açması | 403 |
| TC-YT-10 | Yönetim ekranları (kullanıcı, birim, kayıt, çöp) | Yönetici dışı 403, yönetici 200 |
| TC-YT-11 | Oturumsuz erişim | Giriş sayfasına yönlendirme |

### Belge yükleme (BY) ve sürüm (SR) – `documents/tests/test_upload.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-BY-01 | Geçerli PDF yükleme | Belge no biçimi, sürüm 1, doğru SHA-256, UUID saklama adı, etiket tekilleştirme, kayıt |
| TC-BY-02 | `.exe` yükleme | Reddedilir |
| TC-BY-03 | İçeriği PDF olmayan `.pdf` | "uyuşmuyor" hatası |
| TC-BY-04 | Boyut sınırını aşan dosya | Reddedilir |
| TC-BY-05 | Boş dosya | Reddedilir |
| TC-BY-06 | İkili veri içeren `.txt` | Reddedilir |
| TC-BY-07 | Başlık/kategori boş | Alan hataları |
| TC-SR-01 | Yeni sürüm yükleme | v2 oluşur, v1 dosyası korunur |
| TC-SR-02 | Okuyucunun sürüm yükleme denemesi | 403 |

### Görüntüleme / indirme (GR) – `documents/tests/test_upload.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-GR-01 | İndirme | Bayt bayt aynı dosya (SHA-256 eşleşir), `no-store`, DOC_DOWNLOAD kaydı |
| TC-GR-02 | PDF önizleme | `inline`, `X-Frame-Options: SAMEORIGIN`, DOC_PREVIEW kaydı |
| TC-GR-03 | Türkçe karakterli dosya adı | RFC 5987 başlığı |
| TC-GR-04 | Başka birimin indirme denemesi | 404 |
| TC-GR-05 | Başka belgenin sürüm numarasıyla indirme | 404 |
| TC-GR-06 | Aynı içeriği tekrar yükleme | Mükerrer uyarısı |
| TC-GR-07 | Diskten silinmiş dosya | 404 (sunucu hatası değil) |

### Arama ve filtreleme (AR) – `documents/tests/test_search.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-AR-01…05 | Başlık, açıklama, etiket, dosya adı, belge no ile arama | Doğru belge |
| TC-AR-06 | Çok kelimeli arama | VE mantığı |
| TC-AR-07 | Birden çok alanda eşleşme | Tekrar yok |
| TC-AR-08 | Üst kategori filtresi | Alt kategoriler dahil |
| TC-AR-09 | Dosya türü filtresi | Doğru belge |
| TC-AR-10 | Tarih aralığı | Doğru belge |
| TC-AR-11 | Yetkisi olmayan gizli belgeyi arama | Sonuç yok; yöneticide var |
| TC-AR-12 | "Yalnızca benim" ve etiket filtresi | Doğru belge |
| TC-AR-13 | Arşivlenen belge | Aktif listede yok, arşivde var |
| TC-AR-14 | Başlığa göre sıralama | Alfabetik |
| TC-AR-15 | Geçersiz filtre değerleri | 200 (hata yok) |
| TC-AR-16 | 25 sonuçta sayfalama | Bağlantılar filtreyi korur |
| TC-AR-17 | "ŞARTNAME", "izin", "IŞIK", "sozlesme" gibi büyük/küçük harf ve Türkçe karakter farkları | Hepsi ilgili belgeyi bulur |
| TC-AR-18 | Başlık düzenleme, etiket ekleme, yeni sürüm yükleme | Arama sonucu hemen güncellenir |
| TC-AR-19 | Normalleştirme fonksiyonu (`text.py`): İ→i, I→ı, ş→s, birleşik işaretler, boşluklar | Beklenen çıktılar (+ Python `lower()`'ın yetersizliğini belgeleyen ek test) |

### Dijital arşiv ve silme (DS) – `documents/tests/test_archive.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-DS-01 | Birim yöneticisi arşivler | ARCHIVED, saklama tarihi = bugün + 10 yıl |
| TC-DS-02 | Personel arşivleme denemesi | 403 |
| TC-DS-03 | Arşivdeki belgeyi düzenleme/sürüm/silme | 403 |
| TC-DS-04 | Arşivden çıkarma | ACTIVE |
| TC-DS-05 | Arşivleme GET ile | 405 |
| TC-DS-06 | 29 Şubat saklama hesabı | 28 Şubat |
| TC-DS-07 | Sahibi çöp kutusuna taşır | Listeden kalkar, yönetici görür |
| TC-DS-08 | Yönetici geri yükler | ACTIVE |
| TC-DS-09 | Kalıcı silme | Kayıtlar ve diskteki 2 sürüm dosyası silinir, iz kaydı kalır |
| TC-DS-10 | Çöp kutusunda olmayan belgeyi kalıcı silme | 403 |
| TC-DS-11 | Birim yöneticisinin kalıcı silme denemesi | 404 |

### Kategori (KT) – `documents/tests/test_categories.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-KT-01 | Birim yöneticisi alt kategori oluşturur | "Genel / Bordrolar" |
| TC-KT-02 | Personel kategori oluşturma | 403 (liste 200) |
| TC-KT-03 | Aynı seviyede aynı ad | Reddedilir |
| TC-KT-04 | Döngüsel üst kategori | Reddedilir |
| TC-KT-05 | Dolu / boş kategori silme | Dolu silinmez, boş silinir |
| TC-KT-06 | Alt kategori hesabı | Tek sorgu |
| TC-KT-07 | Kategori ağacı sırası | Üst → alt |
| TC-KT-08 | Kategori seçim (açılır) listesi | Tam yola göre ağaç düzeninde |

### Kategori–birim erişimi (KB) – `documents/tests/test_category_access.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-KB-01 | Muhasebe / İK personeli / yönetici kategori listesi | Ortak + kendi biriminin kategorileri; yönetici tümünü görür |
| TC-KB-02 | Yükleme formu ve filtre listesi | Başka birimin kategorisi seçenek olarak çıkmaz |
| TC-KB-03 | Form elle değiştirilip başka birimin kategorisine yükleme | Reddedilir, belge oluşmaz; kendi kategorisine yükleme başarılı |
| TC-KB-04 | Birim yöneticisi başka birimin / ortak kategoriyi düzenler, siler | 404 / 403 + ACCESS_DENIED; kendi kategorisi 200 |
| TC-KB-05 | Birim yöneticisi kategori oluşturur (başka birim değeri göndererek) | Kategori yöneticinin kendi birimine bağlanır |
| TC-KB-06 | Birime bağlı üst kategorinin altına kategori; farklı birim seçme; alt kategorisi olan kategoriyi başka birime taşıma | Birim üstten miras alınır; diğer ikisi reddedilir |
| TC-KB-07 | İK kategorisindeki kurum geneli / birim içi belgeye Muhasebe erişimi | 200 / 404 (okumaya gizlilik karar verir) |
| TC-KB-08 | Birimi değişen kullanıcının eski kategorideki belgesini düzenlemesi | Form geçerli; yeni yüklemede eski kategori seçilemez |
| TC-BY-08 | Yükleme ve sürüm formları | Sürükle-bırak alanı, başlık hedefi ve betik sayfada |

### Yönetim komutları (YK) – `core/tests.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-YK-01 | Demo verisi komutunu iki kez çalıştırma | Kayıtlar çoğalmaz, şifre ayarlanır, arama dizini dolu |
| TC-YK-02 | Performans komutu (40 belge) | 12 senaryolu JSON rapor; sentetik belgeler ve işlem kayıtları silinir |
| TC-YK-03 | Üç ardışık yedek, `--keep 2` | En fazla 2 yedek; kopya okunabilir, Türkçe veri sağlam; belgeler zip içinde |

### İşlem kayıtları (IK) – `audit/tests.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-IK-01 | Kaydı değiştirme / silme | Engellenir |
| TC-IK-02 | Kullanıcı silinmesi | Kayıt ve kullanıcı adı korunur |
| TC-IK-03 | Personel / okuyucu erişimi | 403 + ACCESS_DENIED; birim yöneticisi 200 |
| TC-IK-04 | İşlem türü filtresi | Yalnızca seçilen tür |
| TC-IK-05 | CSV dışa aktarma | BOM, `;`, Türkçe başlık |
| TC-IK-06 | Belge yaşam döngüsü | VIEW → DOWNLOAD → ARCHIVE sırasıyla kayıtlı |
| TC-IK-07 | Birim yöneticisinin kayıt kapsamı (6 farklı kayıt türü), CSV, yöneticinin birim filtresi | Yalnızca kendi birimiyle ilgili kayıtlar; tanımsız hesap denemeleri ve başka birim işlemleri yok |
| TC-IK-08 | Belge (başlık, kategori, gizlilik, etiket) ve kullanıcı (rol) güncellemesi | Eski → yeni değerler doğru; değişmeyen alan yok; şifre yok; ekranda ve CSV'de görünür |
| TC-IK-09 | Başlığı `<script>` olan belgenin güncelleme kaydı | Ekranda kaçışlanmış metin (XSS yok) |

### Yönetim raporları (RP) – `analytics/tests.py`
| No | Senaryo | Beklenen sonuç |
|---|---|---|
| TC-RP-01 | 4 rolün rapor erişimi | Yönetici ve birim yöneticisi 200; personel, okuyucu 403 |
| TC-RP-02 | Birim yöneticisi raporu; formla başka birim seçme denemesi | Yalnızca kendi birimi: 2 belge, 4 erişim, 1 aktif kullanıcı, 1 başarısız giriş; başka birim seçilemez |
| TC-RP-03 | Sistem yöneticisi raporu, birim karşılaştırması, birim süzme | 3 belge, 5 erişim; İK 2/4, MUH 1/1 |
| TC-RP-04 | 400 günlük açılmış / açılmamış belge; süresi dolmuş / 30 gün içinde dolacak arşiv belgesi | Kullanılmayan: 1 (doğru belge); saklama: 1 dolmuş, 1 yaklaşan |
| TC-RP-05 | 60 gün önceki erişim; 30 / 90 günlük dönem; aylık seri; ısı haritası | Dönem dışı kayıt sayılmaz (4 / 5); 12 aylık seri; ısı haritası dolu |
| TC-RP-06 | Ay listesi yıl geçişi; ısı haritası renk basamakları | Mart 2025 – Şubat 2026; sıfır gri, en yüksek en koyu |
| TC-RP-07 | Sayfa çıktısı | Grafikler, 2 tablo görünümü, birim karşılaştırması, bilgi kutusu betiği; CSS'te virgüllü ondalık yok |
| TC-RP-08 | SQLite hızlı zaman gruplaması vs Django standart hesabı (gün sınırındaki 3 an) | Aynı ay, gün, saat sonuçları |

**Toplam:** 111 otomatik test metodu (alt testler – `subTest` – ile birlikte 100'ü aşkın doğrulama).

## 6.4 Otomatik test sonuçları (gerçek)

Kaynak: `reports\test_ozeti_20261209_133958.md` ve `reports\test_sonuclari_20261209_133958.txt`.

| Bilgi | Değer |
|---|---|
| Test tarihi | 09.12.2026 13:39 |
| Ortam | Windows 11 Pro (10.0.26300), AMD64 (AMD Ryzen) |
| Python / Django / SQLite | 3.15.3 / 5.2.20 / 3.53.4 |
| `manage.py check` | Sorun yok |
| `makemigrations --check` | Değişiklik yok (migration'lar modellerle tutarlı) |
| Çalıştırılan test sayısı | 111 |
| Başarılı / başarısız / hatalı | 111 / 0 / 0 |
| Test süresi | 2,81 sn |
| Kod kapsamı | %96 (1762 satırın 71'i çalışmadı) |
| Genel sonuç | **BAŞARILI** |

**Test geçmişi (aynı gün, aynı makine):**

| Çalıştırma | Test sayısı | Sonuç | Not |
|---|---|---|---|
| 1. İlk çalıştırma (Python kurulduktan hemen sonra) | 83 | 83 başarılı | Elle yazılan kod ve migration'lar ilk denemede çalıştı (bkz. P1, P2) |
| 2. Türkçe arama testleri eklendi | 87 | 1 başarısız (TC-AR-18) | Test hatası, düzeltildi (bkz. T2) |
| 3. Kategori sıralama testi eklendi | 88 | 88 başarılı, kapsam %79 | Yönetim komutları test edilmiyordu |
| 4. Yönetim komutu testleri eklendi | 91 | 1 hata (TC-YK-03) | Yedekleme komutunda gerçek hata bulundu (bkz. P16) |
| 5. Düzeltme sonrası | 91 | 91 başarılı, kapsam %95 | |
| 6. Kategori–birim erişimi ve sürükle-bırak eklendi | 100 | 100 başarılı, kapsam %96 | Yeni 9 test ilk çalıştırmada geçti (bkz. P42, P43) |
| 7. Kayıt kapsamı, eski→yeni değer ve raporlar eklendi | 110 | 1 başarısız (TC-YT-10) | Kural değişikliği; test güncellendi (bkz. T10) |
| 8. Hızlı zaman gruplaması testi eklendi | 111 | 111 başarılı | |
| 9. CSS yerelleştirme hatası düzeltildi (P46) | 111 | **111 başarılı, kapsam %96** | |

Kapsam dışında kalan satırlar başlıca şunlardır: hata durumlarındaki savunma amaçlı
dallar, yönetim paneli ayrıntıları ve yedekleme komutunun "SQLite değil" hata yolu.

## 6.5 Kullanıcı kabul testi (manuel) senaryoları

Demo verileri yüklüyken (`kur.bat -Demo`) tarayıcıdan uygulanır. Demo kullanıcılarının
şifresi `.env` dosyasındaki `DYS_DEMO_PASSWORD` değeridir. "Gerçekleşen" ve "Durum"
sütunları testi yapan kişi tarafından doldurulmalıdır.

### 6.5.1 Geliştirici tarayıcı denemesi (09.12.2026, gerçekleştirildi)

Geliştirme bilgisayarında `calistir.bat` ile başlatılan sunucuya tarayıcıdan bağlanılarak yapıldı.

| Adım | Gerçekleşen | Durum |
|---|---|---|
| `http://localhost:8000/hesap/giris/` açılması, statik dosyalar (CSS) | 200, stil yüklendi | Başarılı |
| ik.personel ile giriş | Panel açıldı: 3 aktif belge, 1 kendi belgesi, 10 kategori | Başarılı |
| Panelde görünen belgeler | Yalnızca kurum geneli belgeler + kendi biriminin belgesi; gizli belgeler görünmedi | Başarılı |
| Büyük harf + Türkçe karakterle arama: "GÜVENLİK" | "Bilgi Güvenliği Politikası" bulundu | Başarılı |
| Türkçe karakter yazmadan arama: "izin plani" | "2026 Yıllık İzin Planı" bulundu | Başarılı |
| Başka kullanıcıya ait PDF belgenin detay sayfası | PDF sayfa içinde önizlendi; SHA-256 özeti, sürüm geçmişi görüntülendi; düzenleme/arşiv düğmeleri görünmedi | Başarılı |
| Kategori açılır listesi | Sıralama karışık çıktı → düzeltildi (P38, TC-KT-08) | Hata bulundu, düzeltildi |
| muhasebe.personel ile kategori listesi (kullanıcı geri bildirimi sonrası) | Yalnızca kurum geneli + Muhasebe kategorileri, "Birim" sütunuyla; İK kategorileri görünmedi | Başarılı |
| yonetici ile belge başlığı ve etiket düzenleme → işlem kayıtları | Kayıtta "Başlık: <s>Subat gider raporu</s> → Şubat gider raporu", "Etiketler: (boş) → 2026, gider" göründü | Başarılı |
| yonetici ile Raporlar (son 1 yıl) | Kartlar, aylık grafikler, en çok kullanılanlar, ısı haritası (en yoğun: Çar 13:00–14:00), güvenlik, kategori ve birim karşılaştırması göründü; çubuk üzerine gelince değer kutusu çıktı. İlk açılışta çubuklar boştu → düzeltildi (P46) | Hata bulundu, düzeltildi |
| muhasebe.personel ile yükleme formu | Kategori listesinde İK kategorisi yok. Dosya kutuya bırakıldı: kutu vurgulandı, dosya adı/boyutu göründü, başlık dosya adından dolduruldu. Kaydet → DYS-2026-052007 oluştu, birim "Muhasebe ve Finans" | Başarılı |

### 6.5.2 Kullanıcı kabul testi senaryoları (yapılacak)

| No | Kullanıcı | Adımlar | Beklenen | Gerçekleşen | Durum |
|---|---|---|---|---|---|
| UAT-01 | ik.personel | Giriş yap → Belge yükle → PDF seç, kategori "İzin Formları", etiket gir → Kaydet | Detay sayfası açılır, PDF önizlenir | | |
| UAT-02 | ik.personel | Yüklenen belgeye yeni sürüm yükle | Sürüm geçmişinde v1 ve v2 | | |
| UAT-03 | muhasebe.personel | Panelde UAT-01 belgesini ara | Görünmez (birim içi) | | |
| UAT-04 | okuyucu | "Belge yükle" düğmesini ara | Düğme yok; adres elle yazılırsa 403 | | |
| UAT-05 | ik.mudur | "Personel Performans Değerlendirmesi" (gizli) belgesini aç | Açılır | | |
| UAT-06 | ik.mudur | Bir belgeyi arşivle → Arşiv listesine git | Saklama bitiş tarihi görünür | | |
| UAT-07 | yonetici | Kategori ağacına "Mali İşler" altında "Teklifler" ekle | Ağaçta görünür | | |
| UAT-08 | yonetici | Yeni kullanıcı oluştur, rol "Okuyucu" | Kullanıcı giriş yapabilir, yükleyemez | | |
| UAT-09 | yonetici | İşlem kayıtları → "Başarısız giriş" filtresi → CSV indir | Excel'de Türkçe karakterler doğru | | |
| UAT-10 | herhangi | 5 kez yanlış şifre gir, sonra doğru şifre | Hesap 15 dk kilitli mesajı | | |
| UAT-11 | herhangi | Telefonda (dar ekran) belge listesi | Menü daralır, tablo kaydırılabilir | | |

## 6.6 Performans testi

`benchmark` komutu: geçici N adet belge (rastgele kategori, gizlilik, birim, etiket, tarih)
oluşturur; her senaryoyu bir ısınma + R tekrar çalıştırır; ortalama, medyan, p95, min, maks
süreleri raporlar ve sentetik verileri siler.

Ölçülen senaryolar: liste (yönetici / yetki filtreli personel), tek ve çok kelimeli arama,
belge no ile arama, kategori (alt kategoriler dahil), etiket, birleşik filtre, tam HTML liste
sayfası ve tam HTML arama sonucu sayfası.

### 6.6.1 Gerçek ölçüm sonuçları (09.12.2026)

Ortam: 6.4'teki makine; SQLite (WAL); her senaryo 1 ısınma + 30 tekrar; süreler sunucu
tarafındaki sorgu/sayfa üretim süresidir (ağ gecikmesi dahil değildir). Tarih filtresi
düzeltmesinden (P34) **sonraki** ölçümlerdir. Kaynak dosyalar:
`reports\benchmark_20261209_124046.md` (1.000), `..._124054.md` (5.000), `..._123942.md` (20.000).

| Senaryo | 1.000 belge ort / p95 (ms) | 5.000 belge ort / p95 (ms) | 20.000 belge ort / p95 (ms) |
|---|---:|---:|---:|
| Liste – ilk sayfa (sistem yöneticisi) | 7,84 / 10,56 | 16,37 / 18,77 | 63,61 / 69,48 |
| Liste – ilk sayfa (personel, yetki filtreli) | 4,71 / 8,71 | 15,49 / 18,59 | 49,54 / 50,38 |
| Arama – tek kelime ("sözleşme") | 4,70 / 6,63 | 14,45 / 18,46 | 40,88 / 42,64 |
| Arama – iki kelime ("rapor bütçe") | 3,38 / 4,04 | 10,49 / 10,88 | 34,91 / 35,55 |
| Arama – belge no ile | 2,54 / 3,00 | 3,95 / 4,16 | 20,14 / 20,65 |
| Filtre – kategori (alt kategoriler dahil) | 4,56 / 6,06 | 10,52 / 12,73 | 68,50 / 71,25 |
| Filtre – etiket | 3,98 / 5,51 | 10,62 / 15,93 | 27,66 / 28,43 |
| Filtre – kategori + dosya türü + son 1 yıl | 5,88 / 8,45 | 37,54 / 48,98 | 87,45 / 88,85 |
| Tam HTML sayfası – belge listesi (personel) | 11,91 / 15,62 | 15,21 / 18,91 | 53,40 / 55,17 |
| Tam HTML sayfası – arama sonucu (personel) | 11,21 / 14,30 | 17,50 / 28,27 | 53,50 / 54,81 |

Sentetik veri hazırlama süreleri: 1.000 belge 0,3 sn; 5.000 belge 1,0 sn; 20.000 belge 4,2 sn.

### 6.6.2 Düzeltme öncesi / sonrası (20.000 belge)

| Senaryo | Önce ort / p95 (ms) | Sonra ort / p95 (ms) |
|---|---:|---:|
| Filtre – kategori + dosya türü + son 1 yıl | 153,00 / 191,84 | 87,45 / 88,85 |
| Liste – ilk sayfa (personel) | 61,25 / 68,07 | 49,54 / 50,38 |
| Arama – tek kelime | 53,11 / 60,04 | 40,88 / 42,64 |

Kaynak: `reports\benchmark_20261209_123858.md` (önce), `..._123942.md` (sonra). Yalnızca
tarih filtresi kodu değişmiştir. Diğer senaryolardaki %15–25'lik fark aynı kodla ölçüm
gürültüsüdür (önbellek, işlemci yükü); bu nedenle düzeltmenin net etkisi yaklaşık %30–35
olarak değerlendirilmelidir.

### 6.6.3 Yönetim raporları (09.12.2026)

Ölçüm komutu artık belge başına ortalama 5 sentetik belge erişim kaydı da üretir (20.000
belgede 100.468 kayıt, son 1 yıla ve günün saatlerine dağılmış). Kaynak:
`reports\benchmark_20261209_133633.md` (1.000), `..._133649.md` (5.000), `..._133810.md` (20.000);
iyileştirme öncesi `..._133416.md`.

| Senaryo (sistem yöneticisi, tüm kurum) | 1.000 belge ort / p95 (ms) | 5.000 belge ort / p95 (ms) | 20.000 belge ort / p95 (ms) | 20.000 belge, iyileştirme öncesi (ms) |
|---|---:|---:|---:|---:|
| Rapor hesaplama – son 90 gün | 22,98 / 23,57 | 111,75 / 112,81 | 588,24 / 642,88 | 816,94 |
| Tam HTML sayfası – raporlar, son 1 yıl | 33,22 / 34,75 | 164,11 / 167,36 | 999,89 / 1.031,57 | 1.454,76 |

Rapor sayfası, ana ekranların aksine yüz bin mertebesinde kaydı gruplar. 20.000 belgede yaklaşık
1 saniye, ara sıra açılan bir yönetim ekranı için kabul edilebilir; liste ve arama ekranları
100 ms altında kalmaya devam etmektedir. Daha büyük veri için önerilenler (bkz. P44):
- raporu kısa süreli önbelleğe almak,
- gece çalışan bir görevle günlük özet tablosu üretmek.

### 6.6.4 Değerlendirme

- 20.000 belgede bile tüm senaryolar 100 ms'nin altındadır. Kullanıcı arayüzlerinde
  "anında" algılanan sınır genellikle 100 ms kabul edilir.
- Süreler belge sayısıyla yaklaşık doğrusal artmaktadır. Bunun nedeni, `LIKE '%kelime%'`
  aramasının indeks kullanamayıp tabloyu baştan sona taramasıdır. Belge no ile arama,
  sıralama için indeksli sütun kullandığından en hızlı senaryodur.
- Yüz binler mertebesinde belge için önerilen iyileştirmeler: SQLite FTS5 tam metin dizini
  veya PostgreSQL'e geçilip `pg_trgm` / tam metin arama kullanılması.
- Ölçümler tek kullanıcılıdır; eşzamanlı kullanıcı yük testi bu çalışmanın kapsamı dışındadır.
