"""Komut satırı.

python -m reflow fabrikalar/mobilya.yaml                       arızasız gün
python -m reflow fabrikalar/mobilya.yaml --ariza M1 09:00 60   M1 saat 09:00'da 60 dk bozulur
python -m reflow fabrikalar/mobilya.yaml --deney 500           500 rastgele arıza senaryosu
python -m reflow fabrikalar/mobilya.yaml --olay-deneyi 200     uzayan tamir ve acil sipariş
python -m reflow fabrikalar/mobilya.yaml --bakim-deneyi 500    bakım ajanının etkisi
python -m reflow fabrikalar/mobilya.yaml --optimum 24          OR-Tools ile karşılaştırma

Arıza bir siparişi geciktirecekse plan için onay istenir. --onayla sormadan onaylar,
--konusma ajanların bütün mesajlarını gösterir.
"""

import argparse
import sys

from .ajanlar import Mesaj, Oneri
from .arizalar import DUNYALAR, Ariza
from .karsilastirma import GunOzeti, Karsilastirma, bakim_deneyi, deney, karsilastir, olay_deneyi
from .modeller import Fabrika
from .simulasyon import Simulasyon, Sonuc
from .yukleyici import FabrikaHatasi, fabrika_yukle, saat_coz


def rapor(sonuc: Sonuc) -> str:
    f = sonuc.fabrika
    satirlar = [f"{'Sipariş':<9}{'Ürün':<17}{'Öncelik':<9}{'Teslim':<8}{'Bitiş':<8}Durum"]
    for s in f.siparisler:
        gecikme = sonuc.gecikme(s)
        durum = f"{gecikme:.0f} dk gecikti" if gecikme else "zamanında"
        satirlar.append(
            f"{s.id:<9}{s.urun.ad:<17}{s.oncelik:<9}{f.saat(s.teslim):<8}"
            f"{f.saat(sonuc.bitis(s)):<8}{durum}"
        )
    satirlar += ["", "Makine doluluğu"]
    satirlar += [f"  {m.ad:<17}%{sonuc.doluluk(m) * 100:.0f}" for m in f.makineler]
    satirlar += [
        "",
        f"Son iş: {f.saat(sonuc.toplam_sure)}",
        f"Geciken sipariş: {len(sonuc.geciken_siparisler)}",
        f"Ağırlıklı gecikme: {sonuc.agirlikli_gecikme:.0f}",
    ]
    return "\n".join(satirlar)


def karsilastirma_raporu(k: Karsilastirma) -> str:
    f = k.sabit.fabrika
    satirlar = [
        f"Arıza: {a.makine_id}, {f.saat(a.baslangic)} - {f.saat(a.baslangic + a.sure)}"
        for a in k.arizalar
    ]
    sonuclar = (k.sabit, k.kural, k.ajan)
    olculer = [
        ("Geciken sipariş", [str(len(s.geciken_siparisler)) for s in sonuclar]),
        ("Ağırlıklı gecikme", [f"{s.agirlikli_gecikme:.0f}" for s in sonuclar]),
        ("Son iş", [f.saat(s.toplam_sure) for s in sonuclar]),
    ]
    satirlar += ["", f"{'':<20}{'İlk plan':>12}{'Basit kural':>14}{'Ajanlar':>12}"]
    satirlar += [f"{ad:<20}{a:>12}{b:>14}{c:>12}" for ad, (a, b, c) in olculer]
    return "\n".join(satirlar)


def konusma_raporu(fabrika: Fabrika, mesajlar: tuple[Mesaj, ...]) -> str:
    return "\n".join(
        f"{fabrika.saat(m.zaman)}  {m.kimden} > {m.kime}  [{m.tur.value}] {m.icerik}"
        for m in mesajlar
    )


