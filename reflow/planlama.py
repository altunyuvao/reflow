"""Atama kuralları: hazır bir iş hangi makineye gitsin?

Kural sıradan bir fonksiyondur; simülasyon hangi kuralın kullanıldığını bilmez.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .modeller import Is, Makine

if TYPE_CHECKING:
    from .simulasyon import Simulasyon, Sonuc

AtamaKurali = Callable[["Simulasyon", Is, list[Makine]], Makine]


def en_erken_biten(sim: Simulasyon, is_: Is, adaylar: list[Makine]) -> Makine:
    """İşi, elindekilerin ardından en erken bitirecek makineyi seçer."""
    return min(adaylar, key=lambda m: (sim.yeni_is_bitisi(is_, m), m.id))


def sabit_plan(ilk_plan: Sonuc) -> AtamaKurali:
    """Her işi, arızasız ilk planda yapıldığı makineye verir; arızaya tepki göstermez."""
    makineler = {(k.is_.siparis.id, k.is_.adim_no): k.makine for k in ilk_plan.kayitlar}
    return lambda sim, is_, adaylar: makineler[is_.siparis.id, is_.adim_no]
