"""Makine arızaları: elle verilen veya rastgele üretilen."""

import math
import random
from dataclasses import dataclass, replace

from .modeller import Fabrika


@dataclass(frozen=True)
class Ariza:
    makine_id: str
    baslangic: float
    sure: float  # tamir süresi, dakika

    def __post_init__(self):
        if self.baslangic < 0 or self.sure <= 0:
            raise ValueError("Arıza açılıştan önce başlayamaz ve süresi sıfırdan büyük olmalı")


@dataclass(frozen=True)
class Uzama:
    """Süren bir tamirin beklenenden uzun süreceği o anda öğrenilir."""

    makine_id: str
    zaman: float
    sure: float  # eklenen dakika


def rastgele_arizalar(fabrika: Fabrika, tohum: int, adet: int = 2) -> tuple[Ariza, ...]:
    """Aynı tohum her zaman aynı arızaları üretir, böylece deneyler tekrarlanabilir."""
    rastgele = random.Random(tohum)
    son_teslim = int(max(s.teslim for s in fabrika.siparisler))
    arizalar = [
        Ariza(
            rastgele.choice(fabrika.makineler).id,
            rastgele.randint(0, son_teslim),
            rastgele.randint(30, 120),
        )
        for _ in range(adet)
    ]
    return tuple(sorted(arizalar, key=lambda a: (a.baslangic, a.makine_id)))


# AI4I 2020 belgesindeki kurallar: aşınma x tork bu sınırı aşınca makine zorlanıp
# bozulur; ayrıca takımlar 200-240 dakika aşınınca 120'de 51 olasılıkla kırılır.
ZORLANMA_SINIRI = {"L": 11_000, "M": 12_000, "H": 13_000}
KIRILMA_OLASILIGI = 51 / 120


def gercek_omurler(fabrika: Fabrika, tohum: int) -> dict[str, float]:
    """Makinelerin gerçekte hangi aşınmada bozulacağı. Ajanlar bunu görmez."""
    rastgele = random.Random(tohum)
    omurler = {}
    for m in fabrika.makineler:
        # Her makine aynı sayıda rastgele sayı çeker: biri değişince ötekiler değişmez.
        kirilir, kirilma, u = rastgele.random(), rastgele.uniform(200, 240), rastgele.random()
        if m.sensor:
            omur = ZORLANMA_SINIRI[m.sensor.tip] / m.sensor.tork
            if kirilir < KIRILMA_OLASILIGI:
                omur = min(omur, kirilma)
        elif m.omur:
            olcek = m.omur / math.gamma(1.5)  # şekli 2 olan Weibull
            omur = olcek * math.sqrt((m.asinma / olcek) ** 2 - math.log(1 - u))
        else:
            continue
        omurler[m.id] = max(omur, m.asinma)
    return omurler


# Bakım ajanı, eğitildiği kurallara uymayan arızalarla da sınanır.
DUNYALAR = {
    "bilinen": "Modelin öğrendiği kurallar",
    "kaymis": "Ömürler tahminden çok farklı",
    "rastgele": "Aşınmayla ilgisiz arızalar",
}
ORNEK_SABAH = 40
KAYMA = 0.6  # kalan ömür exp(N(0, 0.6)) ile çarpılır: çoğu gün 0,5 ile 2 kat arası


def gunun_arizalari(
    fabrika: Fabrika, tohum: int, dunya: str = "bilinen"
) -> tuple[dict[str, float], tuple[Ariza, ...]]:
    """(aşınma ömürleri, belirli andaki arızalar). Ajanlar ikisini de görmez."""
    omurler = gercek_omurler(fabrika, tohum)
    if dunya == "bilinen":
        return omurler, ()
    rastgele = random.Random(f"{dunya}-{tohum}")
    if dunya == "kaymis":
        return {
            m.id: m.asinma + (omurler[m.id] - m.asinma) * math.exp(rastgele.gauss(0, KAYMA))
            for m in fabrika.makineler
            if m.id in omurler
        }, ()
    # Bakım bu arızaları önleyemez: ortalama aynı sıklıkta ama tamamen rastgele olurlar.
    # Sıklık bugünkü aşınmadan değil, birçok sabahın ortalamasından gelir.
    kalan = dict.fromkeys(omurler, 0.0)
    for no in range(ORNEK_SABAH):
        sabah = rastgele_sabah(fabrika, no)
        asinmalar = {m.id: m.asinma for m in sabah.makineler}
        for kimlik, omur in gercek_omurler(sabah, no).items():
            kalan[kimlik] += (omur - asinmalar[kimlik]) / ORNEK_SABAH
    son = 2 * max(s.teslim for s in fabrika.siparisler)
    arizalar = []
    for m in fabrika.makineler:
        if m.id not in omurler:
            continue
        an = 0.0  # tamir edilen makine de aynı olasılıkla yeniden bozulabilir
        while (an := an + rastgele.expovariate(1 / max(1.0, kalan[m.id]))) < son:
            arizalar.append(Ariza(m.id, an, m.tamir_suresi))
    return {}, tuple(arizalar)


def rastgele_sabah(fabrika: Fabrika, tohum: int) -> Fabrika:
    """Aynı fabrikanın farklı bir günü: makineler farklı aşınma ve torkla açılır.

    Güç 9000 W'ın altında tutulur; veri setinde bunun üstü aşınmadan bağımsız bir
    arıza nedenidir ve burada canlandırılmaz.
    """
    rastgele = random.Random(tohum)
    makineler = []
    for m in fabrika.makineler:
        oran, sapma = rastgele.random(), rastgele.gauss(0, 3)
        if m.sensor:
            en_cok = 8_900 / (m.sensor.devir * 2 * math.pi / 60)
            sensor = replace(m.sensor, tork=min(en_cok, max(25.0, m.sensor.tork + sapma)))
            sinir = min(200.0, ZORLANMA_SINIRI[sensor.tip] / sensor.tork)
            m = replace(m, sensor=sensor, asinma=round(oran * sinir))
        elif m.omur:
            m = replace(m, asinma=round(oran * m.omur))
        makineler.append(m)
    return replace(fabrika, makineler=tuple(makineler))
