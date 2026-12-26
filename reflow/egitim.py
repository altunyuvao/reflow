"""Arıza modelini AI4I 2020 verisiyle eğitir ve ölçer.

`python -m reflow.egitim` modeli veri/model.json dosyasına yazar. Program çalışırken
yalnızca o dosyayı okur; scikit-learn sadece burada gerekir.
"""

import csv
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

from .tahmin import MODEL, TIPLER

VERI = Path(__file__).parent / "veri" / "ai4i2020.csv"


def veriyi_oku() -> tuple[np.ndarray, np.ndarray]:
    """Özellikler: tip, hava, proses, devir, tork, aşınma. Hedef: arıza var mı?"""
    with VERI.open(encoding="utf-8-sig", newline="") as dosya:
        satirlar = list(csv.DictReader(dosya))
    sutunlar = [
        "Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
        "Torque [Nm]", "Tool wear [min]",
    ]
    x = [[TIPLER[s["Type"]], *(float(s[ad]) for ad in sutunlar)] for s in satirlar]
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


def disa_aktar(model: HistGradientBoostingClassifier) -> dict:
    """Ağaçları sade listelere çevirir: yaprak [değer], dal [özellik, eşik, sol, sağ]."""
    agaclar = []
    for (tahminci,) in model._predictors:
        agaclar.append([
            [float(d["value"])] if d["is_leaf"]
            else [int(d["feature_idx"]), float(d["num_threshold"]), int(d["left"]), int(d["right"])]
            for d in tahminci.nodes
        ])
    return {"taban": float(model._baseline_prediction[0, 0]), "agaclar": agaclar}


if __name__ == "__main__":
    for ad, deger in modeli_degerlendir().items():
        print(f"{ad}: {deger:.3g}")
    veri = disa_aktar(model_olustur().fit(*veriyi_oku()))
    MODEL.write_text(json.dumps(veri, separators=(",", ":")), encoding="utf-8")
    print(f"Yazıldı: {MODEL}")
