"""Komut satırı: python -m reflow fabrikalar/mobilya.yaml"""

import argparse
import sys

from .simulasyon import Simulasyon, Sonuc
from .yukleyici import FabrikaHatasi, fabrika_yukle


def rapor(sonuc: Sonuc) -> str:
    f = sonuc.fabrika
    satirlar = [
        f"{f.ad}: {len(f.makineler)} makine, {len(f.siparisler)} sipariş",
        "",
        f"{'Sipariş':<9}{'Ürün':<14}{'Öncelik':<9}{'Teslim':<8}{'Bitiş':<8}Durum",
    ]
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


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ayristirici = argparse.ArgumentParser(prog="reflow", description="Sanal fabrikayı çalıştırır")
    ayristirici.add_argument("fabrika", help="fabrika YAML dosyası")
    secenekler = ayristirici.parse_args()
    try:
        fabrika = fabrika_yukle(secenekler.fabrika)
    except (FabrikaHatasi, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    print(rapor(Simulasyon(fabrika).calistir()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
