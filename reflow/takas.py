"""Takas turu: siparişler sıralarını ve makinelerini değiştirerek planı iyileştirir.

Her denemede bir sipariş ajanı ya sıradaki yerini ya da bir adımının makinesini
değiştirmeyi önerir ve öneri fabrikanın kopyasında denenir. Başta biraz kötüleştiren
takaslara da izin verilir ki arama ilk bulduğu yerde takılmasın (benzetimli tavlama).
Deneme sayısı ve rastgelelik sabittir: aynı durumda hep aynı plan çıkar.
"""

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .modeller import Fabrika, Is
from .simulasyon import Durum, Plan, Simulasyon, Sonuc, sira_anahtari

TAKAS_DENEMESI = 500
FARK = 1e-6  # kayan nokta hatalarını gerçek fark saymamak için
ILK_SICAKLIK, SON_SICAKLIK = 0.05, 0.002  # başlangıçtaki gecikmenin oranı olarak


@dataclass(frozen=True)
class TakasSonucu:
    deneme: int
    takaslar: tuple[tuple[str, str, float], ...]  # (sipariş, öneri, kazanç)
    plan: Plan | None = None  # daha iyisi bulunamadıysa None
    tahmin: Sonuc | None = None


def yerlestir(durum: Durum, atamalar: Mapping[Is, str]) -> Durum:
    """İşleri atandıkları makinelerin kuyruğuna taşır; asıl durumu değiştirmez."""
    kuyruklar = {
        kimlik: [i for i in m.kuyruk if i not in atamalar] for kimlik, m in durum.makineler.items()
    }
    for is_, kimlik in atamalar.items():
        kuyruklar[kimlik].append(is_)
    return replace(
        durum,
        makineler={
            k: replace(m, kuyruk=tuple(kuyruklar[k])) for k, m in durum.makineler.items()
        },
    )


