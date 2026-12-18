"""Sakarya ve Bursa icin acik hava durumu verisini analiz eder.

Yalnizca Python standart kutuphanesi kullanilir. Varsayilan veri kaynagi
Open-Meteo Archive API'dir (API anahtari gerektirmez).

Kullanim:
    python analiz.py                 # API'den indirir, CSV + rapor + dashboard uretir
    python analiz.py --yerel-veri    # data/ altindaki mevcut CSV'lerden yeniden uretir
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent
VERI_KLASORU = PROJE_KOKU / "data"
RAPOR_KLASORU = PROJE_KOKU / "rapor"

VARSAYILAN_BASLANGIC = "2025-12-01"
VARSAYILAN_BITIS = "2026-11-30"

SEHIRLER = {
    "sakarya": {"ad": "Sakarya", "enlem": 40.78, "boylam": 30.40},
    "bursa": {"ad": "Bursa", "enlem": 40.19, "boylam": 29.06},
}

AY_ADLARI = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
AY_ADLARI_UZUN = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]

API_ADRESI = "https://archive-api.open-meteo.com/v1/archive"
GUNLUK_DEGISKENLER = (
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
)


def tr_sayi(deger: float, basamak: int = 1) -> str:
    """Sayiyi Turkce ondalik virgulle ve sabit basamakla formatlar."""
    return f"{deger:.{basamak}f}".replace(".", ",")


def api_verisi_indir(
    enlem: float,
    boylam: float,
    baslangic: str,
    bitis: str,
    deneme: int = 3,
) -> list[dict]:
    """Open-Meteo Archive API'den gunluk verileri indirir."""
    parametreler = {
        "latitude": enlem,
        "longitude": boylam,
        "start_date": baslangic,
        "end_date": bitis,
        "daily": ",".join(GUNLUK_DEGISKENLER),
        "timezone": "Europe/Istanbul",
    }
    adres = f"{API_ADRESI}?{urllib.parse.urlencode(parametreler)}"
    istek = urllib.request.Request(
        adres,
        headers={"User-Agent": "python-veri-analizi-portfolyo/1.0"},
    )

    son_hata: Exception | None = None
    for deneme_no in range(1, deneme + 1):
        try:
            with urllib.request.urlopen(istek, timeout=45) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
            return gunluk_veriye_cevir(veri)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as hata:
            son_hata = hata
            if deneme_no < deneme:
                time.sleep(2 * deneme_no)

    raise RuntimeError(f"Open-Meteo verisi indirilemedi: {son_hata}")


def gunluk_veriye_cevir(api_yaniti: dict) -> list[dict]:
    """API JSON yanitini gunluk kayit listesine donusturur."""
    gunluk = api_yaniti.get("daily")
    if not gunluk or "time" not in gunluk:
        raise ValueError("API yanitinda 'daily' verisi bulunamadi.")

    gun_sayisi = len(gunluk["time"])
    kayitlar: list[dict] = []
    for i in range(gun_sayisi):
        kayitlar.append(
            {
                "tarih": gunluk["time"][i],
                "max_sicaklik": gunluk["temperature_2m_max"][i],
                "min_sicaklik": gunluk["temperature_2m_min"][i],
                "ort_sicaklik": gunluk["temperature_2m_mean"][i],
                "yagis_mm": gunluk["precipitation_sum"][i],
            }
        )
    return kayitlar


