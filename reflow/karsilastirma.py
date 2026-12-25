"""Aynı arızalarda üç yöntemi karşılaştırır: ilk plan, basit kural ve ajanlar."""

import os
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

from .ajanlar import Koordinator, Mesaj, Onay
from .arizalar import Ariza, rastgele_arizalar
from .modeller import Fabrika
from .planlama import sabit_plan
from .simulasyon import Simulasyon, Sonuc


@dataclass(frozen=True)
class Karsilastirma:
    arizalar: tuple[Ariza, ...]
    sabit: Sonuc  # her iş ilk plandaki makinesini bekler
    kural: Sonuc  # etkilenen işler tek tek en erken bitiren makineye gider
    ajan: Sonuc  # ajanlar pazarlık eder
    mesajlar: tuple[Mesaj, ...]


def karsilastir(
    fabrika: Fabrika, arizalar: Iterable[Ariza], onay: Onay = lambda oneri: True
) -> Karsilastirma:
    arizalar = tuple(arizalar)
    ilk_plan = Simulasyon(fabrika).calistir()
    koordinator = Koordinator(fabrika, onay)
    return Karsilastirma(
        arizalar,
        Simulasyon(fabrika, sabit_plan(ilk_plan), arizalar).calistir(),
        Simulasyon(fabrika, arizalar=arizalar).calistir(),
        Simulasyon(fabrika, arizalar=arizalar, yonetici=koordinator).calistir(),
        tuple(koordinator.mesajlar),
    )


def deney(fabrika: Fabrika, adet: int) -> list[tuple[float, float, float]]:
    """0'dan başlayan tohumlarla `adet` rastgele senaryonun ağırlıklı gecikmeleri.

    Her demet (ilk plan, basit kural, ajanlar) sırasındadır; önerilen planlar
    otomatik onaylanır. Senaryolar birbirinden bağımsız olduğu için paralel çalışır.
    """
    isci = min(8, os.cpu_count() or 1)
    with ProcessPoolExecutor(isci) as havuz:
        return list(havuz.map(partial(_senaryo, fabrika), range(adet), chunksize=5))


def _senaryo(fabrika: Fabrika, tohum: int) -> tuple[float, float, float]:
    k = karsilastir(fabrika, rastgele_arizalar(fabrika, tohum))
    return tuple(s.agirlikli_gecikme for s in (k.sabit, k.kural, k.ajan))
