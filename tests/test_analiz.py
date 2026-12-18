"""analiz.py icin standart kutuphane ile yazilmis birim testleri.

Calistirma:
    python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import analiz  # noqa: E402


def ornek_kayitlar() -> list[dict]:
    return [
        {"tarih": "2026-01-01", "max_sicaklik": 12.0, "min_sicaklik": 2.0, "ort_sicaklik": 7.0, "yagis_mm": 0.0},
        {"tarih": "2026-01-02", "max_sicaklik": 14.0, "min_sicaklik": 4.0, "ort_sicaklik": 9.0, "yagis_mm": 5.5},
        {"tarih": "2026-01-03", "max_sicaklik": 10.0, "min_sicaklik": 0.0, "ort_sicaklik": 5.0, "yagis_mm": 0.4},
        {"tarih": "2026-02-01", "max_sicaklik": 16.0, "min_sicaklik": 6.0, "ort_sicaklik": 11.0, "yagis_mm": 2.0},
        {"tarih": "2026-02-02", "max_sicaklik": 18.0, "min_sicaklik": 8.0, "ort_sicaklik": 13.0, "yagis_mm": 12.0},
    ]


class TestTrSayi(unittest.TestCase):
    def test_ondalik_virgul_ve_basamak(self):
        self.assertEqual(analiz.tr_sayi(12.345, 1), "12,3")
        self.assertEqual(analiz.tr_sayi(-0.04, 1), "-0,0")
        self.assertEqual(analiz.tr_sayi(7, 0), "7")


class TestGunlukVeriyeCevir(unittest.TestCase):
    def test_api_yaniti_kayitlara_donusur(self):
        yanit = {
            "daily": {
                "time": ["2026-01-01", "2026-01-02"],
                "temperature_2m_max": [12.0, 14.0],
                "temperature_2m_min": [2.0, 4.0],
                "temperature_2m_mean": [7.0, 9.0],
                "precipitation_sum": [0.0, 5.5],
            }
        }
        kayitlar = analiz.gunluk_veriye_cevir(yanit)
        self.assertEqual(len(kayitlar), 2)
        self.assertEqual(kayitlar[1]["tarih"], "2026-01-02")
        self.assertEqual(kayitlar[1]["ort_sicaklik"], 9.0)
        self.assertEqual(kayitlar[1]["yagis_mm"], 5.5)

    def test_daily_yoksa_hata(self):
        with self.assertRaises(ValueError):
            analiz.gunluk_veriye_cevir({})


class TestOzetHesapla(unittest.TestCase):
    def test_temel_metrikler(self):
        ozet = analiz.ozet_hesapla(ornek_kayitlar())
        self.assertEqual(ozet["gun_sayisi"], 5)
        self.assertAlmostEqual(ozet["ortalama_sicaklik"], 9.0)
        self.assertAlmostEqual(ozet["toplam_yagis"], 19.9)
        self.assertEqual(ozet["yagisli_gun_sayisi"], 3)
        self.assertEqual(ozet["en_sicak_gun"], ("2026-02-02", 18.0))
        self.assertEqual(ozet["en_soguk_gun"], ("2026-01-03", 0.0))
        self.assertEqual(ozet["en_yagisli_gun"], ("2026-02-02", 12.0))

    def test_bos_liste_hata(self):
        with self.assertRaises(ValueError):
            analiz.ozet_hesapla([])


class TestAylikOzet(unittest.TestCase):
    def test_aylik_gruplama_ve_toplamlar(self):
        aylik = analiz.aylik_ozet(ornek_kayitlar())
        self.assertEqual(len(aylik), 2)
        ocak, subat = aylik
        self.assertEqual(ocak["ay_anahtari"], "2026-01")
        self.assertEqual(ocak["gun_sayisi"], 3)
        self.assertAlmostEqual(ocak["ortalama_sicaklik"], 7.0)
        self.assertAlmostEqual(ocak["toplam_yagis"], 5.9)
        self.assertAlmostEqual(subat["ortalama_sicaklik"], 12.0)
        self.assertAlmostEqual(subat["toplam_yagis"], 14.0)


class TestCsvGidisDonus(unittest.TestCase):
    def test_yaz_oku_ayni_veriyi_dondurur(self):
        import tempfile

        kayitlar = ornek_kayitlar()
        with tempfile.TemporaryDirectory() as klasor:
            yol = Path(klasor) / "test.csv"
            analiz.csv_yaz(yol, kayitlar)
            okunan = analiz.csv_oku(yol)
        self.assertEqual(len(okunan), len(kayitlar))
        self.assertEqual(okunan[1]["tarih"], kayitlar[1]["tarih"])
        self.assertAlmostEqual(okunan[1]["yagis_mm"], kayitlar[1]["yagis_mm"])


class TestRaporUretimi(unittest.TestCase):
    def test_markdown_ve_dashboard_icerigi(self):
        veriler = {
            "sakarya": [dict(k, ort_sicaklik=k["ort_sicaklik"] - 1.0) for k in ornek_kayitlar()],
            "bursa": ornek_kayitlar(),
        }
        md = analiz.rapor_markdown_uret(veriler, "2026-01-01", "2026-02-02")
        self.assertIn("Sakarya ve Bursa Hava Durumu Analizi", md)
        self.assertIn("Ocak 2026", md)

        html_metni = analiz.dashboard_uret(veriler, "2026-01-01", "2026-02-02")
        self.assertIn("<!DOCTYPE html>", html_metni)
        self.assertIn("<svg", html_metni)
        # "Bursa" ve "Sakarya" iki kez (kart + legend) gecmeli
        self.assertGreaterEqual(html_metni.count("Sakarya"), 2)
        self.assertNotIn("None", html_metni)


if __name__ == "__main__":
    unittest.main()
