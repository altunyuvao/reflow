"""Arıza anında yeni planı pazarlıkla kuran ajanlar.

Akış, Contract Net Protocol'e dayanır:

1. Koordinatör, etkilenen her işi uygun makinelere duyurur.
2. Makine ajanları işi ne zaman bitireceklerini teklif eder.
3. Koordinatör her teklifi fabrikanın kopyasında dener; sipariş ajanı bu teklifle
   ne kadar gecikeceğini bildirir. Toplam gecikmesi en az olan teklif kazanır.
4. Hâlâ geciken sipariş ajanları öne alınmak ister. İstek yalnızca toplam
   gecikmeyi azaltıyorsa kabul edilir.
5. Hiçbir sipariş arıza öncesine göre daha çok gecikmiyorsa plan uygulanır,
   gecikiyorsa kullanıcıya sorulur.

Her iş için tek teklif turu ve her sipariş için tek öne alma isteği vardır,
bu yüzden pazarlık her zaman biter.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum

from .arizalar import Ariza
from .modeller import Fabrika, Is, Makine, Siparis
from .simulasyon import Durum, Plan, Simulasyon, Sonuc, sira_anahtari

FARK = 1e-6  # kayan nokta hatalarını gerçek fark saymamak için


class Tur(Enum):
    ARIZA = "ARIZA"
    IS_DUYURUSU = "IS_DUYURUSU"
    TEKLIF = "TEKLIF"
    GECIKME_ETKISI = "GECIKME_ETKISI"
    ONE_ALMA_ISTEGI = "ONE_ALMA_ISTEGI"
    KABUL = "KABUL"
    RET = "RET"
    PLAN_ONERISI = "PLAN_ONERISI"
    ONAY = "ONAY"
    RED = "RED"
    IS_ATANDI = "IS_ATANDI"


@dataclass(frozen=True)
class Mesaj:
    zaman: float
    kimden: str
    kime: str
    tur: Tur
    icerik: str


@dataclass(frozen=True)
class Teklif:
    makine: Makine
    bitis: float


@dataclass(frozen=True)
class Oneri:
    """Kullanıcının onayına sunulan plan."""

    baslik: str
    plan: Plan
    tahmin: Sonuc
    gecikme_artisi: dict[Siparis, float]  # arıza öncesine göre, dakika


Onay = Callable[[Oneri], bool]


class MakineAjani:
    def __init__(self, makine: Makine):
        self.makine = makine

    def teklif_ver(self, is_: Is, durum: Durum) -> Teklif:
        """Kuyrukta bu işin önüne geçecek işleri de hesaba katar."""
        benim = durum.makineler[self.makine.id]
        sira = sira_anahtari(is_, durum.one_alinan)
        ondekiler = sum(
            i.sure(self.makine)
            for i in benim.kuyruk
            if sira_anahtari(i, durum.one_alinan) < sira
        )
        bosalma = max(durum.zaman, benim.mesgul_bitis, benim.tamir_bitis)
        return Teklif(self.makine, bosalma + ondekiler + is_.sure(self.makine))


class SiparisAjani:
    def __init__(self, siparis: Siparis):
        self.siparis = siparis

    def gecikme(self, tahmin: Sonuc) -> float:
        return tahmin.gecikme(self.siparis)

    def one_alinmak_ister_mi(self, tahmin: Sonuc, one_alinan: frozenset[str]) -> bool:
        return self.siparis.id not in one_alinan and self.gecikme(tahmin) > FARK


class Koordinator:
    def __init__(self, fabrika: Fabrika, onay: Onay = lambda oneri: True):
        self.fabrika = fabrika
        self.mesajlar: list[Mesaj] = []
        self._onay = onay
        self._makineler = {m.id: MakineAjani(m) for m in fabrika.makineler}
        self._siparisler = {s.id: SiparisAjani(s) for s in fabrika.siparisler}
        self._zaman = 0.0

    def arizayi_yonet(
        self, ariza: Ariza, once: Durum, sonra: Durum, etkilenen: tuple[Is, ...]
    ) -> Plan:
        self._zaman = sonra.zaman
        tamir = sonra.makineler[ariza.makine_id].tamir_bitis
        self._yaz(
            ariza.makine_id, "Koordinatör", Tur.ARIZA,
            f"Bozuldum, tahmini tamir {self.fabrika.saat(tamir)}. "
            f"{len(etkilenen)} iş yeniden planlanmalı.",
        )
        arizasiz = self._ongor(once)

        atamalar, tahmin = self._makineleri_sec(sonra, etkilenen)
        teklif_plani = Plan(atamalar, sonra.one_alinan)
        adaylar = [("Teklifler", teklif_plani, tahmin)]

        one_alinan, one_tahmin = self._siralamayi_pazarlik_et(sonra, atamalar, tahmin)
        if one_alinan != sonra.one_alinan:
            adaylar.append(("Teklifler ve öne alma", Plan(atamalar, one_alinan), one_tahmin))

        bekle = Plan({i: ariza.makine_id for i in etkilenen}, sonra.one_alinan)
        if bekle != teklif_plani:
            adaylar.append(("Tamiri bekle", bekle, self._dene(sonra, bekle)))

        adaylar.sort(key=lambda a: a[2].agirlikli_gecikme)
        plan = self._karar_ver(adaylar, arizasiz) or bekle
        for is_, makine_id in plan.atamalar.items():
            self._yaz("Koordinatör", makine_id, Tur.IS_ATANDI, _is_adi(is_))
        return plan

    def _makineleri_sec(
        self, sonra: Durum, etkilenen: tuple[Is, ...]
    ) -> tuple[dict[Is, str], Sonuc]:
        """İşleri sırayla ihaleye çıkarır.

        Sırası gelmemiş işler denemelerde basit kurala göre dağıtılır. Böylece her
        teklif, bütün fabrikaya etkisiyle değerlendirilir.
        """
        atamalar: dict[Is, str] = {}
        tahmin = self._dene(sonra, Plan(atamalar, sonra.one_alinan), etkilenen)
        for no, is_ in enumerate(etkilenen):
            kalanlar = etkilenen[no + 1 :]
            uygun = self.fabrika.uygun_makineler(is_.adim.islem)
            self._yaz(
                "Koordinatör", ", ".join(m.id for m in uygun), Tur.IS_DUYURUSU,
                f"{_is_adi(is_)} işini kim yapar?",
            )
            guncel = _yerlestir(sonra, atamalar)
            sonuclar = []
            for makine in uygun:
                teklif = self._makineler[makine.id].teklif_ver(is_, guncel)
                self._yaz(
                    makine.id, "Koordinatör", Tur.TEKLIF,
                    f"{_is_adi(is_)}: {self.fabrika.saat(teklif.bitis)} gibi bitiririm",
                )
                deneme = self._dene(
                    sonra, Plan({**atamalar, is_: makine.id}, sonra.one_alinan), kalanlar
                )
                gecikme = self._siparisler[is_.siparis.id].gecikme(deneme)
                self._yaz(
                    is_.siparis.id, "Koordinatör", Tur.GECIKME_ETKISI,
                    f"{makine.id} seçilirse "
                    + (f"{gecikme:.0f} dk gecikirim" if gecikme > FARK else "zamanında yetişirim"),
                )
                maliyet = round(deneme.agirlikli_gecikme, 6)
                sonuclar.append((maliyet, teklif.bitis, makine.id, deneme))
            _, _, kazanan, tahmin = min(sonuclar, key=lambda s: s[:3])
            atamalar[is_] = kazanan
        return atamalar, tahmin

    def _siralamayi_pazarlik_et(
        self, sonra: Durum, atamalar: dict[Is, str], tahmin: Sonuc
    ) -> tuple[frozenset[str], Sonuc]:
        one_alinan = sonra.one_alinan
        # Söz sırası ağırlıklı gecikmesi en büyük olan siparişte.
        for ajan in sorted(
            self._siparisler.values(),
            key=lambda a: (-a.gecikme(tahmin) * a.siparis.oncelik, a.siparis.id),
        ):
            if not ajan.one_alinmak_ister_mi(tahmin, one_alinan):
                continue
            kimlik = ajan.siparis.id
            self._yaz(
                kimlik, "Koordinatör", Tur.ONE_ALMA_ISTEGI,
                f"{ajan.gecikme(tahmin):.0f} dk gecikiyorum, önceliğim {ajan.siparis.oncelik}",
            )
            deneme = self._dene(sonra, Plan(atamalar, one_alinan | {kimlik}))
            kazanc = tahmin.agirlikli_gecikme - deneme.agirlikli_gecikme
            if kazanc > FARK:
                one_alinan, tahmin = one_alinan | {kimlik}, deneme
                self._yaz("Koordinatör", kimlik, Tur.KABUL, f"Toplam gecikme {kazanc:.0f} azalıyor")
            else:
                self._yaz("Koordinatör", kimlik, Tur.RET, "Toplam gecikmeyi azaltmıyor")
        return one_alinan, tahmin

    def _karar_ver(self, adaylar: list[tuple[str, Plan, Sonuc]], arizasiz: Sonuc) -> Plan | None:
        """Önerileri iyiden kötüye sunar; hepsi reddedilirse None döner."""
        for baslik, plan, tahmin in adaylar:
            artis = {
                s: tahmin.gecikme(s) - arizasiz.gecikme(s)
                for s in self.fabrika.siparisler
                if tahmin.gecikme(s) - arizasiz.gecikme(s) > FARK
            }
            ozet = f"{baslik}: ağırlıklı gecikme {tahmin.agirlikli_gecikme:.0f}"
            if not artis:
                self._yaz(
                    "Koordinatör", "Kullanıcı", Tur.PLAN_ONERISI,
                    f"{ozet}. Yeni gecikme yok, otomatik uygulandı",
                )
                return plan
            self._yaz(
                "Koordinatör", "Kullanıcı", Tur.PLAN_ONERISI,
                f"{ozet}. {len(artis)} sipariş daha geç bitecek, onay gerekiyor",
            )
            if self._onay(Oneri(baslik, plan, tahmin, artis)):
                self._yaz("Kullanıcı", "Koordinatör", Tur.ONAY, baslik)
                return plan
            self._yaz("Kullanıcı", "Koordinatör", Tur.RED, baslik)
        return None

    def _dene(self, durum: Durum, plan: Plan, kalanlar: tuple[Is, ...] = ()) -> Sonuc:
        yeni = _yerlestir(durum, plan.atamalar)
        return self._ongor(replace(yeni, one_alinan=plan.one_alinan, dagitilacak=kalanlar))

    def _ongor(self, durum: Durum) -> Sonuc:
        """Başka arıza olmazsa günün nasıl biteceğini hesaplar."""
        return Simulasyon(self.fabrika, durum=durum).calistir()

    def _yaz(self, kimden: str, kime: str, tur: Tur, icerik: str) -> None:
        self.mesajlar.append(Mesaj(self._zaman, kimden, kime, tur, icerik))


def _yerlestir(durum: Durum, atamalar) -> Durum:
    """İşleri atandıkları makinelerin kuyruğuna ekler; asıl durumu değiştirmez."""
    makineler = dict(durum.makineler)
    for is_, kimlik in atamalar.items():
        m = makineler[kimlik]
        makineler[kimlik] = replace(m, kuyruk=(*m.kuyruk, is_))
    return replace(durum, makineler=makineler)


def _is_adi(is_: Is) -> str:
    return f"{is_.siparis.id} {is_.adim.islem}"
