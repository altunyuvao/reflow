"""Bir makinenin sıradaki işte bozulma olasılığını tahmin eder.

Sensörü olan makinede AI4I 2020 verisiyle eğitilmiş model (bkz. egitim.py), olmayanda
yalnızca son bakımdan beri geçen çalışma süresine bakan Weibull hesabı kullanılır.

Hiçbir tahmin her fabrikaya uymaz. `OgrenenTahmin` fabrikanın geçmiş günlerine bakar:
arızalar aşınmayla açıklanabiliyorsa modele güvenir, tamamen rastgeleyse bakım önermez.
"""

import json
import math
from collections.abc import Iterable
from dataclasses import astuple, dataclass
from functools import cache, partial
from pathlib import Path
from typing import Protocol

from .modeller import Makine, Sensor

MODEL = Path(__file__).parent / "veri" / "model.json"
TIPLER = {"L": 0.0, "M": 1.0, "H": 2.0}
EN_COK_ASINMA = 300  # veri setindeki en yüksek aşınma 253 dakika
SEKIL = 2.0  # Weibull: makine eskidikçe arıza olasılığı artar


class Tahmin(Protocol):
    def olasilik(self, makine: Makine, asinma: float, sure: float) -> float: ...


class RiskTahmini:
    def __init__(self):
        veri = json.loads(MODEL.read_text(encoding="utf-8"))
        self._taban, self._agaclar = veri["taban"], veri["agaclar"]
        self._egriler: dict[Sensor, list[float]] = {}

    def olasilik(self, makine: Makine, asinma: float, sure: float) -> float:
        """`asinma` dakika çalışmış makinenin, sürecek işi bitiremeden bozulma olasılığı."""
        if makine.sensor:
            son = min(round(asinma + sure), EN_COK_ASINMA)
            return self._egri(makine.sensor)[son]
        if makine.omur:
            olcek = makine.omur / math.gamma(1 + 1 / SEKIL)
            return 1 - math.exp((asinma / olcek) ** SEKIL - ((asinma + sure) / olcek) ** SEKIL)
        return 0.0

    def _egri(self, sensor: Sensor) -> list[float]:
        """Her aşınma dakikası için risk; model her işte yeniden çalışmasın diye saklanır."""
        if sensor not in self._egriler:
            tip, *olcumler = astuple(sensor)
            self._egriler[sensor] = [
                self._modelle([TIPLER[tip], *olcumler, a]) for a in range(EN_COK_ASINMA + 1)
            ]
        return self._egriler[sensor]

    def _modelle(self, satir: list[float]) -> float:
        toplam = self._taban
        for agac in self._agaclar:
            dugum = agac[0]
            while len(dugum) > 1:
                ozellik, esik, sol, sag = dugum
                dugum = agac[sol if satir[ozellik] <= esik else sag]
            toplam += dugum[0]
        return 1 / (1 + math.exp(-toplam))


@cache
def varsayilan_tahmin() -> RiskTahmini:
    return RiskTahmini()


@dataclass(frozen=True)
class Gozlem:
    """Geçmiş bir günde bir makinenin yaptığı tek iş."""

    makine: Makine
    asinma: float  # işe başlarken
    sure: float
    bozuldu: bool


# Sınanan açıklamalar: ya model aynen doğrudur, ya makine aşınarak bozulur ama ömrü
# modelin söylediğinden dağınıktır (Weibull: şekil, ömür çarpanı), ya da arıza rastgeledir.
DAGINIK = tuple((sekil, kat) for sekil in (1.5, 2.0, 3.0, 5.0) for kat in (0.7, 1.0, 1.4))
ONSEL_MODEL, ONSEL_DAGINIK, ONSEL_RASTGELE = 0.4, 0.4, 0.2
EN_AZ, EN_COK = 0.002, 0.998  # tek bir gözlem hiçbir açıklamayı tek başına silmesin


class OgrenenTahmin:
    def __init__(self, temel: Tahmin, gecmis: Iterable[Gozlem]):
        self._temel = temel
        self._omurler: dict[Sensor, float] = {}
        gecmis = tuple(gecmis)
        self._siklik = self._sikliklar(gecmis)

        aciklamalar = [
            (temel.olasilik, ONSEL_MODEL),
            *((partial(self._daginik, *a), ONSEL_DAGINIK / len(DAGINIK)) for a in DAGINIK),
            (self._rastgele, ONSEL_RASTGELE),
        ]
        puanlar = []
        for tahmin, onsel in aciklamalar:
            puan = math.log(onsel)
            for g in gecmis:
                p = min(EN_COK, max(EN_AZ, tahmin(g.makine, g.asinma, g.sure)))
                puan += math.log(p if g.bozuldu else 1 - p)
            puanlar.append(puan)
        en_iyi = max(puanlar)
        agirliklar = [math.exp(p - en_iyi) for p in puanlar]
        toplam = sum(agirliklar)
        self.rastgelelik = agirliklar[-1] / toplam
        self._karisim = [
            (a / toplam, tahmin)
            for a, (tahmin, _) in zip(agirliklar, aciklamalar)
            if a / toplam > 1e-3
        ]

    def olasilik(self, makine: Makine, asinma: float, sure: float) -> float:
        return sum(a * tahmin(makine, asinma, sure) for a, tahmin in self._karisim)

    def _sikliklar(self, gecmis: tuple[Gozlem, ...]) -> dict[str, float]:
        """Arıza rastgeleyse her makinenin dakikada bozulma olasılığı.

        Az arıza görülen makinede, ömrü kısa olanın daha sık bozulduğu varsayılır.
        """
        calisma: dict[str, float] = {}
        ariza: dict[str, int] = {}
        omur: dict[str, float] = {}
        for g in gecmis:
            kimlik = g.makine.id
            calisma[kimlik] = calisma.get(kimlik, 0.0) + g.sure
            ariza[kimlik] = ariza.get(kimlik, 0) + g.bozuldu
            omur[kimlik] = self._omur(g.makine)
        pay = sum(calisma[k] / omur[k] for k in omur if omur[k])
        kat = (sum(ariza.values()) + 0.5) / (pay + 0.5)
        return {
            k: (ariza[k] + 1) / (calisma[k] + omur[k] / kat) if omur[k] else 0.0 for k in omur
        }

    def _rastgele(self, makine: Makine, _asinma: float, sure: float) -> float:
        return 1 - math.exp(-self._siklik.get(makine.id, 0.0) * sure)

    def _daginik(
        self, sekil: float, kat: float, makine: Makine, asinma: float, sure: float
    ) -> float:
        omur = self._omur(makine)
        if not omur:
            return 0.0
        olcek = kat * omur / math.gamma(1 + 1 / sekil)
        return 1 - math.exp((asinma / olcek) ** sekil - ((asinma + sure) / olcek) ** sekil)

    def _omur(self, makine: Makine) -> float:
        """Modelin beklediği ömür: arızanın olasılıktan kesine döndüğü aşınma."""
        if not makine.sensor:
            return makine.omur or 0.0
        if makine.sensor not in self._omurler:
            riskli = (a for a in range(EN_COK_ASINMA + 1) if self._temel.olasilik(makine, a, 0) >= 0.5)
            self._omurler[makine.sensor] = next(riskli, float(EN_COK_ASINMA))
        return self._omurler[makine.sensor]
