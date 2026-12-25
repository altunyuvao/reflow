"""Fabrikayı tanımlayan veri modelleri.

Bütün zamanlar, fabrikanın açılışından itibaren geçen dakikadır.
Modeller hangi sektörde olduğumuzu bilmez: bir makine yalnızca yapabildiği
işlemlerle, bir ürün yalnızca geçmesi gereken adımlarla tanımlanır.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Makine:
    id: str
    ad: str
    hizlar: dict[str, float]  # işlem adı -> hız (1.0 normal, 2.0 iki kat hızlı)

    def yapabilir_mi(self, islem: str) -> bool:
        return islem in self.hizlar


@dataclass(frozen=True)
class Adim:
    islem: str
    sure: float  # hızı 1.0 olan makinedeki süre


@dataclass(frozen=True)
class Urun:
    ad: str
    adimlar: tuple[Adim, ...]


@dataclass(frozen=True)
class Siparis:
    id: str
    urun: Urun
    teslim: float
    oncelik: int  # 1 normal, 2 önemli, 3 acil


@dataclass(frozen=True)
class Is:
    """Bir siparişin tek bir adımı. Makinelere dağıtılan birim budur."""

    siparis: Siparis
    adim_no: int

    @property
    def adim(self) -> Adim:
        return self.siparis.urun.adimlar[self.adim_no]

    @property
    def sonraki(self) -> "Is | None":
        if self.adim_no + 1 < len(self.siparis.urun.adimlar):
            return Is(self.siparis, self.adim_no + 1)
        return None

    def sure(self, makine: Makine) -> float:
        return self.adim.sure / makine.hizlar[self.adim.islem]


@dataclass(frozen=True)
class Fabrika:
    ad: str
    acilis: int  # gece yarısından itibaren dakika
    makineler: tuple[Makine, ...]
    siparisler: tuple[Siparis, ...]

    def uygun_makineler(self, islem: str) -> list[Makine]:
        return [m for m in self.makineler if m.yapabilir_mi(islem)]

    def saat(self, dakika: float) -> str:
        """Simülasyon dakikasını duvar saatine çevirir: 90 -> '09:30'."""
        toplam = self.acilis + round(dakika)
        gun, kalan = divmod(toplam, 24 * 60)
        metin = f"{kalan // 60:02d}:{kalan % 60:02d}"
        return f"{metin} (+{gun} gün)" if gun else metin
