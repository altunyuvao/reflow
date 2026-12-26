"""Fabrikanın zaman içinde çalışmasını SimPy ile canlandırır."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Protocol

import simpy

from .arizalar import Ariza, Uzama
from .modeller import Fabrika, Is, Makine, Siparis
from .planlama import AtamaKurali, en_erken_biten

# Aynı dakikadaki olaylar hep bu sırayla işlenir: önce işler biter (SimPy'nin
# normal önceliği 1), sonra dağıtılır, sonra arıza olur, en son yeni iş başlar.
# Böylece bir fotoğraftan sürdürülen gün, asıl günle aynı sonucu verir.
DAGITIM, ARIZA, BASLAMA = 2, 3, 4

EN_COK_DENEME = 50  # hiç yetişemeyen bir ürün simülasyonu sonsuza kadar sürdürmesin


@dataclass(frozen=True)
class Kayit:
    """Bir işin bir makinede geçirdiği zaman aralığı. Hazırlık baştadır ve dahildir."""

    is_: Is
    makine: Makine
    baslangic: float
    bitis: float
    hazirlik: float = 0.0


@dataclass(frozen=True)
class Durus:
    """Makinenin çalışmadığı aralık: arıza sonrası tamir veya planlı bakım."""

    makine_id: str
    baslangic: float
    bitis: float
    bakim: bool = False


@dataclass(frozen=True)
class Sonuc:
    fabrika: Fabrika
    kayitlar: tuple[Kayit, ...]  # tamamlanan işler
    yarim_kalanlar: tuple[Kayit, ...] = ()  # arıza yüzünden boşa giden çalışma
    duruslar: tuple[Durus, ...] = ()
    bozulanlar: tuple[Is, ...] = ()  # çok bekleyip baştan yapılan ürünler

    @cached_property
    def _bitisler(self) -> dict[str, float]:
        bitisler: dict[str, float] = {}
        for k in self.kayitlar:
            kimlik = k.is_.siparis.id
            bitisler[kimlik] = max(k.bitis, bitisler.get(kimlik, 0.0))
        return bitisler

    def bitis(self, siparis: Siparis) -> float:
        return self._bitisler[siparis.id]

    def gecikme(self, siparis: Siparis) -> float:
        return max(0.0, self.bitis(siparis) - siparis.teslim)

    @property
    def geciken_siparisler(self) -> list[Siparis]:
        return [s for s in self.fabrika.siparisler if self.gecikme(s) > 0]

    @cached_property
    def agirlikli_gecikme(self) -> float:
        """Ana başarı ölçüsü: gecikme dakikası x öncelik. Düşük olan iyidir."""
        return sum(self.gecikme(s) * s.oncelik for s in self.fabrika.siparisler)

    @property
    def toplam_sure(self) -> float:
        return max(k.bitis for k in self.kayitlar)

    def doluluk(self, makine: Makine) -> float:
        calisma = sum(k.bitis - k.baslangic for k in self.kayitlar if k.makine.id == makine.id)
        return calisma / self.toplam_sure


@dataclass(frozen=True)
class MakineDurumu:
    kuyruk: tuple[Is, ...]
    aktif: Is | None
    baslangic: float
    mesgul_bitis: float
    tamir_bitis: float
    asinma: float
    son_urun: str | None
    hazirlik: float = 0.0  # aktif işin başındaki ayar süresi


@dataclass(frozen=True)
class Durum:
    """Fabrikanın bir andaki fotoğrafı. Simülasyon buradan devam ettirilebilir."""

    zaman: float
    makineler: Mapping[str, MakineDurumu]
    kayitlar: tuple[Kayit, ...]
    yarim_kalanlar: tuple[Kayit, ...]
    duruslar: tuple[Durus, ...]
    bozulanlar: tuple[Is, ...]
    one_alinan: Mapping[str, int]  # sipariş -> sıradaki yeri; burada olmayanlar arkadan gelir
    dagitilacak: tuple[Is, ...] = ()  # henüz makinesi seçilmemiş işler
    rotalar: Mapping[tuple[str, int], str] = field(default_factory=dict)  # bkz. Plan


@dataclass(frozen=True)
class Plan:
    """Makinesi değişen işler, siparişlerin sırası ve sonraki adımların makineleri."""

    atamalar: Mapping[Is, str]
    one_alinan: Mapping[str, int]
    rotalar: Mapping[tuple[str, int], str] = field(default_factory=dict)  # (sipariş, adım no)


class Yonetici(Protocol):
    def arizayi_yonet(
        self, ariza: Ariza, once: Durum, sonra: Durum, etkilenen: tuple[Is, ...]
    ) -> Plan: ...

    def uzamayi_yonet(
        self, uzama: Uzama, once: Durum, sonra: Durum, etkilenen: tuple[Is, ...]
    ) -> Plan: ...

    def siparisi_yonet(
        self, siparis: Siparis, once: Durum, sonra: Durum, isler: tuple[Is, ...]
    ) -> Plan: ...

    def riskli_mi(self, makine: Makine, asinma: float, sure: float) -> bool: ...

    def bakimi_degerlendir(self, makine: Makine, siradaki: Is, once: Durum) -> Plan | None: ...


@dataclass
class _Istasyon:
    """Bir makinenin simülasyon sırasındaki değişen durumu."""

    makine: Makine
    uyandir: simpy.Event
    asinma: float
    kuyruk: list[Is] = field(default_factory=list)
    aktif: Is | None = None
    baslangic: float = 0.0
    mesgul_bitis: float = 0.0
    tamir_bitis: float = 0.0
    son_urun: str | None = None
    hazirlik: float = 0.0
    surec: simpy.Process | None = None


class Simulasyon:
    """
    arizalar: belirli anlarda olacak arızalar.
    omurler:  makine id -> aşınma bu dakikaya ulaşınca makine bozulur. Yönetici bunu
              bilmez; tamir veya bakım yapılan makine o gün aşınmadan bozulmaz.
    uzamalar: süren tamirlerin beklenenden uzun süreceğinin öğrenildiği anlar.
    gelenler: gün içinde gelen siparişler. `gelis` anına kadar yönetici de bilmez.
    durum:    verilirse gün baştan değil, bu fotoğraftan sürer.
    """

    def __init__(
        self,
        fabrika: Fabrika,
        atama: AtamaKurali = en_erken_biten,
        arizalar: Iterable[Ariza] = (),
        yonetici: Yonetici | None = None,
        durum: Durum | None = None,
        omurler: Mapping[str, float] | None = None,
        uzamalar: Iterable[Uzama] = (),
        gelenler: Iterable[Siparis] = (),
    ):
        self.fabrika = fabrika
        self.env = simpy.Environment(durum.zaman if durum else 0.0)
        self._atama = atama
        self._arizalar = tuple(arizalar)
        self._uzamalar = tuple(uzamalar)
        self._gelenler = tuple(gelenler)
        self._yonetici = yonetici
        self._omurler = dict(omurler or {})
        self._kayitlar = list(durum.kayitlar) if durum else []
        self._yarim_kalanlar = list(durum.yarim_kalanlar) if durum else []
        self._duruslar = list(durum.duruslar) if durum else []
        self._bozulanlar = list(durum.bozulanlar) if durum else []
        self._bitenler = {_kimlik(k.is_) for k in self._kayitlar}
        self._hazirlar: list[Is] = []  # bu dakikada biten işlerin sonraki adımları
        self._one_alinan = durum.one_alinan if durum else {}
        self._rotalar = durum.rotalar if durum else {}
        self._dagitilacak = (
            durum.dagitilacak
            if durum
            else tuple(Is(s, no) for s in fabrika.siparisler for no in s.urun.ilk_adimlar)
        )
        self._istasyonlar = {
            m.id: _Istasyon(m, self.env.event(), m.asinma) for m in fabrika.makineler
        }
        if durum:
            for kimlik, m in durum.makineler.items():
                istasyon = self._istasyonlar[kimlik]
                istasyon.kuyruk = list(m.kuyruk)
                istasyon.aktif = m.aktif
                istasyon.baslangic = m.baslangic
                istasyon.mesgul_bitis = m.mesgul_bitis
                istasyon.tamir_bitis = m.tamir_bitis
                istasyon.asinma = m.asinma
                istasyon.son_urun = m.son_urun
                istasyon.hazirlik = m.hazirlik
        for ariza in self._arizalar:
            if ariza.makine_id not in self._istasyonlar:
                raise ValueError(f"Arıza için tanımsız makine: {ariza.makine_id}")

    def calistir(self) -> Sonuc:
        """Bütün siparişler bitene kadar çalışır. Her nesne bir kez çalıştırılır."""
        self._dagit(self._dagitilacak)
        for istasyon in self._istasyonlar.values():
            if istasyon.aktif and istasyon.tamir_bitis <= self.env.now:
                self._akisi_baslat(istasyon)
        for istasyon in self._istasyonlar.values():
            istasyon.surec = self.env.process(self._makine_sureci(istasyon))
        for ariza in self._arizalar:
            if ariza.baslangic >= self.env.now:
                self.env.process(self._olay_sureci(ariza.baslangic, self._bozul, ariza))
        for uzama in self._uzamalar:
            self.env.process(self._olay_sureci(uzama.zaman, self._uzat, uzama))
        for siparis in self._gelenler:
            self.env.process(self._olay_sureci(siparis.gelis, self._siparis_gel, siparis))
        self.env.run()
        return Sonuc(
            self.fabrika,
            tuple(self._kayitlar),
            tuple(self._yarim_kalanlar),
            tuple(self._duruslar),
            tuple(self._bozulanlar),
        )

    def durum(self) -> Durum:
        return Durum(
            self.env.now,
            {
                kimlik: MakineDurumu(
                    tuple(i.kuyruk), i.aktif, i.baslangic, i.mesgul_bitis, i.tamir_bitis,
                    i.asinma, i.son_urun, i.hazirlik,
                )
                for kimlik, i in self._istasyonlar.items()
            },
            tuple(self._kayitlar),
            tuple(self._yarim_kalanlar),
            tuple(self._duruslar),
            tuple(self._bozulanlar),
            self._one_alinan,
            tuple(self._hazirlar),
            self._rotalar,
        )

    def yeni_is_bitisi(self, is_: Is, makine: Makine) -> float:
        """İş bu makinenin kuyruğunun sonuna eklenirse kaç dakika sonra biter?"""
        istasyon = self._istasyonlar[makine.id]
        bosalma = max(istasyon.mesgul_bitis, istasyon.tamir_bitis, self.env.now)
        sirali = sorted(istasyon.kuyruk, key=self._sira)
        return bosalma - self.env.now + art_arda_sure(makine, [*sirali, is_], istasyon.son_urun)

    # --- işlerin akışı ---

    def _sira_bekle(self, asama: int) -> simpy.Event:
        """Bu dakikanın verilen aşamasında tetiklenen olay."""
        olay = simpy.Event(self.env)
        olay._ok, olay._value = True, None
        self.env.schedule(olay, priority=asama)
        return olay

    def _hazir_oldu(self, is_: Is) -> None:
        self._hazirlar.append(is_)
        if len(self._hazirlar) == 1:
            self._sira_bekle(DAGITIM).callbacks.append(self._hazirlari_dagit)

    def _hazirlari_dagit(self, _olay: simpy.Event) -> None:
        isler, self._hazirlar = self._hazirlar, []
        self._dagit(isler)

    def _dagit(self, isler: Iterable[Is]) -> None:
        for is_ in sorted(isler, key=self._sira):
            makine_id = self._rotalar.get((is_.siparis.id, is_.adim_no))
            if makine_id is None:
                adaylar = self.fabrika.uygun_makineler(is_.adim.islem)
                makine_id = self._atama(self, is_, adaylar).id
            self._kuyruga_koy(is_, makine_id)

    def _kuyruga_koy(self, is_: Is, makine_id: str) -> None:
        istasyon = self._istasyonlar[makine_id]
        istasyon.kuyruk.append(is_)
        if not istasyon.uyandir.triggered:
            istasyon.uyandir.succeed()

    def _sira(self, is_: Is) -> tuple:
        return sira_anahtari(is_, self._one_alinan)

    def _makine_sureci(self, istasyon: _Istasyon):
        while True:
            try:
                if istasyon.tamir_bitis > self.env.now:
                    yield self.env.timeout(istasyon.tamir_bitis - self.env.now)
                elif istasyon.aktif:  # kayıtlı bir durumdan devam ediyoruz
                    yield from self._isi_bitir(istasyon)
                elif not istasyon.kuyruk:
                    istasyon.uyandir = self.env.event()
                    yield istasyon.uyandir
                else:
                    yield self._sira_bekle(BASLAMA)
                    if istasyon.kuyruk and self._siradakini_baslat(istasyon):
                        yield from self._isi_bitir(istasyon)
            except simpy.Interrupt:
                pass  # arıza: durum _bozul içinde güncellendi, başa dön

    def _siradakini_baslat(self, istasyon: _Istasyon) -> bool:
        """İşi başlatır. Ürün bozulmuşsa veya bakıma girilirse False döner."""
        makine = istasyon.makine
        is_ = min(istasyon.kuyruk, key=self._sira)
        if is_.bozuldu_mu(self.env.now):
            istasyon.kuyruk.remove(is_)
            self._bastan_yap(is_)
            return False

        sure = is_.sure(makine)
        if self._yonetici and self._yonetici.riskli_mi(makine, istasyon.asinma, sure):
            plan = self._yonetici.bakimi_degerlendir(makine, is_, self.durum())
            if plan:
                istasyon.kuyruk = []
                self._durdur(istasyon, makine.bakim_suresi, bakim=True)
                self._uygula(plan)
                return False

        istasyon.kuyruk.remove(is_)
        hazirlik = is_.hazirlik(makine, istasyon.son_urun)
        istasyon.aktif = is_
        istasyon.son_urun = is_.siparis.urun.ad
        istasyon.baslangic = self.env.now
        istasyon.hazirlik = hazirlik
        istasyon.mesgul_bitis = self.env.now + hazirlik + sure
        if is_.adim.akis is not None:
            # Akan ürünü, onu besleyen adımdan önce bitiremez.
            kaynak = self._calisan(is_, is_.adim.onceki[0])
            if kaynak:
                istasyon.mesgul_bitis = max(
                    istasyon.mesgul_bitis, kaynak.mesgul_bitis + is_.adim.akis
                )
        self._akisi_baslat(istasyon)
        omur = self._omurler.get(makine.id)
        if omur is not None and istasyon.asinma + sure > omur:
            kalan = hazirlik + max(0.0, omur - istasyon.asinma)
            self.env.process(self._asinma_arizasi(istasyon, is_, kalan))
        return True

    def _isi_bitir(self, istasyon: _Istasyon):
        is_, makine = istasyon.aktif, istasyon.makine
        yield self.env.timeout(istasyon.mesgul_bitis - self.env.now)
        istasyon.aktif = None
        istasyon.asinma += is_.sure(makine)
        hazirlik = istasyon.hazirlik
        self._kayitlar.append(Kayit(is_, makine, istasyon.baslangic, self.env.now, hazirlik))
        self._bitenler.add(_kimlik(is_))
        for no in is_.siparis.urun.sonrakiler[is_.adim_no]:
            sonraki = Is(is_.siparis, no, is_.deneme, self.env.now)
            onceki_bitti = all(
                (is_.siparis.id, o, is_.deneme) in self._bitenler for o in sonraki.adim.onceki
            )
            if onceki_bitti and not self._basladi_mi(sonraki):
                self._hazir_oldu(sonraki)

    # --- montaj ve sürekli akış ---

    def _calisan(self, is_: Is, adim_no: int) -> _Istasyon | None:
        """Aynı siparişin verilen adımını şu anda yapan makine."""
        aranan = is_.siparis.id, adim_no, is_.deneme
        for istasyon in self._istasyonlar.values():
            if istasyon.aktif and _kimlik(istasyon.aktif) == aranan:
                return istasyon
        return None

    def _basladi_mi(self, is_: Is) -> bool:
        """Akış yüzünden bu iş zaten hazır olmuş, başlamış veya bitmiş olabilir."""
        if is_.adim.akis is None:
            return False
        aranan = _kimlik(is_)
        return (
            aranan in self._bitenler
            or any(_kimlik(i) == aranan for i in self._hazirlar)
            or any(_kimlik(i) == aranan for m in self._istasyonlar.values() for i in m.kuyruk)
            or self._calisan(is_, is_.adim_no) is not None
        )

    def _akisi_baslat(self, istasyon: _Istasyon) -> None:
        """Bu işten akan ürünü alacak adımları, ürün onlara ulaşınca hazır eder."""
        is_ = istasyon.aktif
        for no in is_.siparis.urun.sonrakiler[is_.adim_no]:
            sonraki = Is(is_.siparis, no, is_.deneme)
            if sonraki.adim.akis is not None and not self._basladi_mi(sonraki):
                varis = istasyon.baslangic + istasyon.hazirlik + sonraki.adim.akis
                if varis < istasyon.mesgul_bitis:
                    self.env.process(self._akis_sureci(istasyon, sonraki, varis))

    def _akis_sureci(self, istasyon: _Istasyon, sonraki: Is, varis: float):
        is_, baslangic = istasyon.aktif, istasyon.baslangic
        yield self.env.timeout(max(0.0, varis - self.env.now))
        # Bu arada arıza olduysa ürün akmamıştır.
        suruyor = istasyon.aktif is is_ and istasyon.baslangic == baslangic
        if suruyor and not self._basladi_mi(sonraki):
            self._hazir_oldu(replace(sonraki, hazir=self.env.now))

    def _akisi_kes(self, is_: Is) -> None:
        """Besleyen adım yarım kaldı: ondan akan ürünü bekleyen veya işleyenler de durur."""
        for no in is_.siparis.urun.sonrakiler[is_.adim_no]:
            sonraki = Is(is_.siparis, no, is_.deneme)
            if sonraki.adim.akis is None:
                continue
            aranan = _kimlik(sonraki)
            self._hazirlar = [i for i in self._hazirlar if _kimlik(i) != aranan]
            for istasyon in self._istasyonlar.values():
                istasyon.kuyruk = [i for i in istasyon.kuyruk if _kimlik(i) != aranan]
            istasyon = self._calisan(sonraki, no)
            if istasyon:
                self._yarim_birak(istasyon)
                istasyon.surec.interrupt()
                self._akisi_kes(sonraki)

    def _yarim_birak(self, istasyon: _Istasyon) -> None:
        if self.env.now > istasyon.baslangic:
            self._yarim_kalanlar.append(
                Kayit(istasyon.aktif, istasyon.makine, istasyon.baslangic, self.env.now)
            )
        istasyon.aktif = None
        istasyon.mesgul_bitis = self.env.now

    def _bastan_yap(self, is_: Is) -> None:
        if is_.deneme >= EN_COK_DENEME:
            raise RuntimeError(f"{is_.siparis.id} sürekli bozuluyor, bekleme sınırı çok kısa")
        self._bozulanlar.append(is_)
        self._hazir_oldu(Is(is_.siparis, 0, is_.deneme + 1, self.env.now))

    # --- arıza, uzayan tamir, yeni sipariş ve bakım ---

    def _olay_sureci(self, zaman: float, yap: Callable, olay: object):
        yield self.env.timeout(zaman - self.env.now)
        yield self._sira_bekle(ARIZA)
        yap(olay)

    def _asinma_arizasi(self, istasyon: _Istasyon, is_: Is, kalan: float):
        baslangic = istasyon.baslangic
        yield self.env.timeout(kalan)
        yield self._sira_bekle(ARIZA)
        # Bu arada başka bir arıza olduysa makine zaten tamir edilmiştir.
        if istasyon.aktif is is_ and istasyon.baslangic == baslangic:
            self._bozul(Ariza(istasyon.makine.id, self.env.now, istasyon.makine.tamir_suresi))

    def _bozul(self, ariza: Ariza) -> None:
        once = self.durum()
        istasyon = self._istasyonlar[ariza.makine_id]
        etkilenen, istasyon.kuyruk = istasyon.kuyruk, []
        if istasyon.aktif:
            yarim = istasyon.aktif
            etkilenen.append(yarim)  # yarım kalan iş baştan yapılacak
            self._yarim_birak(istasyon)
            self._akisi_kes(yarim)
            etkilenen = [
                i for i in etkilenen
                if i is yarim or i.adim.akis is None or i.siparis != yarim.siparis
                or yarim.adim_no not in i.adim.onceki
            ]
        self._durdur(istasyon, ariza.sure, bakim=False)
        istasyon.surec.interrupt()

        if self._yonetici is None:
            self._dagit(etkilenen)
            return
        etkilenen.sort(key=self._sira)
        self._uygula(
            self._yonetici.arizayi_yonet(ariza, once, self.durum(), tuple(etkilenen))
        )

    def _uzat(self, uzama: Uzama) -> None:
        istasyon = self._istasyonlar[uzama.makine_id]
        if istasyon.tamir_bitis <= self.env.now:
            return  # makine bu arada çalışmaya başlamış
        once = self.durum()
        etkilenen, istasyon.kuyruk = istasyon.kuyruk, []
        istasyon.tamir_bitis += uzama.sure
        no = max(i for i, d in enumerate(self._duruslar) if d.makine_id == uzama.makine_id)
        self._duruslar[no] = replace(self._duruslar[no], bitis=istasyon.tamir_bitis)
        istasyon.surec.interrupt()
        if self._yonetici is None:
            self._dagit(etkilenen)
            return
        etkilenen.sort(key=self._sira)
        self._uygula(
            self._yonetici.uzamayi_yonet(uzama, once, self.durum(), tuple(etkilenen))
        )

    def _siparis_gel(self, siparis: Siparis) -> None:
        once = self.durum()
        self.fabrika = replace(self.fabrika, siparisler=(*self.fabrika.siparisler, siparis))
        isler = tuple(Is(siparis, no, 0, self.env.now) for no in siparis.urun.ilk_adimlar)
        if self._yonetici is None:
            self._dagit(isler)
            return
        self._uygula(self._yonetici.siparisi_yonet(siparis, once, self.durum(), isler))

    def _durdur(self, istasyon: _Istasyon, sure: float, bakim: bool) -> None:
        # Tamirdeki makine yeniden bozulursa geç biten tamir geçerli olur.
        istasyon.tamir_bitis = max(istasyon.tamir_bitis, self.env.now + sure)
        istasyon.asinma = 0.0
        self._omurler.pop(istasyon.makine.id, None)
        self._duruslar.append(
            Durus(istasyon.makine.id, self.env.now, istasyon.tamir_bitis, bakim)
        )

    def _uygula(self, plan: Plan) -> None:
        self._one_alinan = plan.one_alinan
        self._rotalar = plan.rotalar
        for istasyon in self._istasyonlar.values():
            istasyon.kuyruk = [i for i in istasyon.kuyruk if i not in plan.atamalar]
        for is_, makine_id in plan.atamalar.items():
            self._kuyruga_koy(is_, makine_id)


def _kimlik(is_: Is) -> tuple[str, int, int]:
    return is_.siparis.id, is_.adim_no, is_.deneme


def sira_anahtari(is_: Is, one_alinan: Mapping[str, int]) -> tuple:
    """Yeri belli olanlar başta, sonra teslimi yakın olan, eşitlikte acil olan."""
    s = is_.siparis
    return (s.id not in one_alinan, one_alinan.get(s.id, 0), s.teslim, -s.oncelik, s.id)


def art_arda_sure(makine: Makine, isler: Iterable[Is], son_urun: str | None) -> float:
    """İşler bu sırayla yapılırsa hazırlıklar dahil toplam dakika."""
    toplam = 0.0
    for is_ in isler:
        toplam += is_.hazirlik(makine, son_urun) + is_.sure(makine)
        son_urun = is_.siparis.urun.ad
    return toplam