def deney_raporu(gecikmeler: list[tuple[float, float, float]], olaylar: str) -> str:
    adet = len(gecikmeler)
    sabit, kural, ajan = (sum(sutun) / adet for sutun in zip(*gecikmeler))
    satirlar = [
        f"{adet} rastgele senaryo, her birinde {olaylar}",
        "Ortalama ağırlıklı gecikme",
        f"  İlk plan     {sabit:.0f}",
        f"  Basit kural  {kural:.0f}",
        f"  Ajanlar      {ajan:.0f}",
        "",
        _kiyas("ilk plana", [(g[0], g[2]) for g in gecikmeler]),
        _kiyas("basit kurala", [(g[1], g[2]) for g in gecikmeler]),
    ]
    return "\n".join(satirlar)


def bakim_raporu(gunler: list[tuple[GunOzeti, GunOzeti]]) -> str:
    def ortalama(alan):
        return [sum(getattr(g[i], alan) for g in gunler) / len(gunler) for i in (0, 1)]

    satirlar = [
        f"{len(gunler)} rastgele gün",
        f"{'Gün başına ortalama':<22}{'Bakım ajanı yok':>17}{'Bakım ajanı var':>17}",
    ]
    for ad, alan, bicim in (
        ("Ağırlıklı gecikme", "gecikme", ".0f"), ("Arıza", "ariza", ".2f"), ("Bakım", "bakim", ".2f")
    ):
        yok, var = ortalama(alan)
        satirlar.append(f"{ad:<22}{yok:>17{bicim}}{var:>17{bicim}}")
    kiyas = _kiyas("bakımsız güne", [(a.gecikme, b.gecikme) for a, b in gunler])
    return "\n".join([*satirlar, "", kiyas])


def optimum_raporu(ozetler: list) -> str:
    adet = len(ozetler)
    kural, ajan, cozum, sinir, sure = (
        sum(sutun) / adet
        for sutun in zip(
            *((o.kural, o.ajan, o.cozum.gecikme, o.cozum.alt_sinir, o.ajan_suresi) for o in ozetler)
        )
    )
    return "\n".join(
        [
            f"{adet} rastgele senaryo, her birinde 1 arıza",
            "Ortalama ağırlıklı gecikme",
            f"  Basit kural          {kural:.1f}",
            f"  Ajanlar              {ajan:.1f}   (ortalama {sure:.2f} sn)",
            f"  OR-Tools             {cozum:.1f}",
            f"  Kanıtlı alt sınır    {sinir:.1f}",
            "",
            f"OR-Tools {sum(o.cozum.kanitlandi for o in ozetler)} senaryoda en iyi planı kanıtladı.",
            f"Ajanlar {sum(o.ajan <= o.cozum.gecikme + 0.5 for o in ozetler)} senaryoda "
            "OR-Tools ile aynı sonuca ulaştı.",
        ]
    )


def _kiyas(ad: str, ciftler: list[tuple[float, float]]) -> str:
    # Kayan nokta farkları kazanç veya kayıp sayılmasın.
    iyi = sum(ajan < diger - 1e-6 for diger, ajan in ciftler)
    kotu = sum(ajan > diger + 1e-6 for diger, ajan in ciftler)
    diger_toplam = sum(diger for diger, _ in ciftler)
    azalma = 1 - sum(ajan for _, ajan in ciftler) / diger_toplam if diger_toplam else 0
    return (
        f"Ajanlar {ad} göre: {iyi} daha iyi, {len(ciftler) - iyi - kotu} aynı, "
        f"{kotu} daha kötü; toplam gecikme "
        f"%{abs(azalma) * 100:.0f} daha {'az' if azalma >= 0 else 'çok'}"
    )


def _kullaniciya_sor(oneri: Oneri) -> bool:
    print(f"\nÖneri: {oneri.baslik}")
    for siparis, dakika in sorted(oneri.gecikme_artisi.items(), key=lambda g: -g[1]):
        print(f"  {siparis.id} ({siparis.urun.ad}, öncelik {siparis.oncelik}): {dakika:.0f} dk daha geç")
    print(f"  Toplam ağırlıklı gecikme: {oneri.tahmin.agirlikli_gecikme:.0f}")
    while True:
        try:
            cevap = input("Onaylıyor musun? (e/h) ").strip().lower()
        except EOFError:
            raise ValueError("Plan onay istiyor; hepsini onaylamak için --onayla ekle") from None
        if cevap in ("e", "evet"):
            return True
        if cevap in ("h", "hayır"):
            return False


