"""Komut satırı.

python -m reflow fabrikalar/mobilya.yaml                       arızasız gün
python -m reflow fabrikalar/mobilya.yaml --ariza M1 09:00 60   M1 saat 09:00'da 60 dk bozulur
python -m reflow fabrikalar/mobilya.yaml --deney 500           500 rastgele senaryo

Arıza bir siparişi geciktirecekse plan için onay istenir. --onayla sormadan onaylar,
--konusma ajanların bütün mesajlarını gösterir.
"""

import argparse
import sys

from .ajanlar import Mesaj, Oneri
from .arizalar import Ariza
from .karsilastirma import Karsilastirma, deney, karsilastir
from .modeller import Fabrika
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


def deney_raporu(gecikmeler: list[tuple[float, float, float]]) -> str:
    adet = len(gecikmeler)
    sabit, kural, ajan = (sum(sutun) / adet for sutun in zip(*gecikmeler))
    satirlar = [
        f"{adet} rastgele senaryo, her birinde 2 arıza",
        "Ortalama ağırlıklı gecikme",
        f"  İlk plan     {sabit:.0f}",
        f"  Basit kural  {kural:.0f}",
        f"  Ajanlar      {ajan:.0f}",
        "",
        _kiyas("ilk plana", [(g[0], g[2]) for g in gecikmeler]),
        _kiyas("basit kurala", [(g[1], g[2]) for g in gecikmeler]),
    ]
    return "\n".join(satirlar)


def _kiyas(ad: str, ciftler: list[tuple[float, float]]) -> str:
    # Kayan nokta farkları kazanç veya kayıp sayılmasın.
    iyi = sum(ajan < diger - 1e-6 for diger, ajan in ciftler)
    kotu = sum(ajan > diger + 1e-6 for diger, ajan in ciftler)
    diger_toplam = sum(diger for diger, _ in ciftler)
    azalma = 1 - sum(ajan for _, ajan in ciftler) / diger_toplam if diger_toplam else 0
    return (
        f"Ajanlar {ad} göre: {iyi} daha iyi, {len(ciftler) - iyi - kotu} aynı, "
        f"{kotu} daha kötü; toplam gecikme %{azalma * 100:.0f} daha az"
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
    secenekler = ayristirici.parse_args()
    if secenekler.deney is not None and secenekler.deney < 1:
        ayristirici.error("--deney en az 1 olmalı")

    try:
        fabrika = fabrika_yukle(secenekler.fabrika)
        baslik = f"{fabrika.ad}: {len(fabrika.makineler)} makine, {len(fabrika.siparisler)} sipariş\n"
        if secenekler.deney:
            metin = deney_raporu(deney(fabrika, secenekler.deney))
        elif secenekler.ariza:
            arizalar = [_ariza_coz(fabrika, a) for a in secenekler.ariza]
            onay = (lambda oneri: True) if secenekler.onayla else _kullaniciya_sor
            k = karsilastir(fabrika, arizalar, onay)
            metin = f"{rapor(k.ajan)}\n\n{karsilastirma_raporu(k)}"
            if secenekler.konusma:
                metin = f"{konusma_raporu(fabrika, k.mesajlar)}\n\n{metin}"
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
