# Python Veri Analizi — Sakarya ve Bursa Hava Durumu

**Open-Meteo Archive API'den gerçek günlük hava durumu verisi çeken**, özet metrikler ve aylık eğilimler hesaplayan, ardından Markdown rapor + etkileşimli SVG/HTML dashboard üreten bir Python analiz projesi.

> Yalnızca **Python standart kütüphanesi** kullanılır (`urllib`, `csv`, `json`, `statistics`, `html`). `pandas` veya `matplotlib` gerekmez.

## Ne gösteriyor?

- REST API'den veri çekme, hata yönetimi ve yeniden deneme (`urllib`, `timeout`, 3 deneme)
- JSON → düz kayıt dönüşümü ve CSV'ye yazma / CSV'den okuma
- Temizlik kontrolü: 365 gün kesintisiz veri, boş değer yok
- Betimsel istatistikler: ortalama sıcaklık, toplam yağış, yağışlı gün sayısı, uç değerler (en sıcak/soğuk/yağışlı gün)
- Aylık gruplama (`groupby` mantığı), tarih bazlı karşılaştırma
- Bağımlılıksız raporlama: Markdown özet + tek dosyalık HTML dashboard (gömülü SVG çizgi ve çubuk grafikler)
- `unittest` ile 8 birim testi

## Proje yapısı

```text
python-veri-analizi/
├── analiz.py                  # Ana betik: indirme, analiz, rapor ve dashboard
├── data/
│   ├── sakarya_gunluk.csv     # 365 günlük gözlem (2025-12-01 – 2026-11-30)
│   └── bursa_gunluk.csv       # 365 günlük gözlem
├── rapor/
│   ├── ozet.md                # Otomatik Markdown özet raporu
│   └── dashboard.html         # Tarayıcıda açılan grafikli dashboard
└── tests/
    └── test_analiz.py         # 8 birim testi (standart kütüphane unittest)
```

## Nasıl çalıştırılır?

**Gereksinim:** Python 3.10+ (ek paket gerekmez).

Veriyi yeniden indirip her şeyi üretmek için:

```bash
python analiz.py
```

İnternete gitmeden, `data/` altındaki mevcut CSV'lerle rapor ve dashboard'u yeniden üretmek için:

```bash
python analiz.py --yerel-veri
```

Farklı tarih aralığı ile indirmek için:

```bash
python analiz.py --baslangic 2026-01-01 --bitis 2026-06-30
```

Testler:

```bash
python -m unittest discover -s tests -v
```

Dashboard'u görmek için `rapor/dashboard.html` dosyasını herhangi bir tarayıcıda açın.

## Veri kaynağı ve yöntem

- **Kaynak:** [Open-Meteo Archive API](https://open-meteo.com/en/docs/historical-weather-api) — ücretsiz, API anahtarı gerektirmeyen tarihsel hava durumu arşivi.
- **Şehirler:** Sakarya (40,78 K; 30,40 D) ve Bursa (40,19 K; 29,06 D) koordinatlarındaki ızgara noktaları.
- **Dönem:** 2025-12-01 – 2026-11-30 (365 gün, kesintisiz).
- **Değişkenler:** Günlük en yüksek / en düşük / ortalama 2 m sıcaklığı (°C) ve günlük toplam yağış (mm); saat dilimi `Europe/Istanbul`.
- **Rapor tarihi:** 18.12.2026.

## Öne çıkan bulgular (2025-12-01 – 2026-11-30)

| Metrik | Sakarya | Bursa |
|---|---:|---:|
| Gün sayısı | 365 | 365 |
| Ortalama sıcaklık | 15,1 °C | 15,5 °C |
| Toplam yağış | 1.881,5 mm | 1.397,4 mm |
| Yağışlı gün sayısı (≥ 1 mm) | 173 | 143 |
| En sıcak gün | 2026-07-01 (32,4 °C) | 2026-08-05 (35,5 °C) |
| En soğuk gün | 2026-01-02 (-4,9 °C) | 2026-01-02 (-9,9 °C) |
| En yağışlı gün | 2026-10-15 (143,7 mm) | 2026-10-15 (57,4 mm) |

- Her iki şehirde de en sıcak ay **Ağustos 2026** (Sakarya 24,0 °C; Bursa 26,1 °C).
- En yağışlı ay Sakarya'da **Ekim 2026 (319,4 mm)**, Bursa'da **Şubat 2026 (193,4 mm)**.
- Sakarya hem toplam yağışta hem yağışlı gün sayısında Bursa'nın üzerinde.
- Aynı gün (15.10.2026) her iki şehirde de en yüksek günlük yağış kaydedildi.

Tam aylık tablo `rapor/ozet.md` dosyasında, grafikler `rapor/dashboard.html` içindedir.

## Test durumu

`python -m unittest discover -s tests -v` → **8 test / 8 başarılı (OK)**.

Kapsanan davranışlar: sayı biçimlendirme, API yanıtı → kayıt dönüşümü ve eksik alan hatası, temel özet metrikler, boş liste hatası, aylık gruplama/toplamlar, CSV yaz-oku gidiş-dönüşü, Markdown/HTML rapor üretimi.

## Geliştirme fikirleri

- Daha fazla şehir ve tarih aralığı parametresi; birden fazla kaynağı birleştirme
- Yağış ve sıcaklıkta mevsim normallerine göre anomali hesabı
- `pandas`/`matplotlib` sürümüyle yeniden yazıp aynı çıktıları karşılaştırma
- Haftalık otomatik veri güncellemesi (GitHub Actions + schedule)
