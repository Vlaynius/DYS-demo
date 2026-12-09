from django.test import SimpleTestCase

from documents.text import normalize_search


class NormalizeSearchTests(SimpleTestCase):
    def test_tc_ar_19_turkish_normalization(self):
        """TC-AR-19: Türkçe metin normalleştirme kuralları."""
        cases = {
            "İSTANBUL": "istanbul",
            "ISPARTA": "isparta",  # I -> ı -> i (sadeleştirme)
            "Şartname": "sartname",
            "ÇĞIİÖŞÜ çğıiöşü": "cgiiosu cgiiosu",
            "  Çok   boşluklu  metin ": "cok bosluklu metin",
            "Café résumé": "cafe resume",
            "": "",
            None: "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_search(raw), expected)

    def test_python_lower_is_not_enough(self):
        """Python'un lower() fonksiyonunun Türkçe için yetersiz olduğunu belgeleyen test."""
        self.assertNotEqual("İ".lower(), "i")  # 'i̇' (i + birleşik nokta) üretir
        self.assertEqual(normalize_search("İ"), "i")
