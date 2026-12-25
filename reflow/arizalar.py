"""Makine arızaları: elle verilen veya rastgele üretilen."""

import random
from dataclasses import dataclass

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
