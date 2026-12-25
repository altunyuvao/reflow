"""Aynı arızalarda ilk plana bağlı kalmak ile yeniden planlamayı karşılaştırır."""

from collections.abc import Iterable
from dataclasses import dataclass

from .arizalar import Ariza, rastgele_arizalar
from .modeller import Fabrika
from .planlama import sabit_plan
from .simulasyon import Simulasyon, Sonuc


@dataclass(frozen=True)
class Karsilastirma:
    arizalar: tuple[Ariza, ...]
    sabit: Sonuc  # her iş ilk plandaki makinesini bekler
    yeniden: Sonuc  # işler arızadan sonra yeniden dağıtılır


def karsilastir(fabrika: Fabrika, arizalar: Iterable[Ariza]) -> Karsilastirma:
    arizalar = tuple(arizalar)
    ilk_plan = Simulasyon(fabrika).calistir()
    return Karsilastirma(
        arizalar,
        Simulasyon(fabrika, sabit_plan(ilk_plan), arizalar).calistir(),
        Simulasyon(fabrika, arizalar=arizalar).calistir(),
    )


def deney(fabrika: Fabrika, adet: int) -> list[Karsilastirma]:
    """0'dan başlayan tohumlarla `adet` rastgele arıza senaryosu dener."""
    return [karsilastir(fabrika, rastgele_arizalar(fabrika, tohum)) for tohum in range(adet)]
