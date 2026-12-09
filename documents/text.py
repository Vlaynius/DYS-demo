"""Türkçe metin normalleştirme (arama için).

SQLite'ın LIKE işleci yalnızca İngilizce harflerde büyük/küçük harf duyarsızdır;
'Şartname' ile 'şartname' eşleşmez. Python'un str.lower() fonksiyonu da Türkçe'ye
uygun değildir ('I'.lower() == 'i', 'İ'.lower() == 'i̇'). Bu yüzden arama metni
uygulama katmanında, Türkçe kurallarla tek bir biçime dönüştürülür:

  1. Türkçe küçük harf: I -> ı, İ -> i, sonra lower()
  2. Türkçe karakterleri sadeleştirme: ç->c ğ->g ı->i ö->o ş->s ü->u
     (kullanıcı "sozlesme" yazsa da "Sözleşme" bulunur)
  3. Fazla boşlukların tek boşluğa indirilmesi

Aynı fonksiyon hem saklanan metne hem de arama terimine uygulanır.
"""
import unicodedata

_TR_UPPER_TO_LOWER = str.maketrans({"I": "ı", "İ": "i"})
_TR_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def normalize_search(text):
    if not text:
        return ""
    value = str(text).translate(_TR_UPPER_TO_LOWER).lower()
    value = value.translate(_TR_FOLD)
    # Diğer aksanlı harfler (é, à ...) ve birleşik işaretler için genel sadeleştirme.
    value = "".join(ch for ch in unicodedata.normalize("NFKD", value) if not unicodedata.combining(ch))
    return " ".join(value.split())


def build_search_text(document, tag_names, file_names):
    parts = [document.document_no or "", document.title, document.description, *tag_names, *file_names]
    return normalize_search(" ".join(p for p in parts if p))
