"""Fabrikayı tanımlayan veri modelleri.

Bütün zamanlar, fabrikanın açılışından itibaren geçen dakikadır.
Modeller hangi sektörde olduğumuzu bilmez: bir makine yalnızca yapabildiği
işlemlerle, bir ürün yalnızca geçmesi gereken adımlarla tanımlanır. Adımlar bir
zincir olabilir veya ayrı yapılan parçalar bir montaj adımında birleşebilir.
"""

from dataclasses import dataclass, field
from functools import cached_property


@dataclass(frozen=True)
class Sensor:
    """Arıza modelinin kullandığı ölçümler (AI4I 2020 sütunları)."""

    tip: str  # L, M veya H: düşük, orta, yüksek kalite
    hava: float  # K
    proses: float  # K
    devir: float  # dakikadaki devir
    tork: float  # Nm


@dataclass(frozen=True)
class Makine:
    id: str
    ad: str
    hizlar: dict[str, float]  # işlem adı -> hız (1.0 normal, 2.0 iki kat hızlı)
    hazirlik: dict[str, float] = field(default_factory=dict)  # ürün değişince ayar süresi
    sensor: Sensor | None = None
    omur: float | None = None  # sensörü yoksa: arızalar arası ortalama çalışma dakikası
    asinma: float = 0.0  # açılışta, son bakımdan beri çalışılan dakika
    bakim_suresi: float = 15.0
    tamir_suresi: float = 60.0

    def yapabilir_mi(self, islem: str) -> bool:
        return islem in self.hizlar


@dataclass(frozen=True)
class Adim:
    islem: str
    sure: float  # hızı 1.0 olan makinedeki süre
    en_cok_bekleme: float | None = None  # önceki adımdan sonra; aşılırsa ürün bozulur
    onceki: tuple[int, ...] = ()  # başlamadan önce bitmesi gereken adımlar
    akis: float | None = None  # sürekli akış: önceki adım başladıktan bu kadar dk sonra başlar


@dataclass(frozen=True)
class Urun:
    ad: str
    adimlar: tuple[Adim, ...]  # her adım, `onceki` adımlarından sonra gelir

    @cached_property
    def ilk_adimlar(self) -> tuple[int, ...]:
        return tuple(no for no, a in enumerate(self.adimlar) if not a.onceki)

    @cached_property
    def sonrakiler(self) -> tuple[tuple[int, ...], ...]:
        return tuple(
            tuple(s for s, a in enumerate(self.adimlar) if no in a.onceki)
            for no in range(len(self.adimlar))
        )


@dataclass(frozen=True)
class Siparis:
    id: str
    urun: Urun
    teslim: float
    oncelik: int  # 1 normal, 2 önemli, 3 acil
    gelis: float = 0.0  # gün içinde gelen siparişte, fabrikanın onu öğrendiği an


@dataclass(frozen=True)
class Is:
    """Bir siparişin tek bir adımı. Makinelere dağıtılan birim budur."""

    siparis: Siparis
    adim_no: int
    deneme: int = 0  # ürün bozulup baştan yapılırsa artar
    hazir: float = 0.0  # önceki adımın bittiği an

    @property
    def adim(self) -> Adim:
        return self.siparis.urun.adimlar[self.adim_no]

    def bozuldu_mu(self, zaman: float) -> bool:
        sinir = self.adim.en_cok_bekleme
        return bool(self.adim.onceki) and sinir is not None and zaman - self.hazir > sinir + 1e-9

    def sure(self, makine: Makine) -> float:
        return self.adim.sure / makine.hizlar[self.adim.islem]

    def hazirlik(self, makine: Makine, son_urun: str | None) -> float:
        """Makine en son başka bir ürün yaptıysa gereken ayar süresi."""
        if son_urun in (None, self.siparis.urun.ad):
            return 0.0
        return makine.hazirlik.get(self.adim.islem, 0.0)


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
