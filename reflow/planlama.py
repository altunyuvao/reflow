"""Atama kuralları: hazır bir iş hangi makineye gitsin?

Kural sıradan bir fonksiyondur; simülasyon hangi kuralın kullanıldığını bilmez.
Ajanlar da ileride aynı yere takılacak.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .modeller import Is, Makine

if TYPE_CHECKING:
    from .simulasyon import Simulasyon

AtamaKurali = Callable[["Simulasyon", Is, list[Makine]], Makine]


def en_erken_biten(sim: Simulasyon, is_: Is, adaylar: list[Makine]) -> Makine:
    """İşi, elindekilerin ardından en erken bitirecek makineyi seçer."""
    return min(adaylar, key=lambda m: (sim.kalan_yuk(m) + is_.sure(m), m.id))
