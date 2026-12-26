"""Ekranda izlenen bir üretim günü: saat, olaylar ve kullanıcı kararları.

Simülasyon aynı olay ve cevaplarla hep aynı sonucu verir. Bu yüzden günü adım
adım saklamak yerine her değişiklikte baştan hesaplar, ekranda yalnızca saati
ilerletiriz. Cevabı bilinmeyen bir öneriye gelince hesap durur ve kullanıcı beklenir.

Hesap saatin ilerisine geçtiği için, saati gelmemiş olay ve mesajlar gösterilmez.
"""

import re
from dataclasses import dataclass
from enum import Enum

from .ajanlar import KararKaydi, Koordinator, Mesaj, Oneri
from .arizalar import Ariza, Uzama, gercek_omurler
from .modeller import Fabrika, Is, Makine, Siparis, Urun
from .planlama import sabit_plan
from .simulasyon import Kayit, Simulasyon, Sonuc
from .tahmin import varsayilan_tahmin

AN = 1e-6


class MakineHali(Enum):
    CALISIYOR = "Çalışıyor"
    BOS = "Boş"
    BAKIMDA = "Bakımda"
    BOZUK = "Bozuk"


@dataclass(frozen=True)
class MakineGorunumu:
    hal: MakineHali
    is_: Is | None = None
    bitis: float | None = None  # işin, bakımın veya tamirin bitişi
    risk: float = 0.0  # süren veya sıradaki işte bozulma olasılığı


class _OnayBekleniyor(Exception):
    """Simülasyonu, kullanıcı cevap verene kadar yarıda keser."""


