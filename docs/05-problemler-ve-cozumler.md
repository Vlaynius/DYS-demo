# 5. Karşılaşılan Problemler ve Geliştirilen Çözümler

Her problem için **Tür** sütunu şunu belirtir:
- **Yaşandı** – geliştirme veya test sırasında gerçekten karşılaşılan, gözlemlenen durum.
- **Öngörüldü** – tasarım/kod incelemesi sırasında tespit edilip hata ortaya çıkmadan önlenen durum.

İlgili otomatik test numarası (TC-...) parantez içinde verilmiştir; testler docs/06'da listelenmiştir.

## 5.1 Geliştirme ortamı, kurulum ve dağıtım

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P1 | Geliştirmenin ilk aşamasında bilgisayarda Python ve Docker kurulu değildi; kod yazılıyor ancak çalıştırılıp denenemiyordu. | Yaşandı | Kod, ayarları ortam değişkenlerinden okuyacak ve ortamdan bağımsız çalışacak şekilde yazıldı; doğrulama için kapsamlı otomatik test paketi hazırlandı. Python kurulduktan sonra ilk çalıştırmada 83 testin tamamı geçti. |
| P2 | Normalde `makemigrations` ile otomatik üretilen veritabanı migration dosyaları, Python olmadığı için elle yazılmak zorunda kalındı; modelle tutarsızlık riski doğdu. | Yaşandı | Test betiğine `makemigrations --check` adımı eklendi. İlk gerçek çalıştırmada sonuç "No changes detected" oldu, yani elle yazılan şema modellerle birebir tutarlıydı. |
| P3 | İlk tasarımda Docker + PostgreSQL seçilmişti; hedef Windows makinede Docker Desktop, sanallaştırma ve PostgreSQL servis kurulumu kullanıcı için ciddi bir yük oluşturuyordu. | Yaşandı | Mimari doğrudan Windows + SQLite olarak değiştirildi. ORM sayesinde uygulama kodunda değişiklik gerekmedi; PostgreSQL ve Docker isteğe bağlı seçenek olarak korundu. |
| P4 | İlk tasarımdaki Gunicorn uygulama sunucusu Windows'ta çalışmaz (Unix'e özgü süreç yönetimi kullanır). | Öngörüldü (Windows'a geçiş kararında) | Windows ve Linux'ta çalışan Waitress WSGI sunucusuna geçildi (Docker yapılandırması da Waitress kullanacak şekilde birleştirildi). |
| P5 | Windows'ta PowerShell betiklerinin çalıştırılması varsayılan güvenlik ilkesiyle (Execution Policy) engellidir; çift tıklanarak da çalıştırılamazlar. | Öngörüldü | Her betik için `.bat` dosyası yazıldı (`kur.bat`, `calistir.bat`, `test.bat`, `yedekle.bat`). Bunlar PowerShell'i yalnızca o betik için `-ExecutionPolicy Bypass` ile başlatır; sistem ayarı değiştirilmez. |
| P6 | Windows PowerShell 5.1, BOM'suz UTF-8 betikleri ANSI (Windows-1254) olarak okur; Türkçe mesajlar bozuk görünür. | Öngörüldü | `.ps1` dosyaları UTF-8 BOM ile kaydedildi; Python tarafında `PYTHONUTF8=1` ayarlandı. Kurulum çıktısında Türkçe karakterlerin doğru göründüğü doğrulandı. |
| P7 | Sunucuya ağdaki başka bilgisayarlardan erişildiğinde Django, tanımadığı adresleri güvenlik gereği reddeder (`DisallowedHost`, CSRF hatası). | Öngörüldü | `kur.ps1`, bilgisayarın adını ve IPv4 adreslerini otomatik tespit edip `.env` dosyasındaki izinli adreslere ve CSRF güvenilir kaynaklarına ekler. |
| P8 | Kurulum betiğinde "yönetici hesabı var mı?" kontrolü için Django `shell` çıktısı okunuyordu. Django 5.2 bu komutun çıktısına otomatik içe aktarma bilgisi satırı ekliyor. PowerShell'de çok satırlı çıktı dizi olduğundan `-notmatch` karşılaştırması her zaman "doğru" sonucunu veriyordu. | Yaşandı (betik denenmeden önce kod incelemesinde fark edildi) | Çıktı tek satırda birleştirildi ve belirgin bir işaret metni (`ADMIN_VAR`) arandı. Sıfırdan kurulum denemesinde doğru çalıştığı görüldü. |
| P9 | Django 5.2'nin resmî olarak desteklediği en yeni Python sürümü 3.14'tür; geliştirme bilgisayarında Python 3.15 kuruluydu. | Yaşandı | Sistem 3.15.3 üzerinde tüm testlerden geçti. Hedef makinede resmî destek için 3.12–3.14 önerildi; kurulum betiği en az 3.12 şartını kontrol eder. |

## 5.2 Veritabanı (SQLite)

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P10 | SQLite aynı anda tek yazma işlemine izin verir. Birden fazla kullanıcı aynı anda işlem yaptığında "database is locked" hatası alınabilir. Ayrıca okuma ile başlayıp yazmaya geçen işlemlerde kilit yükseltme çakışması olur. | Öngörüldü | WAL günlük kipi (okuyucular ve yazan birbirini beklemez), `IMMEDIATE` işlem kipi (yazma kilidi işlem başında alınır) ve 20 saniyelik kilit bekleme süresi ayarlandı. |
| P11 | **Türkçe karakterlerde arama:** SQLite'ın `LIKE` işleci büyük/küçük harf farkını yalnızca İngilizce harflerde yok sayar. Ölçümde `'Şartname' LIKE '%şartname%'` sonucu 0, `'İzin Formu' LIKE '%izin%'` sonucu 0 çıktı; yani kullanıcı "şartname" yazdığında "Şartname" başlıklı belge bulunamıyordu. | Yaşandı | Belgeye `search_text` sütunu eklendi. Belge no, başlık, açıklama, etiketler ve dosya adları Türkçe kurallarla küçük harfe çevrilip sadeleştirilerek (ş→s, ı→i ...) bu sütunda tutulur. Arama terimi de aynı dönüşümden geçer. Böylece "ŞARTNAME", "şartname" ve "sartname" aynı sonucu verir; ayrıca JOIN gerekmediği için arama hızlanır. (TC-AR-17, TC-AR-19) |
| P12 | Python'un `lower()` fonksiyonu Türkçe için yanlış sonuç verir: `"I".lower()` → "i" (doğrusu "ı"), `"İ".lower()` → "i̇" (i + birleşik nokta, iki karakter). | Öngörüldü | Dönüşümden önce I→ı ve İ→i eşlemesi uygulanır, ardından birleşik işaretler Unicode NFKD ile temizlenir. (TC-AR-19) |
| P13 | Arama metni türetilmiş bir alan olduğundan belge, etiket veya sürüm değiştiğinde güncel kalmayabilir. | Öngörüldü | Django sinyalleri (`post_save`, `m2m_changed`) ile hangi ekrandan veya komuttan değişirse değişsin otomatik güncellenir. Güncelleme `QuerySet.update()` ile yapıldığından sinyal yeniden tetiklenmez (sonsuz döngü olmaz). Mevcut kayıtlar migration ile dolduruldu. (TC-AR-18) |
| P14 | Toplu veri ekleme (`bulk_create`) sinyalleri tetiklemez; performans testindeki sentetik belgelerin arama metni boş kalırdı. | Öngörüldü | Performans komutu arama metnini kayıt öncesinde kendisi üretir. |
| P15 | WAL kipinde çalışan bir SQLite dosyasını kopyalamak tutarsız (yarım) bir yedek üretebilir; son işlemler ayrı `-wal` dosyasında bulunur. | Öngörüldü | Yedekleme komutu SQLite'ın çevrimiçi yedekleme API'sini kullanır; sistem çalışırken tutarlı bir anlık görüntü alınır. Kopya `PRAGMA integrity_check` ile doğrulanır. (TC-YK-03) |
| P16 | Aynı saniye içinde iki yedek alındığında (örn. `yedekle.bat`'a art arda tıklanması) klasör adları çakışıyor ve komut `FileExistsError` ile çöküyordu. | Yaşandı (TC-YK-03 testi tarafından yakalandı) | Klasör varsa adına sıra numarası eklenir (`_2`, `_3` ...). |

## 5.3 Güvenlik

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P17 | **IDOR:** Kullanıcı adres çubuğundaki belge numarasını değiştirerek yetkisi olmayan belgeyi açabilir. Yetki kontrolünün her ekranda ayrı yazılması unutulmaya açıktır. | Öngörüldü | Görünürlük kuralı tek fonksiyonda (`permissions.visible_documents`) toplandı; detay, indirme, arama, liste ve panel bu sorgu üzerinden çalışır. Yetkisiz istekte belgenin varlığı da gizlensin diye **404** döner ve deneme `ACCESS_DENIED` olarak kaydedilir. (TC-YT-02, TC-GR-04, TC-GR-05) |
| P18 | Yüklenen dosyalar doğrudan bir adresten sunulursa bağlantıyı bilen herkes yetki kontrolü olmadan indirebilir. | Öngörüldü | Dosya klasörü web sunucusunda yayınlanmadı. Dosyalar yalnızca yetki kontrolü yapan indirme görünümü üzerinden `FileResponse` ile akıtılır. |
| P19 | **Uzantı sahteciliği:** `virus.exe` dosyasının adı `fatura.pdf` yapılarak yüklenebilir. | Öngörüldü | Uzantı beyaz listesine ek olarak dosyanın ilk baytları (magic bytes) biçim imzasıyla karşılaştırılır. (TC-BY-03) |
| P20 | SVG ve HTML dosyaları tarayıcıda açıldığında içlerindeki JavaScript çalışabilir (depolanmış XSS). | Öngörüldü | Bu türler izinli listeye alınmadı; tarayıcı içi önizleme yalnızca PDF, resim ve düz metin için yapılır; `nosniff` başlığı gönderilir. |
| P21 | Aynı adlı iki dosyanın çakışması, Türkçe/özel karakterli dosya adları ve `..\..\` gibi dizin geçişi denemeleri. | Öngörüldü | Diskte dosya adı olarak rastgele **UUID** kullanılır; kullanıcının dosya adı yalnızca veritabanında tutulur. (TC-BY-01) |
| P22 | Türkçe karakterli dosya adları (ör. `Şartname.pdf`) indirilirken bazı tarayıcılarda bozuk görünür. | Öngörüldü | `Content-Disposition` başlığında RFC 5987 (`filename*=utf-8''...`) kodlaması kullanıldı. (TC-GR-03) |
| P23 | Kaba kuvvet (brute-force) şifre denemeleri. | Öngörüldü | İşlem kayıtlarındaki başarısız girişler sayılarak 15 dakikada 5 hatalı denemeden sonra hesap geçici kilitlenir; ek tablo gerekmedi. (TC-KG-03) |
| P24 | İşlem kayıtlarının sonradan değiştirilmesi veya silinmesi denetim izini anlamsız kılar. | Öngörüldü | Model düzeyinde güncelleme ve silme engellendi, yönetim panelinde kayıtlar salt okunur yapıldı; kullanıcı silinse de kullanıcı adı korunur. (TC-IK-01, TC-IK-02) **Sınırlılık:** Veritabanı dosyasına doğrudan erişimi olan biri kayıtları değiştirebilir; dosya erişimi Windows klasör izinleriyle kısıtlanmalıdır. |
| P25 | Django 5 ile GET isteğiyle çıkış (logout) kaldırıldı; bağlantıyla çıkış 405 hatası verir. | Öngörüldü | Çıkış düğmesi CSRF korumalı bir POST formu olarak yapıldı. (TC-KG-05) |

## 5.4 Belge yönetimi ve veri bütünlüğü

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P26 | İki kullanıcı aynı anda aynı belgeye sürüm yüklerse ikisine de aynı sürüm numarası verilebilir (yarış durumu). | Öngörüldü | Sürüm numarası yazma kilidi altında hesaplanır (SQLite'ta `IMMEDIATE` işlem, PostgreSQL'de `SELECT ... FOR UPDATE`); ayrıca `UNIQUE(document_id, version_no)` kısıtı son güvencedir. |
| P27 | Dosya diske yazıldıktan sonra veritabanı kaydı başarısız olursa diskte sahipsiz dosya kalır; kalıcı silmede dosya silinip veritabanı işlemi geri alınırsa kayıt dosyasız kalır. | Öngörüldü | Kayıt hatasında yazılan dosya hemen silinir. Kalıcı silmede önce veritabanı işlemi tamamlanır, dosyalar ondan sonra silinir. (TC-DS-09) |
| P28 | Okunabilir ve benzersiz belge numarası, kayıt oluşmadan bilinmeyen birincil anahtara bağlıdır; boş değerli (`''`) iki kayıt benzersizlik kısıtını ihlal eder. | Öngörüldü | Numara ilk kayıttan sonra `DYS-<yıl>-<id>` olarak üretilir; alan NULL olabilir tanımlandı (birden çok NULL benzersizliği ihlal etmez). |
| P29 | 29 Şubat'ta arşivlenen belge için hedef yılda 29 Şubat bulunmayabilir. | Öngörüldü | Bu durumda 28 Şubat kullanılır. (TC-DS-06) |
| P30 | Saklama tarihi `date.today()` ile hesaplanıyordu; sistem saati UTC iken uygulama Europe/Istanbul saat diliminde olduğundan gece 00:00–03:00 arasında bir gün önceki tarih yazılabilirdi. | Yaşandı (kod incelemesinde fark edildi) | `timezone.localdate()` ile uygulama saat dilimine göre hesaplanır. (TC-DS-01) |
| P31 | NULL değerler benzersizlik kısıtında eşit sayılmadığından `UNIQUE(parent_id, name)` kök kategorilerde çalışmaz. | Öngörüldü | Form doğrulamasında aynı seviyede, büyük/küçük harf duyarsız ad kontrolü yapıldı. (TC-KT-03) |
| P32 | Bir kategori kendi alt kategorisinin altına taşınırsa döngü oluşur. | Öngörüldü | Kategorinin kendisi ve alt kategorileri "üst kategori" seçeneklerinden çıkarılır; yol hesabında derinlik sınırı vardır. (TC-KT-04) |
| P33 | Arşivdeki belgenin silinmesi saklama yükümlülüğünü ihlal eder. | Öngörüldü | Arşivdeki belge salt okunurdur; silmek için önce yetkili kişi tarafından arşivden çıkarılması gerekir. (TC-DS-03) |

## 5.5 Performans ve sorgu tasarımı

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P34 | **Tarih filtresinin yavaşlığı:** Performans ölçümünde 20.000 belgede "kategori + dosya türü + son 1 yıl" senaryosu ortalama 153 ms ile en yavaş senaryo çıktı. Neden: `created_at__date` filtresi her satırda sütuna tarih dönüştürme fonksiyonu uygular, bu yüzden `created_at` indeksi kullanılamaz. | Yaşandı (performans testinde ölçüldü) | Filtre, yerel gün başlangıcına göre aralık karşılaştırmasına (`created_at >= ...`, `created_at < ...`) çevrildi. Aynı senaryo **153 ms → 87 ms** oldu. Aynı tekrar ölçümde diğer senaryolar da ölçüm gürültüsü nedeniyle %15–25 daha hızlı çıktığından, düzeltmenin net etkisi yaklaşık %30–35 olarak değerlendirilmelidir. |
| P35 | Belge listesinde her satır için güncel sürüm bilgisini ayrı sorguyla çekmek (N+1 problemi) 20 satırlık sayfada 40+ sorguya yol açar. | Yaşandı (ilk sürümde `Count` + `GROUP BY` kullanılmıştı, incelemede değiştirildi) | `select_related` ve ilişkili alt sorgular (`Subquery`) ile tek sorguda getirildi; GROUP BY ihtiyacı da kalktı. |
| P36 | Etiket/dosya adı aramasında JOIN kullanıldığında aynı belge sonuçlarda birden çok kez görünür. | Öngörüldü | Önce EXISTS alt sorgularıyla çözüldü; P11 çözümüyle birlikte arama tek sütunda yapıldığından JOIN tamamen kalktı. (TC-AR-07) |
| P44 | **Rapor sayfasının yavaşlığı:** 20.000 belge ve ~100.000 işlem kaydıyla rapor sayfası (1 yıllık dönem) ilk ölçümde ortalama 1.455 ms sürdü. Sorgu profili, en pahalı iki sorgunun aylık gruplama (278 ms) ve gün×saat ısı haritası (188 ms) olduğunu gösterdi. Neden: Django'nun `TruncMonth`/`Extract*` ifadeleri SQLite'ta saat dilimi dönüşümü için her satırda Python'a geri çağrı yapar. | Yaşandı (performans testinde ölçüldü) | Uygulamanın saat dilimi dönem boyunca sabit UTC farkına sahipse (Europe/Istanbul: UTC+3, yaz saati yok) gruplama SQLite'ın yerleşik `datetime()`/`strftime()` fonksiyonlarıyla yapılır. PostgreSQL'de veya yaz saati olan dilimlerde standart yola dönülür (`analytics/sqlfuncs.py`). İki yolun aynı sonucu verdiği, gün sınırındaki kayıtlarla birlikte test edildi (TC-RP-08). Sayfa **1.455 → 1.000 ms**, rapor hesaplaması (90 gün) **817 → 588 ms**. Kalan süre için öneri: raporun birkaç dakikalığına önbelleğe alınması veya gece hesaplanan özet tablo. |
| P45 | Büyük kimlik listelerinin sorguya gömülmesi: Rapordaki "kapsamdaki belgeler" ve "1 yıldır açılmamış belgeler" hesapları ilk tasarımda kimlikleri Python'da listeye alıp `IN (...)` ile sorguya veriyordu. 20.000 belgede SQLite'ın parametre sınırına yaklaşır ve bellek tüketir. | Öngörüldü (kod incelemesinde) | İşlem kaydındaki metin türündeki `object_id` ile belge kimliği, `CAST` kullanılan alt sorgularla eşleştirildi. Liste veritabanından hiç çıkmıyor. |
| P37 | Alt kategorileri dahil ederek filtrelemek için her seviyede ayrı sorgu atmak. | Öngörüldü | Tüm kategori–üst ilişkisi tek sorguda okunup ağaç bellekte dolaşılır. (TC-KT-06: tek sorgu doğrulaması) |

## 5.6 Arayüz ve kullanılabilirlik

| # | Problem | Tür | Çözüm |
|---|---|---|---|
| P38 | Tarayıcıyla yapılan arayüz denemesinde kategori açılır listesinin alt kategori adına göre karışık sıralandığı görüldü ("Mali İşler / Faturalar" en üstte, "Mali İşler" ortada). Kullanıcı hiyerarşiyi takip edemiyordu. | Yaşandı (arayüz testinde) | Seçenekler tam yola göre Türkçe uyumlu sıralanır; alt kategoriler üst kategorilerinin hemen altında listelenir. (TC-KT-08) |
| P39 | PDF önizlemesi `<iframe>` içinde açılmaz; güvenlik için varsayılan `X-Frame-Options: DENY` kendi sitemizdeki çerçeveyi de engeller. | Öngörüldü | Genel ayar DENY bırakıldı; yalnızca indirme/önizleme görünümüne `SAMEORIGIN` uygulandı. Tarayıcı denemesinde PDF'in sayfa içinde görüntülendiği doğrulandı. (TC-GR-02) |
| P40 | Dışa aktarılan CSV dosyası Excel'de açıldığında Türkçe karakterler bozuk görünür ve veriler tek sütunda toplanır. | Öngörüldü | Dosyanın başına UTF-8 BOM eklendi, Türkçe Excel'in beklediği `;` ayırıcısı kullanıldı. (TC-IK-05) |
| P42 | **Kategorilerin birimlere ayrılmaması:** Kullanıcı denemesinde Muhasebe kullanıcısının kategori listesinde ve belge yükleme formunda İnsan Kaynakları kategorilerini de gördüğü fark edildi. İlk tasarımda kategoriler tüm kurum için ortaktı; personel başka birimin kategorisine belge yükleyebiliyordu. | Yaşandı (kullanıcı geri bildirimi) | Kategoriye isteğe bağlı birim alanı eklendi (boş = kurum geneli). Görünürlük ve seçim listeleri tek fonksiyondan (`visible_categories`) süzülür; sunucu, formun elle değiştirilmesine karşı da kontrol yapar. Birim yöneticisi yalnızca kendi biriminin kategorilerini yönetir. Belgenin okunması bilinçli olarak gizlilik düzeyine bırakıldı; böylece "kurum geneli" belgeler kategoriden bağımsız olarak herkese açık kalır. Mevcut demo kategorileri birimlerine bağlandı. (TC-KB-01…08) |
| P43 | Dosya seçme düğmesi kullanıcı açısından zahmetliydi; sürükle-bırak isteği geldi. Ayrıca sürükle-bırak kutusu için gizlenen zorunlu dosya alanında tarayıcı kendi uyarısını gösteremez, form sessizce gönderilmez. Kutunun dışına bırakılan dosyayı da tarayıcı açar ve sayfadan çıkılır. | Yaşandı (kullanıcı isteği) + Öngörüldü | Mevcut dosya alanını saran, kütüphanesiz bir betik (`static/js/dropzone.js`) yazıldı. Bırakılan dosya aynı alana aktarılır, sunucu tarafı değişmedi. Boş gönderimde uyarı kutuda gösterilir. Sayfanın geri kalanına bırakılan dosyalar engellenir. JavaScript kapalıysa standart alan çalışır. (TC-BY-08; tarayıcıda gerçek bırakma olayıyla denendi) |
| P46 | **Grafiklerin boş görünmesi:** Raporlar sayfası tarayıcıda açıldığında çubuk grafikler boştu, ancak değerler tablo görünümünde doğruydu. Neden: Türkçe yerelleştirme açık olduğundan şablon, çubuk yüksekliğini `height: 100,0%` olarak yazıyordu. CSS ondalık ayırıcı olarak virgülü kabul etmez ve değeri yok sayar. | Yaşandı (tarayıcı testinde) | CSS'e giden sayılar `unlocalize` filtresiyle yazıldı. Testte "virgüllü CSS ölçüsü yok" kontrolü eklendi (TC-RP-07). Not: Aynı hata otomatik testlerde yakalanamadı, çünkü HTML geçerliydi; yalnızca görsel kontrol ortaya çıkardı. |
| P47 | **Kayıtların yetersiz ayrıntısı:** Güncelleme kayıtları yalnızca değişen alanların adını tutuyordu ("başlık değişti"); neyin neye değiştiği denetimde görülemiyordu. Ayrıca birim yöneticisi kendi biriminin kayıtlarını hiç göremiyordu. | Yaşandı (kullanıcı geri bildirimi) | Form doğrulamasından **önce** nesnenin anlık görüntüsü alınır (Django ModelForm doğrulama sırasında nesneyi yerinde değiştirdiği için sonradan alınan "eski değer" yanlış olurdu). Kayıt sonrası karşılaştırılarak `{"Başlık": {"eski": ..., "yeni": ...}}` biçiminde saklanır. Birim yöneticisine kendi birimiyle sınırlı kayıt görünümü eklendi (`audit/scope.py`). Kayıt içeriği kullanıcı girdisi olduğundan ekranda HTML kaçışlanır (TC-IK-07…09). |
| P41 | Sayfalama bağlantılarında arama ve filtre kriterleri kayboluyordu. | Öngörüldü | `url_replace` şablon etiketiyle mevcut sorgu parametreleri korunur. (TC-AR-16) |

## 5.7 Test sürecinde karşılaşılanlar

| # | Tarih | Problem / hata mesajı | Neden | Çözüm | Sonuç |
|---|---|---|---|---|---|
| T1 | 09.12.2026 | İlk test çalıştırmasında çıktı, bilinçli olarak üretilen 403/404 yanıtlarının uzun hata izleriyle (traceback) doldu; gerçek hatalar zor okunuyordu. | `django.request` günlükleyicisi WARNING düzeyindeydi. | Test sırasında bu günlükleyici ERROR düzeyine alındı. | Çıktı sadeleşti. |
| T2 | 09.12.2026 | TC-AR-18 başarısız: düzenleme sonrası açıklamada arama sonuç vermedi. | Uygulama değil test hatası: test, düzenleme formuna açıklama alanını göndermemişti; form da beklendiği gibi açıklamayı boşalttı. | Test, formun tüm alanlarını gönderecek şekilde düzeltildi. | Geçti. |
| T3 | 09.12.2026 | TC-YK-03 hatası: `FileExistsError`. | Aynı saniyede alınan iki yedek (bkz. P16). | Klasör adına sıra numarası. | Geçti. |
| T4 | 09.12.2026 | Arayüz testinde kategori listesi sıralama sorunu (bkz. P38). | Varsayılan sıralama yalnızca kategori adına göreydi. | Tam yola göre sıralama. | TC-KT-08 eklendi, geçti. |
| T5 | 09.12.2026 | Performans testinde tarih filtresinin yavaşlığı (bkz. P34). | İndeks kullanılamaması. | Aralık karşılaştırması. | 153 → 87 ms. |
| T6 | 09.12.2026 | Muhasebe kullanıcısı İK kategorilerini görüyor (bkz. P42). | Kategori–birim ilişkisi yoktu. | Kategoriye birim alanı ve erişim kuralları. | 9 yeni test, 100/100 başarılı. |
| T7 | 09.12.2026 | Yeni kod tarayıcıda görünmedi; kategori sayfası eski hâliyle geliyordu. | Kullanıcının önceden başlattığı sunucu (`calistir.bat`) çalışmaya devam ediyordu. Windows aynı porta ikinci sunucunun bağlanmasına hata vermeden izin verdi; istekler eski kodu çalıştıran sürece gitti. | Sunucu yeniden başlatıldı. Not: Waitress kod değişikliklerini kendiliğinden yüklemez; güncellemeden sonra `calistir.bat` kapatılıp yeniden açılmalıdır. | Çözüldü. |
| T8 | 09.12.2026 | Rapor sayfası 20.000 belgede 1,5 sn (bkz. P44). | Saat dilimi dönüşümünün satır satır Python'da yapılması. | SQLite yerleşik fonksiyonları. | 1,0 sn. |
| T9 | 09.12.2026 | Raporlarda çubuklar boş (bkz. P46). | Yerelleştirilmiş ondalık virgül CSS'e yazıldı. | `unlocalize`. | Çözüldü, test eklendi. |
| T10 | 09.12.2026 | Kural değişikliği sonrası TC-YT-10 başarısız: birim yöneticisinin kayıt ekranına 403 alması bekleniyordu. | Test değil kural değişti (birim yöneticisine kendi birimi açıldı). | Test yeni kurala göre güncellendi; personelin hâlâ 403 aldığı doğrulanıyor. | Geçti. |
| T11 | 09.12.2026 | Profil ölçümü sırasında `benchmark --keep` ile bırakılan sentetik veri, ikinci denemede benzersizlik hatasına (`UNIQUE constraint failed`) yol açtı. | Önceki denemenin verisi silinmemişti. | Sentetik veri komutun kendi temizlik fonksiyonuyla silindi; gerçek kayıtlara dokunulmadı. | Çözüldü. |
| | | *(Hedef makinede yapılacak denemelerde çıkan yeni problemler buraya eklenecek.)* | | | |

## 5.8 İsteğe bağlı Docker/PostgreSQL kurulumuna özgü notlar

Bu seçenek varsayılan kurulum değildir ve bu çalışmada Docker ortamında test **edilmemiştir**.
Hazırlık aşamasında öngörülen önlemler: Windows'ta düzenlenen kabuk betiklerindeki CRLF satır
sonlarının `Dockerfile` içinde LF'ye çevrilmesi, PostgreSQL hazır olmadan uygulamanın
başlamaması için sağlık kontrolü (`pg_isready`), verilerin adlandırılmış Docker birimlerinde
saklanması.