def csv_yaz(yol: Path, kayitlar: list[dict]) -> None:
    """Gunluk kayitlari CSV dosyasina yazar."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("w", encoding="utf-8", newline="") as dosya:
        yazici = csv.writer(dosya)
        yazici.writerow(
            ["tarih", "max_sicaklik", "min_sicaklik", "ort_sicaklik", "yagis_mm"]
        )
        for kayit in kayitlar:
            yazici.writerow(
                [
                    kayit["tarih"],
                    kayit["max_sicaklik"],
                    kayit["min_sicaklik"],
                    kayit["ort_sicaklik"],
                    kayit["yagis_mm"],
                ]
            )


def csv_oku(yol: Path) -> list[dict]:
    """CSV dosyasindan gunluk kayitlari okur ve sayisala cevirir."""
    kayitlar: list[dict] = []
    with yol.open("r", encoding="utf-8", newline="") as dosya:
        okuyucu = csv.DictReader(dosya)
        for satir in okuyucu:
            kayitlar.append(
                {
                    "tarih": satir["tarih"],
                    "max_sicaklik": float(satir["max_sicaklik"]),
                    "min_sicaklik": float(satir["min_sicaklik"]),
                    "ort_sicaklik": float(satir["ort_sicaklik"]),
                    "yagis_mm": float(satir["yagis_mm"]),
                }
            )
    if not kayitlar:
        raise ValueError(f"CSV bos: {yol}")
    return kayitlar


def _gecerli_degerler(kayitlar: list[dict], alan: str) -> list[tuple[str, float]]:
    return [
        (k["tarih"], float(k[alan]))
        for k in kayitlar
        if k.get(alan) is not None
    ]


def ozet_hesapla(kayitlar: list[dict]) -> dict:
    """Tek sehir icin temel ozet metrikleri hesaplar."""
    if not kayitlar:
        raise ValueError("Ozet icin en az bir gunluk kayit gerekli.")

    ort_degerler = [float(k["ort_sicaklik"]) for k in kayitlar if k["ort_sicaklik"] is not None]
    yagis_degerleri = [float(k["yagis_mm"]) for k in kayitlar if k["yagis_mm"] is not None]
    en_sicak = max(_gecerli_degerler(kayitlar, "max_sicaklik"), key=lambda x: x[1])
    en_soguk = min(_gecerli_degerler(kayitlar, "min_sicaklik"), key=lambda x: x[1])
    en_yagisli = max(_gecerli_degerler(kayitlar, "yagis_mm"), key=lambda x: x[1])
    yagisli_gun = sum(1 for deger in yagis_degerleri if deger >= 1.0)

    return {
        "gun_sayisi": len(kayitlar),
        "ortalama_sicaklik": statistics.fmean(ort_degerler),
        "toplam_yagis": sum(yagis_degerleri),
        "yagisli_gun_sayisi": yagisli_gun,
        "en_sicak_gun": en_sicak,
        "en_soguk_gun": en_soguk,
        "en_yagisli_gun": en_yagisli,
    }


def aylik_ozet(kayitlar: list[dict]) -> list[dict]:
    """Aylik ortalama sicaklik ve toplam yagis ozetini dondurur."""
    gruplar: dict[str, list[dict]] = defaultdict(list)
    for kayit in kayitlar:
        ay_anahtari = kayit["tarih"][:7]
        gruplar[ay_anahtari].append(kayit)

    sonuc: list[dict] = []
    for ay_anahtari in sorted(gruplar):
        ay_kayitlari = gruplar[ay_anahtari]
        ort_sicakliklar = [
            float(k["ort_sicaklik"]) for k in ay_kayitlari if k["ort_sicaklik"] is not None
        ]
        yagislar = [float(k["yagis_mm"]) for k in ay_kayitlari if k["yagis_mm"] is not None]
        yil, ay = ay_anahtari.split("-")
        sonuc.append(
            {
                "ay_anahtari": ay_anahtari,
                "yil": int(yil),
                "ay": int(ay),
                "ortalama_sicaklik": statistics.fmean(ort_sicakliklar),
                "toplam_yagis": sum(yagislar),
                "gun_sayisi": len(ay_kayitlari),
            }
        )
    return sonuc


def _ay_etiketi(ay_anahtari: str, uzun: bool = False) -> str:
    ay = int(ay_anahtari.split("-")[1])
    return (AY_ADLARI_UZUN if uzun else AY_ADLARI)[ay - 1]


def _svg_cizgi_grafik(aylik_seriler: dict[str, list[dict]], sehir_adlari: dict[str, str]) -> str:
    """Aylik ortalama sicakliklar icin coklu cizgi grafigi (SVG) uretir."""
    genislik, yukseklik = 760, 320
    sol, sag, ust, alt = 52, 24, 28, 46
    cizim_g, cizim_y = genislik - sol - sag, yukseklik - ust - alt
    renkler = {"sakarya": "#0f766e", "bursa": "#ea580c"}

    ilk_seri = next(iter(aylik_seriler.values()))
    anahtarlar = [ay["ay_anahtari"] for ay in ilk_seri]
    tum_degerler = [
        ay["ortalama_sicaklik"]
        for seri in aylik_seriler.values()
        for ay in seri
    ]
    alt_sinir = int(min(tum_degerler) // 5 * 5) - 5
    ust_sinir = int(max(tum_degerler) // 5 * 5) + 5
    aralik = max(ust_sinir - alt_sinir, 1)

    def x_konum(i: int) -> float:
        return sol + (cizim_g * i / max(len(anahtarlar) - 1, 1))

    def y_konum(deger: float) -> float:
        return ust + cizim_y * (1 - (deger - alt_sinir) / aralik)

    parcalar = [
        f'<svg viewBox="0 0 {genislik} {yukseklik}" role="img" aria-label="Aylık ortalama sıcaklık çizgi grafiği" class="grafik">'
    ]

    # Yatay izgara ve y ekseni etiketleri
    for adim in range(5):
        deger = alt_sinir + aralik * adim / 4
        y = y_konum(deger)
        parcalar.append(
            f'<line x1="{sol}" y1="{y:.1f}" x2="{genislik - sag}" y2="{y:.1f}" stroke="#e4e7eb" stroke-width="1"/>'
        )
        parcalar.append(
            f'<text x="{sol - 8}" y="{y + 4:.1f}" text-anchor="end" class="eksen">{tr_sayi(deger, 0)}°</text>'
        )

    # X ekseni etiketleri
    for i, anahtar in enumerate(anahtarlar):
        x = x_konum(i)
        parcalar.append(
            f'<text x="{x:.1f}" y="{yukseklik - 16}" text-anchor="middle" class="eksen">{_ay_etiketi(anahtar)}</text>'
        )

    # Seriler
    for sehir_anahtari, seri in aylik_seriler.items():
        renk = renkler.get(sehir_anahtari, "#102a43")
        noktalar = [
            f"{x_konum(i):.1f},{y_konum(ay['ortalama_sicaklik']):.1f}"
            for i, ay in enumerate(seri)
        ]
        parcalar.append(
            f'<polyline fill="none" stroke="{renk}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="{" ".join(noktalar)}"/>'
        )
        for i, ay in enumerate(seri):
            x = x_konum(i)
            y = y_konum(ay["ortalama_sicaklik"])
            parcalar.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#ffffff" stroke="{renk}" stroke-width="2.5"><title>{html.escape(sehir_adlari[sehir_anahtari])} {_ay_etiketi(ay["ay_anahtari"], True)}: {tr_sayi(ay["ortalama_sicaklik"])} °C</title></circle>'
            )

    # Lejant
    for i, (sehir_anahtari, ad) in enumerate(sehir_adlari.items()):
        renk = renkler.get(sehir_anahtari, "#102a43")
        lx = sol + i * 150
        parcalar.append(
            f'<line x1="{lx}" y1="14" x2="{lx + 24}" y2="14" stroke="{renk}" stroke-width="4" stroke-linecap="round"/>'
        )
        parcalar.append(
            f'<text x="{lx + 32}" y="18" class="lejant">{html.escape(ad)}</text>'
        )

    parcalar.append("</svg>")
    return "\n".join(parcalar)


def _svg_bar_grafik(aylik_seriler: dict[str, list[dict]], sehir_adlari: dict[str, str]) -> str:
    """Aylik toplam yagislar icin gruplanmis cubuk grafigi (SVG) uretir."""
    genislik, yukseklik = 760, 300
    sol, sag, ust, alt = 56, 24, 30, 46
    cizim_g, cizim_y = genislik - sol - sag, yukseklik - ust - alt
    renkler = {"sakarya": "#0f766e", "bursa": "#ea580c"}

    ilk_seri = next(iter(aylik_seriler.values()))
    anahtarlar = [ay["ay_anahtari"] for ay in ilk_seri]
    tum_degerler = [ay["toplam_yagis"] for seri in aylik_seriler.values() for ay in seri]
    ust_sinir = max(max(tum_degerler) * 1.12, 10)

    grup_genisligi = cizim_g / max(len(anahtarlar), 1)
    cubuk_genisligi = min(20, (grup_genisligi * 0.7) / max(len(sehir_adlari), 1))

    def y_konum(deger: float) -> float:
        return ust + cizim_y * (1 - deger / ust_sinir)

    parcalar = [
        f'<svg viewBox="0 0 {genislik} {yukseklik}" role="img" aria-label="Aylık toplam yağış çubuk grafiği" class="grafik">'
    ]

    for adim in range(5):
        deger = ust_sinir * adim / 4
        y = y_konum(deger)
        parcalar.append(
            f'<line x1="{sol}" y1="{y:.1f}" x2="{genislik - sag}" y2="{y:.1f}" stroke="#e4e7eb" stroke-width="1"/>'
        )
        parcalar.append(
            f'<text x="{sol - 8}" y="{y + 4:.1f}" text-anchor="end" class="eksen">{tr_sayi(deger, 0)}</text>'
        )

    for i, anahtar in enumerate(anahtarlar):
        grup_merkez = sol + grup_genisligi * (i + 0.5)
        parcalar.append(
            f'<text x="{grup_merkez:.1f}" y="{yukseklik - 16}" text-anchor="middle" class="eksen">{_ay_etiketi(anahtar)}</text>'
        )
        for j, (sehir_anahtari, seri) in enumerate(aylik_seriler.items()):
            ay = seri[i]
            renk = renkler.get(sehir_anahtari, "#102a43")
            x = grup_merkez - (len(sehir_adlari) * cubuk_genisligi + 4) / 2 + j * (cubuk_genisligi + 4)
            y = y_konum(ay["toplam_yagis"])
            h = max(ust + cizim_y - y, 1)
            parcalar.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cubuk_genisligi:.1f}" height="{h:.1f}" rx="3" fill="{renk}"><title>{html.escape(sehir_adlari[sehir_anahtari])} {_ay_etiketi(ay["ay_anahtari"], True)}: {tr_sayi(ay["toplam_yagis"])} mm</title></rect>'
            )

    for i, (sehir_anahtari, ad) in enumerate(sehir_adlari.items()):
        renk = renkler.get(sehir_anahtari, "#102a43")
        lx = sol + i * 150
        parcalar.append(
            f'<rect x="{lx}" y="8" width="14" height="14" rx="3" fill="{renk}"/>'
        )
        parcalar.append(f'<text x="{lx + 22}" y="20" class="lejant">{html.escape(ad)}</text>')

    parcalar.append(
        f'<text x="{genislik - sag}" y="{yukseklik - 16}" text-anchor="end" class="eksen">mm</text>'
    )
    parcalar.append("</svg>")
    return "\n".join(parcalar)


def rapor_markdown_uret(
    sehir_verileri: dict[str, list[dict]],
    baslangic: str,
    bitis: str,
) -> str:
    """Markdown ozet raporu uretir."""
    sehir_adlari = {anahtar: bilgi["ad"] for anahtar, bilgi in SEHIRLER.items()}
    ozetler = {anahtar: ozet_hesapla(kayitlar) for anahtar, kayitlar in sehir_verileri.items()}
    ayliklar = {anahtar: aylik_ozet(kayitlar) for anahtar, kayitlar in sehir_verileri.items()}

    satirlar = [
        "# Sakarya ve Bursa Hava Durumu Analizi",
        "",
        f"**Dönem:** {baslangic} – {bitis}  ",
        "**Kaynak:** Open-Meteo Archive API (günlük ortalama sıcaklık ve yağış toplamı)  ",
        "**Üretim:** Python standart kütüphanesi (`analiz.py`)",
        "",
        "## Şehir özeti",
        "",
        "| Metrik | Sakarya | Bursa |",
        "|---|---:|---:|",
    ]

    def iki_deger(bicim, alan: str) -> str:
        return f"| {bicim} | {alan} | {alan} |"

    satirlar.append(
        f"| Gün sayısı | {ozetler['sakarya']['gun_sayisi']} | {ozetler['bursa']['gun_sayisi']} |"
    )
    satirlar.append(
        f"| Ortalama sıcaklık (°C) | {tr_sayi(ozetler['sakarya']['ortalama_sicaklik'])} | {tr_sayi(ozetler['bursa']['ortalama_sicaklik'])} |"
    )
    satirlar.append(
        f"| Toplam yağış (mm) | {tr_sayi(ozetler['sakarya']['toplam_yagis'])} | {tr_sayi(ozetler['bursa']['toplam_yagis'])} |"
    )
    satirlar.append(
        f"| Yağışlı gün sayısı (≥ 1 mm) | {ozetler['sakarya']['yagisli_gun_sayisi']} | {ozetler['bursa']['yagisli_gun_sayisi']} |"
    )

    def gun_metni(deger: tuple[str, float], birim: str) -> str:
        return f"{deger[0]} ({tr_sayi(deger[1])} {birim})"

    satirlar.append(
        f"| En sıcak gün | {gun_metni(ozetler['sakarya']['en_sicak_gun'], '°C')} | {gun_metni(ozetler['bursa']['en_sicak_gun'], '°C')} |"
    )
    satirlar.append(
        f"| En soğuk gün | {gun_metni(ozetler['sakarya']['en_soguk_gun'], '°C')} | {gun_metni(ozetler['bursa']['en_soguk_gun'], '°C')} |"
    )
    satirlar.append(
        f"| En yağışlı gün | {gun_metni(ozetler['sakarya']['en_yagisli_gun'], 'mm')} | {gun_metni(ozetler['bursa']['en_yagisli_gun'], 'mm')} |"
    )
    satirlar.append("")

    satirlar.append("## Aylık özet")
    satirlar.append("")
    satirlar.append("| Ay | Sakarya ort. sıcaklık (°C) | Sakarya yağış (mm) | Bursa ort. sıcaklık (°C) | Bursa yağış (mm) |")
    satirlar.append("|---|---:|---:|---:|---:|")
    for ay_sakarya, ay_bursa in zip(ayliklar["sakarya"], ayliklar["bursa"]):
        ay_etiketi = f"{AY_ADLARI_UZUN[ay_sakarya['ay'] - 1]} {ay_sakarya['yil']}"
        satirlar.append(
            f"| {ay_etiketi} | {tr_sayi(ay_sakarya['ortalama_sicaklik'])} | {tr_sayi(ay_sakarya['toplam_yagis'])} | {tr_sayi(ay_bursa['ortalama_sicaklik'])} | {tr_sayi(ay_bursa['toplam_yagis'])} |"
        )
    satirlar.append("")

    en_sicak_ay_sakarya = max(ayliklar["sakarya"], key=lambda x: x["ortalama_sicaklik"])
    en_sicak_ay_bursa = max(ayliklar["bursa"], key=lambda x: x["ortalama_sicaklik"])
    en_yagisli_ay_sakarya = max(ayliklar["sakarya"], key=lambda x: x["toplam_yagis"])
    en_yagisli_ay_bursa = max(ayliklar["bursa"], key=lambda x: x["toplam_yagis"])

    satirlar.extend(
        [
            "## Öne çıkan bulgular",
            "",
            f"- Sakarya'da en sıcak ay **{AY_ADLARI_UZUN[en_sicak_ay_sakarya['ay'] - 1]}** (ortalama {tr_sayi(en_sicak_ay_sakarya['ortalama_sicaklik'])} °C); Bursa'da **{AY_ADLARI_UZUN[en_sicak_ay_bursa['ay'] - 1]}** (ortalama {tr_sayi(en_sicak_ay_bursa['ortalama_sicaklik'])} °C).",
            f"- Toplam yağış Sakarya'da **{tr_sayi(ozetler['sakarya']['toplam_yagis'])} mm**, Bursa'da **{tr_sayi(ozetler['bursa']['toplam_yagis'])} mm**.",
            f"- En yağışlı ay Sakarya'da **{AY_ADLARI_UZUN[en_yagisli_ay_sakarya['ay'] - 1]}** ({tr_sayi(en_yagisli_ay_sakarya['toplam_yagis'])} mm), Bursa'da **{AY_ADLARI_UZUN[en_yagisli_ay_bursa['ay'] - 1]}** ({tr_sayi(en_yagisli_ay_bursa['toplam_yagis'])} mm).",
            f"- Yağışlı gün sayısı (≥ 1 mm): Sakarya **{ozetler['sakarya']['yagisli_gun_sayisi']}**, Bursa **{ozetler['bursa']['yagisli_gun_sayisi']}**.",
            "",
            "> Bu rapor otomatik üretilmiştir; veriler Open-Meteo Archive API'den alınmıştır. Eğitim ve portfolyo amaçlıdır.",
            "",
        ]
    )
    return "\n".join(satirlar)


def dashboard_uret(
    sehir_verileri: dict[str, list[dict]],
    baslangic: str,
    bitis: str,
) -> str:
    """Tek dosyalik, harici bagimlilik gerektirmeyen HTML dashboard uretir."""
    sehir_adlari = {anahtar: bilgi["ad"] for anahtar, bilgi in SEHIRLER.items()}
    ozetler = {anahtar: ozet_hesapla(kayitlar) for anahtar, kayitlar in sehir_verileri.items()}
    ayliklar = {anahtar: aylik_ozet(kayitlar) for anahtar, kayitlar in sehir_verileri.items()}

    sicaklik_svg = _svg_cizgi_grafik(ayliklar, sehir_adlari)
    yagis_svg = _svg_bar_grafik(ayliklar, sehir_adlari)

    kartlar = []
    for anahtar, ad in sehir_adlari.items():
        ozet = ozetler[anahtar]
        en_sicak = ozet["en_sicak_gun"]
        kartlar.append(
            f"""
            <article class="kart sehir-kart">
              <h2>{html.escape(ad)}</h2>
              <div class="metrik-grid">
                <div><span class="metrik-etiket">Ortalama sıcaklık</span><strong>{tr_sayi(ozet['ortalama_sicaklik'])} °C</strong></div>
                <div><span class="metrik-etiket">Toplam yağış</span><strong>{tr_sayi(ozet['toplam_yagis'])} mm</strong></div>
                <div><span class="metrik-etiket">Yağışlı gün (≥ 1 mm)</span><strong>{ozet['yagisli_gun_sayisi']} gün</strong></div>
                <div><span class="metrik-etiket">En sıcak gün</span><strong>{tr_sayi(en_sicak[1])} °C</strong><small>{en_sicak[0]}</small></div>
              </div>
            </article>
            """
        )

    tablo_satirlari = []
    for ay_sakarya, ay_bursa in zip(ayliklar["sakarya"], ayliklar["bursa"]):
        ay_etiketi = f"{AY_ADLARI_UZUN[ay_sakarya['ay'] - 1]} {ay_sakarya['yil']}"
        tablo_satirlari.append(
            f"""
            <tr>
              <td>{ay_etiketi}</td>
              <td>{tr_sayi(ay_sakarya['ortalama_sicaklik'])} °C</td>
              <td>{tr_sayi(ay_sakarya['toplam_yagis'])} mm</td>
              <td>{tr_sayi(ay_bursa['ortalama_sicaklik'])} °C</td>
              <td>{tr_sayi(ay_bursa['toplam_yagis'])} mm</td>
            </tr>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sakarya ve Bursa — Hava Durumu Analizi</title>
