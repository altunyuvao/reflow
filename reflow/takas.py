"""Takas turu: siparişler sıralarını ve makinelerini değiştirerek planı iyileştirir.

Her denemede bir sipariş ajanı ya sıradaki yerini ya da bir adımının makinesini
değiştirmeyi önerir ve öneri hızlı hesapla denenir (bkz. hizli.py). Başta biraz kötüleştiren
takaslara da izin verilir ki arama ilk bulduğu yerde takılmasın (benzetimli tavlama).
Deneme sayısı ve rastgelelik sabittir: aynı durumda hep aynı plan çıkar.

Gecikmesi yakın planlardan, siparişlere teslimden önce pay bırakan seçilir: sonraki
arıza veya acil sipariş, son dakikaya kalmış siparişleri geciktirir.
"""

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .hizli import HizliHesap
from .modeller import Fabrika, Is, Siparis
from .simulasyon import Durum, Plan, Simulasyon, Sonuc, sira_anahtari

TAKAS_DENEMESI = 4000
PAY = 30.0  # teslimden önce bırakılmak istenen dakika
PAY_AGIRLIGI = 0.05  # payın eksik her dakikası, bir dakika gecikmenin yüzde kaçı sayılır
FARK = 1e-6  # kayan nokta hatalarını gerçek fark saymamak için
BOZULMA_DENEMESI = 200  # ürün bozan planlar yavaş hesaplanır, bundan sonrakiler elenir
ILK_SICAKLIK, SON_SICAKLIK = 0.05, 0.002  # başlangıçtaki gecikmenin oranı olarak


@dataclass(frozen=True)
class TakasSonucu:
    deneme: int
    takaslar: tuple[tuple[str, str, float], ...]  # (sipariş, öneri, gecikmedeki azalma)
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

    def simule_et(sira: list[str], makineler: dict) -> Sonuc:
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

    kalan_bozulma = BOZULMA_DENEMESI
    hesap = HizliHesap(fabrika, siradaki, set(makineler))

    def dene(sira: list[str], makineler: dict) -> tuple[float, float, dict[str, float]]:
        """(puan, ağırlıklı gecikme, sipariş bitişleri)"""
        nonlocal kalan_bozulma
        bitis = hesap.dene({s: yer for yer, s in enumerate(sira)}, makineler)
        if bitis is None:  # bir ürün beklerken bozuluyor
            if not kalan_bozulma:
                return math.inf, math.inf, {}
            kalan_bozulma -= 1
            sonuc = simule_et(sira, makineler)
            bitis = {s: sonuc.bitis(siparisler[s]) for s in sira}
            gecikme = sonuc.agirlikli_gecikme
        else:
            gecikme = hesap.puan(bitis)
        return gecikme + sum(_pay_cezasi(siparisler[s], bitis[s]) for s in sira), gecikme, bitis

    ilk_gecikme = en_iyi_gecikme = tahmin.agirlikli_gecikme
    bitis = {s: tahmin.bitis(siparisler[s]) for s in sira}
    puan = ilk_gecikme + sum(_pay_cezasi(siparisler[s], b) for s, b in bitis.items())
    en_iyi_puan = baslangic = puan
    en_iyi_plan = None
    takaslar = []
    adimlar = list(secenekler)
    deneme = 0
    alt_sinir = _alt_sinir(fabrika, durum, set(makineler))
    while deneme < en_cok and en_iyi_puan > alt_sinir + FARK:
        deneme += 1
        yeni_sira, yeni_makineler = sira, makineler
        zar = rastgele.random()
        if adimlar and zar < 0.4:
            adim = rastgele.choice(adimlar)
            hedef = rastgele.choice([m for m in secenekler[adim] if m != makineler[adim]])
            yeni_makineler = {**makineler, adim: hedef}
            kimlik = adim[0]
            oneri = f"{siparisler[kimlik].urun.adimlar[adim[1]].islem} işim {hedef} makinesine geçsin"
        elif len(sira) > 1:
            geciken = [s for s in sira if bitis[s] > siparisler[s].teslim + FARK]
            kimlik = rastgele.choice(geciken if geciken and rastgele.random() < 0.6 else sira)
            eski = sira.index(kimlik)
            yer = rastgele.choice([i for i in range(len(sira)) if i != eski])
            if zar < 0.6:  # iki sipariş yer değiştirir
                yeni_sira = sira.copy()
                yeni_sira[eski], yeni_sira[yer] = sira[yer], kimlik
                oneri = f"{sira[yer]} siparişiyle yer değiştireyim"
            else:
                yeni_sira = [s for s in sira if s != kimlik]
                yeni_sira.insert(yer, kimlik)
                oneri = (
                    f"{yeni_sira[yer + 1]} siparişinin önüne geçeyim"
                    if yer < eski
                    else f"{yeni_sira[yer - 1]} siparişinin arkasına geçeyim"
                )
        else:
            break

        yeni_puan, gecikme, yeni_bitis = dene(yeni_sira, yeni_makineler)
        kayip = yeni_puan - puan
        oran = ILK_SICAKLIK * (SON_SICAKLIK / ILK_SICAKLIK) ** (deneme / en_cok)
        if kayip > 0 and rastgele.random() >= math.exp(-kayip / (oran * baslangic)):
            continue
        sira, makineler, puan, bitis = yeni_sira, yeni_makineler, yeni_puan, yeni_bitis
        if puan < en_iyi_puan - FARK and gecikme <= ilk_gecikme + FARK:
            takaslar.append((kimlik, oneri, en_iyi_gecikme - gecikme))
            en_iyi_puan, en_iyi_gecikme, en_iyi_plan = puan, gecikme, (sira, makineler)

    if en_iyi_plan is not None:
        en_iyi = simule_et(*en_iyi_plan)
        if en_iyi.agirlikli_gecikme > ilk_gecikme + FARK:
            en_iyi_plan = None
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


def _pay_cezasi(siparis: Siparis, bitis: float) -> float:
    return PAY_AGIRLIGI * max(0.0, bitis - siparis.teslim + PAY) * siparis.oncelik


def _alt_sinir(fabrika: Fabrika, durum: Durum, kalan: set[tuple[str, int]]) -> float:
    """Hiç sıra beklenmese bile oluşacak puan. Buna ulaşan plan daha iyileştirilemez."""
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
        if any((s.id, no) in kalan for no in range(len(s.urun.adimlar))):
            toplam += _pay_cezasi(s, max(bitisler))
    return toplam
