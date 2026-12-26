"""Yöntemleri aynı günlerde karşılaştıran deneyler."""

import os
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

from .ajanlar import Koordinator, Mesaj, Onay
from .arizalar import Ariza, gunun_arizalari, rastgele_arizalar, rastgele_sabah
from .modeller import Fabrika
from .planlama import sabit_plan
from .simulasyon import Simulasyon, Sonuc
from .takas import TAKAS_DENEMESI
from .tahmin import RiskTahmini, varsayilan_tahmin


@dataclass(frozen=True)
class Karsilastirma:
    arizalar: tuple[Ariza, ...]
    sabit: Sonuc  # her iş ilk plandaki makinesini bekler
    kural: Sonuc  # etkilenen işler tek tek en erken bitiren makineye gider
    ajan: Sonuc  # ajanlar pazarlık eder
    mesajlar: tuple[Mesaj, ...]


def karsilastir(
    fabrika: Fabrika,
    arizalar: Iterable[Ariza],
    onay: Onay = lambda oneri: True,
    takas: int = TAKAS_DENEMESI,
) -> Karsilastirma:
    arizalar = tuple(arizalar)
    ilk_plan = Simulasyon(fabrika).calistir()
    koordinator = Koordinator(fabrika, onay, takas=takas)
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
    return _paralel(partial(_senaryo, fabrika), adet)


def _paralel(senaryo, adet: int) -> list:
    isci = min(8, os.cpu_count() or 1)
    with ProcessPoolExecutor(isci) as havuz:
        return list(havuz.map(senaryo, range(adet), chunksize=max(1, min(5, adet // isci))))


def _senaryo(fabrika: Fabrika, tohum: int) -> tuple[float, float, float]:
    k = karsilastir(fabrika, rastgele_arizalar(fabrika, tohum))
    return tuple(s.agirlikli_gecikme for s in (k.sabit, k.kural, k.ajan))


@dataclass(frozen=True)
class GunOzeti:
    gecikme: float
    ariza: int
    bakim: int


def bakim_deneyi(
    fabrika: Fabrika, adet: int, dunya: str = "bilinen"
) -> list[tuple[GunOzeti, GunOzeti]]:
    """Bakım ajanı olmadan ve onunla geçen günler; `dunya` için bkz. arizalar.DUNYALAR."""
    return _paralel(partial(_bakim_senaryosu, fabrika, varsayilan_tahmin(), dunya), adet)


def _bakim_senaryosu(
    fabrika: Fabrika, tahmin: RiskTahmini, dunya: str, tohum: int
) -> tuple[GunOzeti, GunOzeti]:
    fabrika = rastgele_sabah(fabrika, tohum)
    omurler, arizalar = gunun_arizalari(fabrika, tohum, dunya)
    return tuple(
        _ozetle(
            Simulasyon(
                fabrika, arizalar=arizalar, yonetici=Koordinator(fabrika, risk=r), omurler=omurler
            )
        )
        for r in (None, tahmin)
    )


def _ozetle(simulasyon: Simulasyon) -> GunOzeti:
    sonuc = simulasyon.calistir()
    # Son iş bittikten sonraki arızalar güne dahil değildir.
    duruslar = [d for d in sonuc.duruslar if d.baslangic < sonuc.toplam_sure]
    bakim = sum(d.bakim for d in duruslar)
    return GunOzeti(sonuc.agirlikli_gecikme, len(duruslar) - bakim, bakim)