<style>
  :root {{
    --ana: #102a43; --yesil: #0f766e; --turuncu: #ea580c;
    --zemin: #f5f7fa; --kart: #ffffff; --cizgi: #e4e7eb; --metin: #1f2933; --soluk: #52606d;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif; color: var(--metin); background: var(--zemin); line-height: 1.5; }}
  .sarici {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
  header {{ background: linear-gradient(135deg, #102a43 0%, #0f766e 100%); color: #fff; border-radius: 18px; padding: 28px 30px; margin-bottom: 22px; }}
  header h1 {{ margin: 0 0 8px; font-size: clamp(22px, 3vw, 32px); }}
  header p {{ margin: 0; color: #d9e2ec; }}
  .rozet {{ display: inline-block; margin-top: 14px; padding: 4px 10px; border-radius: 999px; background: rgba(255,255,255,.14); font-size: 13px; }}
  .kart {{ background: var(--kart); border: 1px solid var(--cizgi); border-radius: 16px; padding: 22px; box-shadow: 0 2px 10px rgba(16,42,67,.05); }}
  .sehirler {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 18px; }}
  .sehir-kart h2 {{ margin: 0 0 14px; font-size: 20px; color: var(--ana); }}
  .metrik-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
  .metrik-grid div {{ background: #f8fafc; border: 1px solid #eef2f6; border-radius: 12px; padding: 12px; }}
  .metrik-etiket {{ display: block; font-size: 12px; color: var(--soluk); margin-bottom: 4px; }}
  .metrik-grid strong {{ display: block; font-size: 20px; color: var(--ana); }}
  .metrik-grid small {{ color: var(--soluk); }}
  .grafik-kart {{ margin-bottom: 18px; }}
  .grafik-kart h2, .tablo-kart h2 {{ margin: 0 0 4px; font-size: 19px; color: var(--ana); }}
  .aciklama {{ margin: 0 0 10px; color: var(--soluk); font-size: 14px; }}
  .grafik {{ width: 100%; height: auto; display: block; }}
  .eksen {{ font-size: 12px; fill: #52606d; }}
  .lejant {{ font-size: 13px; fill: #1f2933; font-weight: 600; }}
  .tablo-sarmal {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid var(--cizgi); text-align: right; white-space: nowrap; }}
  th:first-child, td:first-child {{ text-align: left; }}
  thead th {{ color: var(--soluk); font-weight: 600; background: #f8fafc; }}
  tbody tr:last-child td {{ border-bottom: none; }}
  footer {{ margin-top: 18px; color: var(--soluk); font-size: 13px; text-align: center; }}
  @media (max-width: 720px) {{
    .sehirler {{ grid-template-columns: 1fr; }}
    .sarici {{ padding: 18px 12px 32px; }}
    header {{ padding: 22px 18px; }}
    .kart {{ padding: 16px; }}
  }}
</style>
</head>
<body>
<div class="sarici">
  <header>
    <h1>Sakarya ve Bursa — Son 12 Ay Hava Durumu Analizi</h1>
    <p>Günlük sıcaklık ve yağış verilerinden aylık eğilimler, uç değerler ve şehir karşılaştırması</p>
    <span class="rozet">Dönem: {baslangic} – {bitis} · Kaynak: Open-Meteo Archive API</span>
  </header>

  <section class="sehirler">
    {''.join(kartlar)}
  </section>

  <section class="kart grafik-kart">
    <h2>Aylık ortalama sıcaklık</h2>
    <p class="aciklama">Günlük ortalama sıcaklıkların aylık ortalaması (°C)</p>
    {sicaklik_svg}
  </section>

  <section class="kart grafik-kart">
    <h2>Aylık toplam yağış</h2>
    <p class="aciklama">Günlük yağış toplamlarının aylık toplamı (mm)</p>
    {yagis_svg}
  </section>

  <section class="kart tablo-kart">
    <h2>Aylık özet tablosu</h2>
    <p class="aciklama">Tüm değerler ilgili ayın günlük kayıtlarından hesaplanmıştır.</p>
    <div class="tablo-sarmal">
      <table>
        <thead>
          <tr>
            <th>Ay</th>
            <th>Sakarya ort. sıcaklık</th>
            <th>Sakarya toplam yağış</th>
            <th>Bursa ort. sıcaklık</th>
            <th>Bursa toplam yağış</th>
          </tr>
        </thead>
        <tbody>
          {''.join(tablo_satirlari)}
        </tbody>
      </table>
    </div>
  </section>

  <footer>
    Veriler Open-Meteo Archive API'den alınmıştır. Bu dashboard Python standart kütüphanesi ile üretilmiştir; eğitim ve portfolyo amaçlıdır.
  </footer>
</div>
</body>
</html>
"""


def raporlari_uret(
    sehir_verileri: dict[str, list[dict]],
    baslangic: str,
    bitis: str,
    rapor_klasoru: Path | None = None,
) -> tuple[Path, Path]:
    """Markdown raporu ve HTML dashboard'u yazar."""
    hedef = rapor_klasoru or RAPOR_KLASORU
    hedef.mkdir(parents=True, exist_ok=True)

    md_yolu = hedef / "ozet.md"
    md_yolu.write_text(rapor_markdown_uret(sehir_verileri, baslangic, bitis), encoding="utf-8")

    html_yolu = hedef / "dashboard.html"
    html_yolu.write_text(dashboard_uret(sehir_verileri, baslangic, bitis), encoding="utf-8")
    return md_yolu, html_yolu


def main() -> None:
    ayristirici = argparse.ArgumentParser(description="Sakarya ve Bursa hava durumu analizi")
    ayristirici.add_argument("--baslangic", default=VARSAYILAN_BASLANGIC, help="Baslangic tarihi (YYYY-AA-GG)")
    ayristirici.add_argument("--bitis", default=VARSAYILAN_BITIS, help="Bitis tarihi (YYYY-AA-GG)")
    ayristirici.add_argument(
        "--yerel-veri",
        action="store_true",
        help="API'ye gitmeden data/ klasorundeki mevcut CSV'lerden raporlari yeniden uretir.",
    )
    args = ayristirici.parse_args()

    # Tarih formatini erken dogrula
    date.fromisoformat(args.baslangic)
    date.fromisoformat(args.bitis)

    sehir_verileri: dict[str, list[dict]] = {}
    for anahtar, bilgi in SEHIRLER.items():
        csv_yolu = VERI_KLASORU / f"{anahtar}_gunluk.csv"
        if args.yerel_veri:
            if not csv_yolu.exists():
                raise FileNotFoundError(f"Yerel veri bulunamadi: {csv_yolu}")
            kayitlar = csv_oku(csv_yolu)
            print(f"{bilgi['ad']}: {len(kayitlar)} günlük kayıt yerel CSV'den okundu.")
        else:
            print(f"{bilgi['ad']}: Open-Meteo'dan indiriliyor...")
            kayitlar = api_verisi_indir(bilgi["enlem"], bilgi["boylam"], args.baslangic, args.bitis)
            csv_yaz(csv_yolu, kayitlar)
            print(f"{bilgi['ad']}: {len(kayitlar)} günlük kayıt {csv_yolu.name} dosyasına yazıldı.")
        sehir_verileri[anahtar] = kayitlar

    md_yolu, html_yolu = raporlari_uret(sehir_verileri, args.baslangic, args.bitis)
    print(f"Markdown rapor: {md_yolu}")
    print(f"HTML dashboard: {html_yolu}")


if __name__ == "__main__":
    main()
