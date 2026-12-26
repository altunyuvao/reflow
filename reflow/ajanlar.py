"""Arıza anında yeni planı pazarlıkla kuran ajanlar.

Akış, Contract Net Protocol'e dayanır:

1. Koordinatör, etkilenen her işi uygun makinelere duyurur.
2. Makine ajanları işi ne zaman bitireceklerini teklif eder.
3. Koordinatör her teklifi fabrikanın kopyasında dener; sipariş ajanı bu teklifle
   ne kadar gecikeceğini bildirir. Toplam gecikmesi en az olan teklif kazanır.
4. Hâlâ geciken sipariş ajanları öne alınmak ister. İstek yalnızca toplam
   gecikmeyi azaltıyorsa kabul edilir.
5. Takas turunda sipariş ajanları sıralarını ve makinelerini değiştirmeyi önerir;
   bulunan en iyi plan saklanır (bkz. takas.py).
6. Hiçbir sipariş arıza öncesine göre daha çok gecikmiyorsa plan uygulanır,
   gecikiyorsa kullanıcıya sorulur.

Bakım ajanı varsa, riskli bir makine yeni işe başlamadan önce koordinatörü uyarır.
Koordinatör "şimdi bakım yap" ile "devam et ve bozulmayı göze al" seçeneklerinin
beklenen gecikmesini karşılaştırır; bakım daha iyiyse yukarıdaki akışla planlar.

Her iş için tek teklif turu, her sipariş için tek öne alma isteği ve sınırlı sayıda
takas denemesi vardır, bu yüzden pazarlık her zaman biter.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from .arizalar import Ariza
from .modeller import Fabrika, Is, Makine, Siparis
from .simulasyon import Durum, Durus, Plan, Simulasyon, Sonuc, art_arda_sure, sira_anahtari
from .takas import FARK, TAKAS_DENEMESI, TakasSonucu, takas_et, yerlestir

if TYPE_CHECKING:
    from .tahmin import RiskTahmini

RISK_ESIGI = 0.05  # bakım ajanı bundan düşük riskte ses çıkarmaz


class Tur(Enum):
    ARIZA = "ARIZA"
    RISK = "RISK"
    IS_DUYURUSU = "IS_DUYURUSU"
    TEKLIF = "TEKLIF"
    GECIKME_ETKISI = "GECIKME_ETKISI"
    ONE_ALMA_ISTEGI = "ONE_ALMA_ISTEGI"
    TAKAS = "TAKAS"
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

    kimlik: tuple  # aynı gün yeniden hesaplanınca aynı öneriyi tanımak için
    zaman: float
    neden: str
    baslik: str
    plan: Plan
    tahmin: Sonuc
    gecikme_artisi: dict[Siparis, float]  # arızasız ve bakımsız güne göre, dakika
    secenekler: tuple[tuple[str, float], ...]  # (ad, ağırlıklı gecikme), iyiden kötüye
    risk: float | None = None  # bakım önerisinde: bakım yapılmazsa bozulma olasılığı
    bekleme: Sonuc | None = None  # arızada: bütün işler tamiri beklerse gün nasıl biter


Onay = Callable[[Oneri], bool]


class MakineAjani:
    def __init__(self, makine: Makine):
        self.makine = makine

    def teklif_ver(self, is_: Is, durum: Durum) -> Teklif:
        """Kuyrukta bu işin önüne geçecek işleri de hesaba katar."""
        benim = durum.makineler[self.makine.id]
        sira = sira_anahtari(is_, durum.one_alinan)
        ondekiler = sorted(
            (i for i in benim.kuyruk if sira_anahtari(i, durum.one_alinan) < sira),
            key=lambda i: sira_anahtari(i, durum.one_alinan),
        )
        bosalma = max(durum.zaman, benim.mesgul_bitis, benim.tamir_bitis)
        sure = art_arda_sure(self.makine, [*ondekiler, is_], benim.son_urun)
        return Teklif(self.makine, bosalma + sure)


class SiparisAjani:
    def __init__(self, siparis: Siparis):
        self.siparis = siparis

    def gecikme(self, tahmin: Sonuc) -> float:
        return tahmin.gecikme(self.siparis)

    def one_alinmak_ister_mi(self, tahmin: Sonuc) -> bool:
        return self.gecikme(tahmin) > FARK


class BakimAjani:
    def __init__(self, tahmin: RiskTahmini):
        self._tahmin = tahmin
        self.susturulan: set[str] = set()  # kullanıcının bakımını reddettiği makineler

    def risk(self, makine: Makine, asinma: float, sure: float) -> float:
        return self._tahmin.olasilik(makine, asinma, sure)

    def uyarir_mi(self, makine: Makine, asinma: float, sure: float) -> bool:
        """Yalnızca bakımın gerçekten azaltacağı risk için uyarır."""
        if makine.id in self.susturulan or asinma <= 0:
            return False
        return self.risk(makine, asinma, sure) - self.risk(makine, 0, sure) >= RISK_ESIGI


class Koordinator:
    def __init__(
        self,
        fabrika: Fabrika,
        onay: Onay = lambda oneri: True,
        risk: RiskTahmini | None = None,
        takas: int = TAKAS_DENEMESI,
        bellek: dict[tuple, TakasSonucu] | None = None,
    ):
        """`bellek` verilirse aynı günü yeniden oynatırken takaslar baştan aranmaz."""
        self.fabrika = fabrika
        self.mesajlar: list[Mesaj] = []
        self.ongoruler: list[tuple[float, Sonuc]] = []  # her karardan sonra beklenen gün
        self._bakim = BakimAjani(risk) if risk else None
        self._ertelenen: set[str] = set()  # bakımı şimdilik gereksiz bulunan makineler
        self._onay = onay
        self._makineler = {m.id: MakineAjani(m) for m in fabrika.makineler}
        self._siparisler = {s.id: SiparisAjani(s) for s in fabrika.siparisler}
        self._takas = takas
        self._bellek = {} if bellek is None else bellek
        self._zaman = 0.0

    def arizayi_yonet(
        self, ariza: Ariza, once: Durum, sonra: Durum, etkilenen: tuple[Is, ...]
    ) -> Plan:
        self._zaman = sonra.zaman
        tamir = sonra.makineler[ariza.makine_id].tamir_bitis
        if self._bakim:
            self._bakim.susturulan.discard(ariza.makine_id)
        self._yaz(
            ariza.makine_id, "Koordinatör", Tur.ARIZA,
            f"Bozuldum, tahmini tamir {self.fabrika.saat(tamir)}. "
            f"{len(etkilenen)} iş yeniden planlanmalı.",
        )
        neden = f"{ariza.makine_id} bozuldu"
        adaylar = self._planlari_hazirla(sonra, etkilenen, ariza.makine_id, "Tamiri bekle")
        kimlik = ("ariza", ariza.makine_id, round(sonra.zaman, 6))
        # Bekleme planı ayrı bir aday değilse teklif planıyla aynıdır.
        planlar = {baslik: tahmin for baslik, _, tahmin in adaylar}
        bekleme = planlar.get("Tamiri bekle", planlar["Teklifler"])
        karar = self._karar_ver(adaylar, self._ongor(once), kimlik, neden, bekleme=bekleme)
        if karar is None:  # bütün öneriler reddedildi
            bekle = self._bekleme_plani(sonra, etkilenen, ariza.makine_id)
            karar = bekle, self._dene(sonra, bekle)
        return self._ata(*karar)

    def riskli_mi(self, makine: Makine, asinma: float, sure: float) -> bool:
        return self._bakim is not None and self._bakim.uyarir_mi(makine, asinma, sure)

    def bakimi_degerlendir(self, makine: Makine, siradaki: Is, once: Durum) -> Plan | None:
        """Bakım yapılacaksa yeni planı, yapılmayacaksa None döner."""
        self._zaman = once.zaman
        benim = once.makineler[makine.id]
        sure = siradaki.sure(makine)
        risk = self._bakim.risk(makine, benim.asinma, sure)
        kuyruk = tuple(sorted(benim.kuyruk, key=lambda i: sira_anahtari(i, once.one_alinan)))

        def dur(dakika: float) -> Durum:
            duran = replace(benim, kuyruk=(), tamir_bitis=once.zaman + dakika, asinma=0.0)
            return replace(once, makineler={**once.makineler, makine.id: duran})

        def hizli_ongor(durum: Durum) -> float:
            isler = (*durum.dagitilacak, *kuyruk)
            return self._ongor(replace(durum, dagitilacak=isler)).agirlikli_gecikme

        devam = self._ongor(once)
        # Arızanın işin ortasında olacağını varsayar.
        bozulursa = hizli_ongor(dur(sure / 2 + makine.tamir_suresi))
        beklenen = risk * bozulursa + (1 - risk) * devam.agirlikli_gecikme
        # Bakım sonrasında da küçük bir arıza olasılığı kalır.
        kalan_risk = self._bakim.risk(makine, 0, sure)
        bakimla = kalan_risk * bozulursa + (1 - kalan_risk) * hizli_ongor(dur(makine.bakim_suresi))
        if bakimla >= beklenen - FARK:
            if makine.id not in self._ertelenen:
                self._ertelenen.add(makine.id)
                self._risk_yaz(makine, risk)
                self._yaz(
                    "Koordinatör", "Bakım ajanı", Tur.RET,
                    f"{makine.id} için bakım şimdilik beklemekten daha pahalı",
                )
            return None

        self._ertelenen.discard(makine.id)
        self._risk_yaz(makine, risk)
        self._yaz(
            "Koordinatör", "Bakım ajanı", Tur.KABUL,
            f"Devam edersek beklenen gecikme {beklenen:.0f}, bakımı planlıyorum",
        )
        bakim = dur(makine.bakim_suresi)
        durus = Durus(makine.id, once.zaman, once.zaman + makine.bakim_suresi, bakim=True)
        bakim = replace(bakim, duruslar=(*bakim.duruslar, durus))
        adaylar = self._planlari_hazirla(bakim, kuyruk, makine.id, "Bakımı bekle")
        karar = self._karar_ver(
            adaylar[:1],
            devam,
            ("bakim", makine.id, round(once.zaman, 6)),
            f"{makine.id} için {makine.bakim_suresi:.0f} dk bakım, arıza riski %{risk * 100:.0f}",
            (("Bakımsız devam", beklenen),),
            risk,
        )
        if karar is None:
            self._bakim.susturulan.add(makine.id)
            return None
        return self._ata(*karar)

    def _planlari_hazirla(
        self, sonra: Durum, etkilenen: tuple[Is, ...], makine_id: str, bekleme_adi: str
    ) -> list[tuple[str, Plan, Sonuc]]:
        """Aday planlar, ağırlıklı gecikmesi en az olandan başlayarak."""
        # Duran makineye önceden verilmiş sözler geçersizdir.
        sonra = replace(sonra, rotalar={k: m for k, m in sonra.rotalar.items() if m != makine_id})
        atamalar, tahmin = self._makineleri_sec(sonra, etkilenen)
        teklif_plani = Plan(atamalar, sonra.one_alinan, sonra.rotalar)
        adaylar = [("Teklifler", teklif_plani, tahmin)]

        one_alinan, one_tahmin = self._siralamayi_pazarlik_et(sonra, atamalar, tahmin)
        if one_alinan != sonra.one_alinan:
            adaylar.append(("Teklifler ve öne alma", Plan(atamalar, one_alinan, sonra.rotalar), one_tahmin))

        bekle = self._bekleme_plani(sonra, etkilenen, makine_id)
        if bekle != teklif_plani:
            adaylar.append((bekleme_adi, bekle, self._dene(sonra, bekle)))
        adaylar.sort(key=lambda a: a[2].agirlikli_gecikme)

        _, plan, tahmin = adaylar[0]
        bulunan = self._takas_turu(sonra, plan, tahmin)
        if bulunan:
            adaylar.insert(0, ("Takas", *bulunan))
        return adaylar

    def _takas_turu(self, sonra: Durum, plan: Plan, tahmin: Sonuc) -> tuple[Plan, Sonuc] | None:
        if not self._takas or tahmin.agirlikli_gecikme <= FARK:
            return None
        anahtar = _anahtar(sonra, plan)
        if anahtar not in self._bellek:
            self._bellek[anahtar] = takas_et(self.fabrika, sonra, plan, tahmin, self._takas)
        bulunan = self._bellek[anahtar]
        for kimlik, oneri, kazanc in bulunan.takaslar:
            self._yaz(
                kimlik, "Koordinatör", Tur.TAKAS, f"{oneri}. Toplam gecikme {kazanc:.0f} azalıyor"
            )
        self._yaz(
            "Koordinatör", "Sipariş ajanları", Tur.KABUL if bulunan.plan else Tur.RET,
            f"{bulunan.deneme} takas denendi, "
            + (
                f"gecikme {tahmin.agirlikli_gecikme:.0f} yerine "
                f"{bulunan.tahmin.agirlikli_gecikme:.0f} oldu"
                if bulunan.plan
                else "daha iyisi bulunamadı"
            ),
        )
        return (bulunan.plan, bulunan.tahmin) if bulunan.plan else None

    @staticmethod
    def _bekleme_plani(sonra: Durum, etkilenen: tuple[Is, ...], makine_id: str) -> Plan:
        return Plan({i: makine_id for i in etkilenen}, sonra.one_alinan, sonra.rotalar)

    def _ata(self, plan: Plan, tahmin: Sonuc) -> Plan:
        self.ongoruler.append((self._zaman, tahmin))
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
        tahmin = self._dene(sonra, Plan(atamalar, sonra.one_alinan, sonra.rotalar), etkilenen)
        for no, is_ in enumerate(etkilenen):
            kalanlar = etkilenen[no + 1 :]
            uygun = self.fabrika.uygun_makineler(is_.adim.islem)
            self._yaz(
                "Koordinatör", ", ".join(m.id for m in uygun), Tur.IS_DUYURUSU,
                f"{_is_adi(is_)} işini kim yapar?",
            )
            guncel = yerlestir(sonra, atamalar)
            sonuclar = []
            for makine in uygun:
                teklif = self._makineler[makine.id].teklif_ver(is_, guncel)
                self._yaz(
                    makine.id, "Koordinatör", Tur.TEKLIF,
                    f"{_is_adi(is_)}: {self.fabrika.saat(teklif.bitis)} gibi bitiririm",
                )
                deneme_plani = Plan(
                    {**atamalar, is_: makine.id}, sonra.one_alinan, sonra.rotalar
                )
                deneme = self._dene(sonra, deneme_plani, kalanlar)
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
    ) -> tuple[Mapping[str, int], Sonuc]:
        one_alinan = sonra.one_alinan
        # Söz sırası ağırlıklı gecikmesi en büyük olan siparişte.
        for ajan in sorted(
            self._siparisler.values(),
            key=lambda a: (-a.gecikme(tahmin) * a.siparis.oncelik, a.siparis.id),
        ):
            if not ajan.one_alinmak_ister_mi(tahmin):
                continue
            kimlik = ajan.siparis.id
            self._yaz(
                kimlik, "Koordinatör", Tur.ONE_ALMA_ISTEGI,
                f"{ajan.gecikme(tahmin):.0f} dk gecikiyorum, önceliğim {ajan.siparis.oncelik}",
            )
            yeni_sira = {**one_alinan, kimlik: min(one_alinan.values(), default=0) - 1}
            deneme = self._dene(sonra, Plan(atamalar, yeni_sira, sonra.rotalar))
            kazanc = tahmin.agirlikli_gecikme - deneme.agirlikli_gecikme
            if kazanc > FARK:
                one_alinan, tahmin = yeni_sira, deneme
                self._yaz("Koordinatör", kimlik, Tur.KABUL, f"Toplam gecikme {kazanc:.0f} azalıyor")
            else:
                self._yaz("Koordinatör", kimlik, Tur.RET, "Toplam gecikmeyi azaltmıyor")
        return one_alinan, tahmin

    def _karar_ver(
        self,
        adaylar: list[tuple[str, Plan, Sonuc]],
        olaysiz: Sonuc,
        kimlik: tuple,
        neden: str,
        diger: tuple[tuple[str, float], ...] = (),
        risk: float | None = None,
        bekleme: Sonuc | None = None,
    ) -> tuple[Plan, Sonuc] | None:
        """Önerileri iyiden kötüye sunar; hepsi reddedilirse None döner."""
        secenekler = (*((b, t.agirlikli_gecikme) for b, _, t in adaylar), *diger)
        for baslik, plan, tahmin in adaylar:
            artis = {
                s: tahmin.gecikme(s) - olaysiz.gecikme(s)
                for s in self.fabrika.siparisler
                if tahmin.gecikme(s) - olaysiz.gecikme(s) > FARK
            }
            ozet = f"{neden}. {baslik}: ağırlıklı gecikme {tahmin.agirlikli_gecikme:.0f}"
            if not artis:
                self._yaz(
                    "Koordinatör", "Kullanıcı", Tur.PLAN_ONERISI,
                    f"{ozet}. Yeni gecikme yok, otomatik uygulandı",
                )
                return plan, tahmin
            self._yaz(
                "Koordinatör", "Kullanıcı", Tur.PLAN_ONERISI,
                f"{ozet}. {len(artis)} sipariş daha geç bitecek, onay gerekiyor",
            )
            oneri = Oneri(
                (*kimlik, baslik), self._zaman, neden, baslik, plan, tahmin, artis, secenekler,
                risk, bekleme,
            )
            if self._onay(oneri):
                self._yaz("Kullanıcı", "Koordinatör", Tur.ONAY, baslik)
                return plan, tahmin
            self._yaz("Kullanıcı", "Koordinatör", Tur.RED, baslik)
        return None

    def _dene(self, durum: Durum, plan: Plan, kalanlar: tuple[Is, ...] = ()) -> Sonuc:
        yeni = yerlestir(durum, plan.atamalar)
        isler = (*durum.dagitilacak, *kalanlar)
        return self._ongor(
            replace(yeni, one_alinan=plan.one_alinan, rotalar=plan.rotalar, dagitilacak=isler)
        )

    def _ongor(self, durum: Durum) -> Sonuc:
        """Başka arıza olmazsa günün nasıl biteceğini hesaplar."""
        return Simulasyon(self.fabrika, durum=durum).calistir()

    def _risk_yaz(self, makine: Makine, risk: float) -> None:
        self._yaz(
            "Bakım ajanı", "Koordinatör", Tur.RISK,
            f"{makine.id} sıradaki işte %{risk * 100:.0f} olasılıkla bozulabilir",
        )

    def _yaz(self, kimden: str, kime: str, tur: Tur, icerik: str) -> None:
        self.mesajlar.append(Mesaj(self._zaman, kimden, kime, tur, icerik))


def _anahtar(durum: Durum, plan: Plan) -> tuple:
    """Takas aramasının sonucunu belirleyen her şey; bitmiş işler kalanlardan bellidir."""
    return (
        durum.zaman,
        tuple(durum.makineler.items()),
        durum.dagitilacak,
        tuple(plan.atamalar.items()),
        tuple(plan.one_alinan.items()),
        tuple(plan.rotalar.items()),
    )


def _is_adi(is_: Is) -> str:
    return f"{is_.siparis.id} {is_.adim.islem}"
