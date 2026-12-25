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
