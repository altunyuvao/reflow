"""Fabrikanın zaman içinde çalışmasını SimPy ile canlandırır."""

from dataclasses import dataclass, field

import simpy

from .modeller import Fabrika, Is, Makine, Siparis
from .planlama import AtamaKurali, en_erken_biten


@dataclass(frozen=True)
class Kayit:
    """Bir makinenin tamamladığı iş."""

    is_: Is
    makine: Makine
    baslangic: float
    bitis: float


@dataclass(frozen=True)
class Sonuc:
    fabrika: Fabrika
    kayitlar: tuple[Kayit, ...]

    def bitis(self, siparis: Siparis) -> float:
        return max(k.bitis for k in self.kayitlar if k.is_.siparis == siparis)

    def gecikme(self, siparis: Siparis) -> float:
        return max(0.0, self.bitis(siparis) - siparis.teslim)

    @property
    def geciken_siparisler(self) -> list[Siparis]:
        return [s for s in self.fabrika.siparisler if self.gecikme(s) > 0]

    @property
    def agirlikli_gecikme(self) -> float:
        """Ana başarı ölçüsü: gecikme dakikası x öncelik. Düşük olan iyidir."""
        return sum(self.gecikme(s) * s.oncelik for s in self.fabrika.siparisler)

    @property
    def toplam_sure(self) -> float:
        return max(k.bitis for k in self.kayitlar)

    def doluluk(self, makine: Makine) -> float:
        calisma = sum(k.bitis - k.baslangic for k in self.kayitlar if k.makine == makine)
        return calisma / self.toplam_sure


@dataclass
class _Istasyon:
    """Bir makinenin simülasyon sırasındaki değişen durumu."""

    makine: Makine
    uyandir: simpy.Event
    kuyruk: list[Is] = field(default_factory=list)
    mesgul_bitis: float = 0.0


class Simulasyon:
    def __init__(self, fabrika: Fabrika, atama: AtamaKurali = en_erken_biten):
        self.fabrika = fabrika
        self.env = simpy.Environment()
        self._atama = atama
        self._kayitlar: list[Kayit] = []
        self._istasyonlar = {
            m.id: _Istasyon(m, self.env.event()) for m in fabrika.makineler
        }

    def calistir(self) -> Sonuc:
        """Bütün siparişler bitene kadar çalışır. Her nesne bir kez çalıştırılır."""
        for siparis in sorted(self.fabrika.siparisler, key=lambda s: (s.teslim, -s.oncelik, s.id)):
            self._isi_dagit(Is(siparis, 0))
        for istasyon in self._istasyonlar.values():
            self.env.process(self._makine_sureci(istasyon))
        self.env.run()
        return Sonuc(self.fabrika, tuple(self._kayitlar))

    def kalan_yuk(self, makine: Makine) -> float:
        """Makinenin elindeki işleri bitirmesi için gereken dakika."""
        istasyon = self._istasyonlar[makine.id]
        suren = max(0.0, istasyon.mesgul_bitis - self.env.now)
        return suren + sum(i.sure(makine) for i in istasyon.kuyruk)

    def _isi_dagit(self, is_: Is) -> None:
        adaylar = self.fabrika.uygun_makineler(is_.adim.islem)
        istasyon = self._istasyonlar[self._atama(self, is_, adaylar).id]
        istasyon.kuyruk.append(is_)
        if not istasyon.uyandir.triggered:
            istasyon.uyandir.succeed()

    def _makine_sureci(self, istasyon: _Istasyon):
        while True:
            if not istasyon.kuyruk:
                istasyon.uyandir = self.env.event()
                yield istasyon.uyandir
            is_ = min(istasyon.kuyruk, key=_sira)
            istasyon.kuyruk.remove(is_)
            baslangic = self.env.now
            istasyon.mesgul_bitis = baslangic + is_.sure(istasyon.makine)
            yield self.env.timeout(is_.sure(istasyon.makine))
            self._kayitlar.append(Kayit(is_, istasyon.makine, baslangic, self.env.now))
            if is_.sonraki:
                self._isi_dagit(is_.sonraki)


def _sira(is_: Is) -> tuple:
    """Kuyrukta teslimi yakın olan öne geçer, eşitlikte acil olan."""
    s = is_.siparis
    return (s.teslim, -s.oncelik, s.id)
