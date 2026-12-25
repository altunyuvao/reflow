"""Bir makinenin sıradaki işte bozulma olasılığını tahmin eder.

Sensörü olan makinede AI4I 2020 verisiyle eğitilmiş model, olmayanda yalnızca
son bakımdan beri geçen çalışma süresine bakan Weibull hesabı kullanılır.
"""

import csv
import math
from dataclasses import astuple
from functools import cache
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

from .modeller import Makine, Sensor

VERI = Path(__file__).parent / "veri" / "ai4i2020.csv"
TIPLER = {"L": 0.0, "M": 1.0, "H": 2.0}
EN_COK_ASINMA = 300  # veri setindeki en yüksek aşınma 253 dakika
SEKIL = 2.0  # Weibull: makine eskidikçe arıza olasılığı artar


def veriyi_oku() -> tuple[np.ndarray, np.ndarray]:
    """Özellikler: tip, hava, proses, devir, tork, aşınma. Hedef: arıza var mı?"""
    with VERI.open(encoding="utf-8-sig", newline="") as dosya:
        satirlar = list(csv.DictReader(dosya))
    x = [
        [
            TIPLER[s["Type"]],
            float(s["Air temperature [K]"]),
            float(s["Process temperature [K]"]),
            float(s["Rotational speed [rpm]"]),
            float(s["Torque [Nm]"]),
            float(s["Tool wear [min]"]),
        ]
        for s in satirlar
    ]
    return np.array(x), np.array([int(s["Machine failure"]) for s in satirlar])


def model_olustur() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, random_state=0)


def modeli_degerlendir() -> dict[str, float]:
    """Verinin dörtte birini hiç göstermeden saklar ve onun üzerinde ölçer."""
    x, y = veriyi_oku()
    x_egitim, x_test, y_egitim, y_test = train_test_split(
        x, y, test_size=0.25, stratify=y, random_state=0
    )
    olasilik = model_olustur().fit(x_egitim, y_egitim).predict_proba(x_test)[:, 1]
    return {
        "test satırı": len(y_test),
        "gerçek arıza": int(y_test.sum()),
        "ortalama kesinlik": average_precision_score(y_test, olasilik),
        "yakalanan arıza oranı": recall_score(y_test, olasilik >= 0.5),
        "alarmların doğruluğu": precision_score(y_test, olasilik >= 0.5),
    }


class RiskTahmini:
    def __init__(self):
        self._model = model_olustur().fit(*veriyi_oku())
        self._egriler: dict[Sensor, np.ndarray] = {}

    def olasilik(self, makine: Makine, asinma: float, sure: float) -> float:
        """`asinma` dakika çalışmış makinenin, sürecek işi bitiremeden bozulma olasılığı."""
        if makine.sensor:
            son = min(round(asinma + sure), EN_COK_ASINMA)
            return float(self._egri(makine.sensor)[son])
        if makine.omur:
            olcek = makine.omur / math.gamma(1 + 1 / SEKIL)
            return 1 - math.exp((asinma / olcek) ** SEKIL - ((asinma + sure) / olcek) ** SEKIL)
        return 0.0

    def _egri(self, sensor: Sensor) -> np.ndarray:
        """Her aşınma dakikası için risk; model her işte yeniden çalışmasın diye saklanır."""
        if sensor not in self._egriler:
            tip, *olcumler = astuple(sensor)
            satirlar = [[TIPLER[tip], *olcumler, a] for a in range(EN_COK_ASINMA + 1)]
            self._egriler[sensor] = self._model.predict_proba(np.array(satirlar))[:, 1]
        return self._egriler[sensor]


@cache
def varsayilan_tahmin() -> RiskTahmini:
    """Model süreç başına bir kez eğitilir."""
    return RiskTahmini()
