"""Komut satırı.

python -m reflow fabrikalar/mobilya.yaml                       arızasız gün
python -m reflow fabrikalar/mobilya.yaml --ariza M1 09:00 60   M1 saat 09:00'da 60 dk bozulur
python -m reflow fabrikalar/mobilya.yaml --deney 500           500 rastgele senaryo
"""

import argparse
import sys

from .arizalar import Ariza
from .karsilastirma import Karsilastirma, deney, karsilastir
from .simulasyon import Simulasyon, Sonuc
from .yukleyici import FabrikaHatasi, fabrika_yukle, saat_coz


def rapor(sonuc: Sonuc) -> str:
    f = sonuc.fabrika
    satirlar = [f"{'Sipariş':<9}{'Ürün':<14}{'Öncelik':<9}{'Teslim':<8}{'Bitiş':<8}Durum"]
    for s in f.siparisler:
        gecikme = sonuc.gecikme(s)
        durum = f"{gecikme:.0f} dk gecikti" if gecikme else "zamanında"
        satirlar.append(
            f"{s.id:<9}{s.urun.ad:<14}{s.oncelik:<9}{f.saat(s.teslim):<8}"
            f"{f.saat(sonuc.bitis(s)):<8}{durum}"
        )
    satirlar += ["", "Makine doluluğu"]
    satirlar += [f"  {m.ad:<14}%{sonuc.doluluk(m) * 100:.0f}" for m in f.makineler]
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
    satirlar += [
        "",
        f"{'':<22}{'İlk plan':>12}{'Yeniden plan':>15}",
        f"{'Geciken sipariş':<22}{len(k.sabit.geciken_siparisler):>12}"
        f"{len(k.yeniden.geciken_siparisler):>15}",
        f"{'Ağırlıklı gecikme':<22}{k.sabit.agirlikli_gecikme:>12.0f}"
        f"{k.yeniden.agirlikli_gecikme:>15.0f}",
        f"{'Son iş':<22}{f.saat(k.sabit.toplam_sure):>12}{f.saat(k.yeniden.toplam_sure):>15}",
    ]
    return "\n".join(satirlar)


def deney_raporu(sonuclar: list[Karsilastirma]) -> str:
    adet = len(sonuclar)
    sabit = [k.sabit.agirlikli_gecikme for k in sonuclar]
    yeniden = [k.yeniden.agirlikli_gecikme for k in sonuclar]
    # Kayan nokta farkları kazanç veya kayıp sayılmasın.
    iyi = sum(y < s - 1e-6 for s, y in zip(sabit, yeniden))
    kotu = sum(y > s + 1e-6 for s, y in zip(sabit, yeniden))
    satirlar = [
        f"{adet} rastgele senaryo, her birinde 2 arıza",
        f"Ortalama ağırlıklı gecikme: ilk plan {sum(sabit) / adet:.0f}, "
        f"yeniden plan {sum(yeniden) / adet:.0f}",
        f"Yeniden plan {iyi} senaryoda daha iyi, {adet - iyi - kotu} senaryoda aynı, "
        f"{kotu} senaryoda daha kötü",
    ]
    if sum(sabit):
        satirlar.append(f"Toplam gecikmede azalma: %{(1 - sum(yeniden) / sum(sabit)) * 100:.0f}")
    return "\n".join(satirlar)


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
    secenekler = ayristirici.parse_args()
    if secenekler.deney is not None and secenekler.deney < 1:
        ayristirici.error("--deney en az 1 olmalı")

    try:
        fabrika = fabrika_yukle(secenekler.fabrika)
        baslik = f"{fabrika.ad}: {len(fabrika.makineler)} makine, {len(fabrika.siparisler)} sipariş\n"
        if secenekler.deney:
            metin = deney_raporu(deney(fabrika, secenekler.deney))
        elif secenekler.ariza:
            k = karsilastir(fabrika, [_ariza_coz(fabrika, a) for a in secenekler.ariza])
            metin = f"{rapor(k.yeniden)}\n\n{karsilastirma_raporu(k)}"
        else:
            metin = rapor(Simulasyon(fabrika).calistir())
    except (FabrikaHatasi, ValueError, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    print(baslik)
    print(metin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