class Oturum:
    def __init__(self, fabrika: Fabrika, tohum: int = 0):
        self.fabrika = fabrika
        self.zaman = 0.0
        self.arizalar: tuple[Ariza, ...] = ()  # kullanıcının bozduğu makineler
        self.uzamalar: tuple[Uzama, ...] = ()
        self.gelenler: tuple[Siparis, ...] = ()
        self.ilk_plan = Simulasyon(fabrika).calistir()
        self._omurler = gercek_omurler(fabrika, tohum)
        self._tahmin = varsayilan_tahmin()
        self._cevaplar: dict[tuple, bool] = {}
        self._bellek: dict = {}  # bulunmuş takas planları
        self._hesapla()

    @property
    def bekleyen(self) -> Oneri | None:
        if self._oneri and self.zaman >= self._oneri.zaman - AN:
            return self._oneri
        return None

    @property
    def sonuc(self) -> Sonuc:
        """Şu ana kadar olanlar ve geçerli plana göre günün kalanı."""
        return next(s for an, s in reversed(self._ongoruler) if an <= self.zaman + AN)

    @property
    def gosterilen(self) -> Sonuc:
        """Onay bekleniyorsa önerilen plan, yoksa geçerli plan."""
        return self.bekleyen.tahmin if self.bekleyen else self.sonuc

    @property
    def kararlar(self) -> list[KararKaydi]:
        return [k for k in self._kararlar if k.zaman <= self.zaman + AN]

    @property
    def mesajlar(self) -> list[Mesaj]:
        return [m for m in self._mesajlar if m.zaman <= self.zaman + AN]

    @property
    def bitti(self) -> bool:
        return self._oneri is None and self.zaman >= self._son_an - AN

    @property
    def _son_an(self) -> float:
        """Saatin kullanıcıya sormadan gelebileceği en ileri an."""
        return self._oneri.zaman if self._oneri else self._ongoruler[-1][1].toplam_sure

    @property
    def sonraki_durak(self) -> float:
        """Ekranın kendi başına ilerleyebileceği son an; orada yeni bir olay var."""
        olaylar = [an for an, _ in self._ongoruler if an > self.zaman + AN]
        return min([*olaylar, self._son_an])

    def ilerle(self, dakika: float) -> None:
        """Saati ilerletir. Onay beklerken durur, gün bitince ilerlemez."""
        self.zaman = max(self.zaman, min(self.zaman + dakika, self._son_an))

    def boz(self, makine_id: str, sure: float) -> None:
        if self._hal(makine_id) in (MakineHali.BOZUK, MakineHali.BAKIMDA):
            raise ValueError(f"{makine_id} zaten çalışmıyor")
        self.arizalar += (Ariza(makine_id, self.zaman, sure),)
        self._hesapla()

    def tamiri_uzat(self, makine_id: str, sure: float) -> None:
        if self._hal(makine_id) is not MakineHali.BOZUK:
            raise ValueError(f"{makine_id} tamirde değil")
        if any(a.makine_id == makine_id and a.baslangic == self.zaman for a in self.arizalar):
            # Aynı anda iki olay olmasın: tamir henüz başladı, uzayacağı belli olamaz.
            raise ValueError("Tamir yeni başladı, biraz ilerledikten sonra uzatabilirsin")
        self.uzamalar += (Uzama(makine_id, self.zaman, sure),)
        self._hesapla()

    def siparis_ekle(self, urun: Urun, teslim: float, oncelik: int) -> Siparis:
        self._musait_mi()
        if self.bitti:
            raise ValueError("Gün bitti, yeni sipariş alınamaz")
        if teslim <= self.zaman:
            raise ValueError("Teslim saati şu andan sonra olmalı")
        siparisler = (*self.fabrika.siparisler, *self.gelenler)
        sayilar = [int(n) for s in siparisler for n in re.findall(r"\d+", s.id)]
        siparis = Siparis(f"S{max(sayilar, default=0) + 1:02d}", urun, teslim, oncelik, self.zaman)
        self.gelenler += (siparis,)
        self._hesapla()
        return siparis

    def _musait_mi(self) -> None:
        if self.bekleyen:
            raise ValueError("Önce bekleyen öneriyi cevapla")

    def _hal(self, makine_id: str) -> MakineHali:
        self._musait_mi()
        makine = next((m for m in self.fabrika.makineler if m.id == makine_id), None)
        if makine is None:
            raise ValueError(f"Tanımsız makine: {makine_id}")
        return self.makine_gorunumu(makine).hal

    def cevapla(self, onay: bool) -> None:
        if self.bekleyen is None:
            raise ValueError("Cevap bekleyen öneri yok")
        self._cevaplar[self.bekleyen.kimlik] = onay
        self._hesapla()

    def makine_gorunumu(self, makine: Makine) -> MakineGorunumu:
        # Bozulma onaydan önce de gerçektir; önerilen bakım ise henüz başlamamıştır.
        bozuldu = self.bekleyen is not None and self.bekleyen.kimlik[0] in ("ariza", "uzama")
        for d in (self.gosterilen if bozuldu else self.sonuc).duruslar:
            if d.makine_id == makine.id and d.baslangic <= self.zaman < d.bitis:
                hal = MakineHali.BAKIMDA if d.bakim else MakineHali.BOZUK
                return MakineGorunumu(hal, bitis=d.bitis)
        isler = [
            k for k in self.sonuc.kayitlar if k.makine.id == makine.id and k.bitis > self.zaman
        ]
        if not isler:
            return MakineGorunumu(MakineHali.BOS)
        k = min(isler, key=lambda k: k.baslangic)
        risk = self.risk(k)
        if k.baslangic <= self.zaman:
            return MakineGorunumu(MakineHali.CALISIYOR, k.is_, k.bitis, risk)
        return MakineGorunumu(MakineHali.BOS, risk=risk)

    def biten_siparisler(self) -> list[Siparis]:
        return [s for s in self.sonuc.fabrika.siparisler if self.sonuc.bitis(s) <= self.zaman]

    def tepkisiz_gecikme(self) -> float:
        """Aynı gün hiç yeniden planlama ve bakım yapılmasaydı ağırlıklı gecikme."""
        sabit = Simulasyon(
            self.fabrika, sabit_plan(self.ilk_plan), self.arizalar, omurler=self._omurler,
            uzamalar=self.uzamalar, gelenler=self.gelenler,
        )
        return sabit.calistir().agirlikli_gecikme

    def risk(self, is_kaydi: Kayit) -> float:
        """Makinenin bu işi yaparken bozulma olasılığı."""
        makine = is_kaydi.makine
        duruslar = [
            d.bitis for d in self.sonuc.duruslar
            if d.makine_id == makine.id and d.baslangic <= is_kaydi.baslangic
        ]
        baslangic = max(duruslar, default=0.0)
        asinma = 0.0 if duruslar else makine.asinma
        asinma += sum(
            k.is_.sure(makine) for k in self.sonuc.kayitlar
            if k.makine.id == makine.id and baslangic <= k.baslangic < is_kaydi.baslangic
        )
        return self._tahmin.olasilik(makine, asinma, is_kaydi.is_.sure(makine))

    def _hesapla(self) -> None:
        self._oneri: Oneri | None = None

        def onay(oneri: Oneri) -> bool:
            if oneri.kimlik not in self._cevaplar:
                self._oneri = oneri
                raise _OnayBekleniyor
            return self._cevaplar[oneri.kimlik]

        koordinator = Koordinator(self.fabrika, onay, self._tahmin, bellek=self._bellek)
        simulasyon = Simulasyon(
            self.fabrika, arizalar=self.arizalar, yonetici=koordinator, omurler=self._omurler,
            uzamalar=self.uzamalar, gelenler=self.gelenler,
        )
        try:
            simulasyon.calistir()
        except _OnayBekleniyor:
            pass  # karar verilene kadar eski plan geçerli kalır
        self._kararlar = koordinator.kararlar
        self._ongoruler = [(0.0, self.ilk_plan), *((k.zaman, k.secilen) for k in self._kararlar)]
        self._mesajlar = koordinator.mesajlar