def takas_et(
    fabrika: Fabrika, durum: Durum, plan: Plan, tahmin: Sonuc, en_cok: int
) -> TakasSonucu:
    rastgele = random.Random(0)
    siradaki = yerlestir(durum, plan.atamalar)
    eski_yer = {i: k for k, m in siradaki.makineler.items() for i in m.kuyruk}
    bekleyen = {(i.siparis.id, i.adim_no): i for i in eski_yer}
    baslamis = {(k.is_.siparis.id, k.is_.adim_no) for k in durum.kayitlar} | {
        (m.aktif.siparis.id, m.aktif.adim_no) for m in durum.makineler.values() if m.aktif
    }

    # Kalan her adımın makinesi ve siparişlerin sırası, başlangıç planındaki gibi.
    makineler = {}
    secenekler = {}
    for k in tahmin.kayitlar:
        adim = k.is_.siparis.id, k.is_.adim_no
        if adim in bekleyen or adim not in baslamis:
            makineler[adim] = eski_yer[bekleyen[adim]] if adim in bekleyen else k.makine.id
            uygun = [m.id for m in fabrika.uygun_makineler(k.is_.adim.islem)]
            if len(uygun) > 1:
                secenekler[adim] = uygun
    kalanlar = {kimlik for kimlik, _ in makineler}
    siparisler = {s.id: s for s in fabrika.siparisler}
    sira = sorted(kalanlar, key=lambda s: sira_anahtari(Is(siparisler[s], 0), plan.one_alinan))
    if not sira:
        return TakasSonucu(0, ())

    def dene(sira: list[str], makineler: dict) -> Sonuc:
        kuyruklar = {k: [] for k in durum.makineler}
        for adim, is_ in bekleyen.items():
            kuyruklar[makineler[adim]].append(is_)
        yeni = replace(
            siradaki,
            makineler={
                k: replace(m, kuyruk=tuple(kuyruklar[k])) for k, m in siradaki.makineler.items()
            },
            one_alinan={s: yer for yer, s in enumerate(sira)},
            rotalar={a: m for a, m in makineler.items() if a not in bekleyen},
        )
        return Simulasyon(fabrika, durum=yeni).calistir()

    son = en_iyi = tahmin
    en_iyi_plan = None
    takaslar = []
    baslangic = tahmin.agirlikli_gecikme
    adimlar = list(secenekler)
    deneme = 0
    alt_sinir = _alt_sinir(fabrika, durum, set(makineler))
    while deneme < en_cok and en_iyi.agirlikli_gecikme > alt_sinir + FARK:
        deneme += 1
        yeni_sira, yeni_makineler = sira, makineler
        geciken = [s for s in sira if son.gecikme(siparisler[s]) > FARK]
        if adimlar and rastgele.random() < 0.4:
            adim = rastgele.choice(adimlar)
            hedef = rastgele.choice([m for m in secenekler[adim] if m != makineler[adim]])
            yeni_makineler = {**makineler, adim: hedef}
            kimlik = adim[0]
            oneri = f"{siparisler[kimlik].urun.adimlar[adim[1]].islem} işim {hedef} makinesine geçsin"
        elif len(sira) > 1:
            kimlik = rastgele.choice(geciken if geciken and rastgele.random() < 0.6 else sira)
            eski = sira.index(kimlik)
            yer = rastgele.choice([i for i in range(len(sira)) if i != eski])
            yeni_sira = [s for s in sira if s != kimlik]
            yeni_sira.insert(yer, kimlik)
            oneri = (
                f"{yeni_sira[yer + 1]} siparişinin önüne geçeyim"
                if yer < eski
                else f"{yeni_sira[yer - 1]} siparişinin arkasına geçeyim"
            )
        else:
            break

        sonuc = dene(yeni_sira, yeni_makineler)
        kayip = sonuc.agirlikli_gecikme - son.agirlikli_gecikme
        oran = ILK_SICAKLIK * (SON_SICAKLIK / ILK_SICAKLIK) ** (deneme / en_cok)
        if kayip > 0 and rastgele.random() >= math.exp(-kayip / (oran * baslangic)):
            continue
        sira, makineler, son = yeni_sira, yeni_makineler, sonuc
        kazanc = en_iyi.agirlikli_gecikme - sonuc.agirlikli_gecikme
        if kazanc > FARK:
            takaslar.append((kimlik, oneri, kazanc))
            en_iyi, en_iyi_plan = sonuc, (sira, makineler)

    if en_iyi_plan is None:
        return TakasSonucu(deneme, ())
    sira, makineler = en_iyi_plan
    asil_yer = {i: k for k, m in durum.makineler.items() for i in m.kuyruk}
    atamalar = {
        i: makineler[a] for a, i in bekleyen.items() if asil_yer.get(i) != makineler[a]
    }
    yeni_plan = Plan(
        atamalar,
        {s: yer for yer, s in enumerate(sira)},
        {a: m for a, m in makineler.items() if a not in bekleyen},
    )
    return TakasSonucu(deneme, tuple(takaslar), yeni_plan, en_iyi)


def _alt_sinir(fabrika: Fabrika, durum: Durum, kalan: set[tuple[str, int]]) -> float:
    """Hiç sıra beklenmese bile oluşacak gecikme. Buna ulaşan plan daha iyileştirilemez."""
    bitmis = {(k.is_.siparis.id, k.is_.adim_no): k.bitis for k in durum.kayitlar}
    for m in durum.makineler.values():
        if m.aktif:
            bitmis[m.aktif.siparis.id, m.aktif.adim_no] = m.mesgul_bitis
    toplam = 0.0
    for s in fabrika.siparisler:
        bitisler: list[float] = []
        for no, adim in enumerate(s.urun.adimlar):
            if (s.id, no) not in kalan:
                bitisler.append(bitmis.get((s.id, no), 0.0))
                continue
            is_ = Is(s, no)
            en_kisa = min(is_.sure(m) for m in fabrika.uygun_makineler(adim.islem))
            # Akan üründe önceki adımın bitişi beklenmez.
            hazir = 0.0 if adim.akis else max((bitisler[o] for o in adim.onceki), default=0.0)
            bitisler.append(max(durum.zaman, hazir) + en_kisa)
        toplam += max(0.0, max(bitisler) - s.teslim) * s.oncelik
    return toplam
