"""Fabrikanın zaman içinde çalışmasını SimPy ile canlandırır."""

from collections.abc import Iterable
from dataclasses import dataclass, field

import simpy

from .arizalar import Ariza
from .modeller import Fabrika, Is, Makine, Siparis
from .planlama import AtamaKurali, en_erken_biten


@dataclass(frozen=True)
class Kayit:
    """Bir işin bir makinede geçirdiği zaman aralığı."""

    is_: Is
    makine: Makine
    baslangic: float
    bitis: float


@dataclass(frozen=True)
class Sonuc:
    fabrika: Fabrika
    kayitlar: tuple[Kayit, ...]  # tamamlanan işler
    yarim_kalanlar: tuple[Kayit, ...] = ()  # arıza yüzünden boşa giden çalışma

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
    aktif: Is | None = None
    baslangic: float = 0.0
    mesgul_bitis: float = 0.0
    tamir_bitis: float = 0.0
    surec: simpy.Process | None = None


class Simulasyon:
    def __init__(
        self,
        fabrika: Fabrika,
        atama: AtamaKurali = en_erken_biten,
        arizalar: Iterable[Ariza] = (),
    ):
        self.fabrika = fabrika
        self.env = simpy.Environment()
        self._atama = atama
        self._arizalar = tuple(arizalar)
        self._kayitlar: list[Kayit] = []
        self._yarim_kalanlar: list[Kayit] = []
        self._istasyonlar = {
            m.id: _Istasyon(m, self.env.event()) for m in fabrika.makineler
        }
        for ariza in self._arizalar:
            if ariza.makine_id not in self._istasyonlar:
                raise ValueError(f"Arıza için tanımsız makine: {ariza.makine_id}")

    def calistir(self) -> Sonuc:
        """Bütün siparişler bitene kadar çalışır. Her nesne bir kez çalıştırılır."""
        self._dagit([Is(s, 0) for s in self.fabrika.siparisler])
        for istasyon in self._istasyonlar.values():
            istasyon.surec = self.env.process(self._makine_sureci(istasyon))
        for ariza in self._arizalar:
            self.env.process(self._ariza_sureci(ariza))
        self.env.run()
        return Sonuc(self.fabrika, tuple(self._kayitlar), tuple(self._yarim_kalanlar))

    def kalan_yuk(self, makine: Makine) -> float:
        """Makine yeni bir işe kaç dakika sonra başlayabilir? Tamir süresi dahildir."""
        istasyon = self._istasyonlar[makine.id]
        bosalma = max(istasyon.mesgul_bitis, istasyon.tamir_bitis, self.env.now)
        return bosalma - self.env.now + sum(i.sure(makine) for i in istasyon.kuyruk)

    def _dagit(self, isler: list[Is]) -> None:
        for is_ in sorted(isler, key=_sira):
            adaylar = self.fabrika.uygun_makineler(is_.adim.islem)
            istasyon = self._istasyonlar[self._atama(self, is_, adaylar).id]
            istasyon.kuyruk.append(is_)
            if not istasyon.uyandir.triggered:
                istasyon.uyandir.succeed()

    def _makine_sureci(self, istasyon: _Istasyon):
        while True:
            try:
                if istasyon.tamir_bitis > self.env.now:
                    yield self.env.timeout(istasyon.tamir_bitis - self.env.now)
                elif not istasyon.kuyruk:
                    istasyon.uyandir = self.env.event()
                    yield istasyon.uyandir
                else:
                    yield from self._isi_yap(istasyon)
            except simpy.Interrupt:
                pass  # arıza: durum _ariza_sureci içinde güncellendi, başa dön

    def _isi_yap(self, istasyon: _Istasyon):
        is_ = min(istasyon.kuyruk, key=_sira)
        istasyon.kuyruk.remove(is_)
        sure = is_.sure(istasyon.makine)
        istasyon.aktif = is_
        istasyon.baslangic = self.env.now
        istasyon.mesgul_bitis = self.env.now + sure
        yield self.env.timeout(sure)
        istasyon.aktif = None
        self._kayitlar.append(Kayit(is_, istasyon.makine, istasyon.baslangic, self.env.now))
        if is_.sonraki:
            self._dagit([is_.sonraki])

    def _ariza_sureci(self, ariza: Ariza):
        yield self.env.timeout(ariza.baslangic)
        yield self.env.timeout(0)  # tam bu anda biten iş önce tamamlansın

        istasyon = self._istasyonlar[ariza.makine_id]
        # Tamirdeki makine yeniden bozulursa geç biten tamir geçerli olur.
        istasyon.tamir_bitis = max(istasyon.tamir_bitis, self.env.now + ariza.sure)

        etkilenen, istasyon.kuyruk = istasyon.kuyruk, []
        if istasyon.aktif:
            etkilenen.append(istasyon.aktif)  # yarım kalan iş baştan yapılacak
            if self.env.now > istasyon.baslangic:
                self._yarim_kalanlar.append(
                    Kayit(istasyon.aktif, istasyon.makine, istasyon.baslangic, self.env.now)
                )
            istasyon.aktif = None
            istasyon.mesgul_bitis = self.env.now
        istasyon.surec.interrupt()
        self._dagit(etkilenen)


def _sira(is_: Is) -> tuple:
    """Teslimi yakın olan öne geçer, eşitlikte acil olan."""
    s = is_.siparis
    return (s.teslim, -s.oncelik, s.id)