def _ariza_coz(fabrika, degerler: list[str]) -> Ariza:
    makine_id, saat, sure = degerler
    try:
        dakika = float(sure)
    except ValueError:
        raise ValueError(f"Arıza süresi dakika olarak yazılmalı: {sure}") from None
    return Ariza(makine_id, saat_coz(saat, "arıza") - fabrika.acilis, dakika)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ayristirici = argparse.ArgumentParser(prog="reflow", description="Sanal fabrikayı çalıştırır")
    ayristirici.add_argument("fabrika", help="fabrika YAML dosyası")
    secim = ayristirici.add_mutually_exclusive_group()
    secim.add_argument(
        "--ariza", nargs=3, action="append", metavar=("MAKINE", "SAAT", "DAKIKA"),
        help="makineyi boz; birden çok kez yazılabilir",
    )
    secim.add_argument("--deney", type=int, metavar="ADET", help="rastgele arıza senaryoları dene")
    ayristirici.add_argument("--onayla", action="store_true", help="planları sormadan onayla")
    ayristirici.add_argument("--konusma", action="store_true", help="ajan mesajlarını göster")
    secim.add_argument(
        "--olay-deneyi", type=int, metavar="ADET", help="uzayan tamir ve acil sipariş dene"
    )
    secim.add_argument("--bakim-deneyi", type=int, metavar="ADET", help="bakım ajanını ölç")
    secim.add_argument("--optimum", type=int, metavar="ADET", help="OR-Tools ile karşılaştır")
    secenekler = ayristirici.parse_args()
    sayilar = (
        secenekler.deney, secenekler.olay_deneyi, secenekler.bakim_deneyi, secenekler.optimum
    )
    for adet in sayilar:
        if adet is not None and adet < 1:
            ayristirici.error("senaryo sayısı en az 1 olmalı")

    try:
        fabrika = fabrika_yukle(secenekler.fabrika)
        baslik = f"{fabrika.ad}: {len(fabrika.makineler)} makine, {len(fabrika.siparisler)} sipariş\n"
        if secenekler.deney:
            metin = deney_raporu(deney(fabrika, secenekler.deney), "2 arıza")
        elif secenekler.olay_deneyi:
            gecikmeler = olay_deneyi(fabrika, secenekler.olay_deneyi)
            metin = deney_raporu(gecikmeler, "1 arıza, 1 uzayan tamir, 1 acil sipariş")
        elif secenekler.bakim_deneyi:
            metin = "\n\n".join(
                f"{aciklama}\n{bakim_raporu(bakim_deneyi(fabrika, secenekler.bakim_deneyi, dunya))}"
                for dunya, aciklama in DUNYALAR.items()
            )
        elif secenekler.optimum:
            from .optimum import optimum_deneyi  # OR-Tools yalnızca burada gerekir

            metin = optimum_raporu(optimum_deneyi(fabrika, secenekler.optimum))
        elif secenekler.ariza:
            arizalar = [_ariza_coz(fabrika, a) for a in secenekler.ariza]
            onay = (lambda oneri: True) if secenekler.onayla else _kullaniciya_sor
            k = karsilastir(fabrika, arizalar, onay)
            metin = f"{rapor(k.ajan)}\n\n{karsilastirma_raporu(k)}"
            if secenekler.konusma:
                metin = f"{konusma_raporu(fabrika, k.mesajlar)}\n\n{metin}"
        else:
            metin = rapor(Simulasyon(fabrika).calistir())
    except ImportError:
        print('Hata: OR-Tools kurulu değil: pip install -e ".[olcum]"', file=sys.stderr)
        return 1
    except (FabrikaHatasi, ValueError, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    print(baslik)
    print(metin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
