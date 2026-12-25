"""Ekranda izlenen bir üretim günü: saat, arızalar ve kullanıcı kararları.

Simülasyon aynı arıza ve cevaplarla hep aynı sonucu verir. Bu yüzden günü adım
adım saklamak yerine her değişiklikte baştan hesaplar, ekranda yalnızca saati
ilerletiriz. Cevabı bilinmeyen bir öneriye gelince hesap durur ve kullanıcı beklenir.
"""

from dataclasses import dataclass
from enum import Enum

from .ajanlar import Koordinator, Mesaj, Oneri
from .arizalar import Ariza
from .modeller import Fabrika, Is, Makine, Siparis
from .planlama import sabit_plan
from .simulasyon import Simulasyon, Sonuc


class MakineHali(Enum):
    CALISIYOR = "Çalışıyor"
    BOS = "Boş"
    BOZUK = "Bozuk"


@dataclass(frozen=True)
class MakineGorunumu:
    hal: MakineHali
    is_: Is | None = None
    bitis: float | None = None  # işin veya tamirin bitişi


class _OnayBekleniyor(Exception):
    """Simülasyonu, kullanıcı cevap verene kadar yarıda keser."""


class Oturum:
    def __init__(self, fabrika: Fabrika):
        self.fabrika = fabrika
        self.zaman = 0.0
        self.arizalar: tuple[Ariza, ...] = ()
        self.bekleyen: Oneri | None = None
        self.mesajlar: tuple[Mesaj, ...] = ()
        self.ilk_plan = Simulasyon(fabrika).calistir()
        self.sonuc = self.ilk_plan
        self._cevaplar: list[bool] = []

    @property
    def bitti(self) -> bool:
        return self.bekleyen is None and self.zaman >= self.sonuc.toplam_sure

    @property
    def gosterilen(self) -> Sonuc:
        """Onay bekleniyorsa önerilen plan, yoksa geçerli plan."""
        return self.bekleyen.tahmin if self.bekleyen else self.sonuc

    def ilerle(self, dakika: float) -> None:
        """Saati ilerletir. Onay beklerken saat durur, gün bitince ilerlemez."""
        if self.bekleyen is None:
            self.zaman = min(self.zaman + dakika, max(self.zaman, self.sonuc.toplam_sure))

    def boz(self, makine_id: str, sure: float) -> None:
        if self.bekleyen:
            raise ValueError("Önce bekleyen öneriyi cevapla")
        makine = next((m for m in self.fabrika.makineler if m.id == makine_id), None)
        if makine is None:
            raise ValueError(f"Tanımsız makine: {makine_id}")
        if self.makine_gorunumu(makine).hal is MakineHali.BOZUK:
            raise ValueError(f"{makine_id} zaten tamirde")
        self.arizalar += (Ariza(makine_id, self.zaman, sure),)
        self._hesapla()

    def cevapla(self, onay: bool) -> None:
        if self.bekleyen is None:
            raise ValueError("Cevap bekleyen öneri yok")
        self._cevaplar.append(onay)
        self._hesapla()

    def makine_gorunumu(self, makine: Makine) -> MakineGorunumu:
        for a in self.arizalar:
            if a.makine_id == makine.id and a.baslangic <= self.zaman < a.baslangic + a.sure:
                return MakineGorunumu(MakineHali.BOZUK, bitis=a.baslangic + a.sure)
        for k in self.sonuc.kayitlar:
            if k.makine == makine and k.baslangic <= self.zaman < k.bitis:
                return MakineGorunumu(MakineHali.CALISIYOR, k.is_, k.bitis)
        return MakineGorunumu(MakineHali.BOS)

    def biten_siparisler(self) -> list[Siparis]:
        return [s for s in self.fabrika.siparisler if self.sonuc.bitis(s) <= self.zaman]

    def tepkisiz_gecikme(self) -> float:
        """Aynı arızalarda ilk plana bağlı kalınsaydı oluşacak ağırlıklı gecikme."""
        sabit = Simulasyon(self.fabrika, sabit_plan(self.ilk_plan), self.arizalar)
        return sabit.calistir().agirlikli_gecikme

    def _hesapla(self) -> None:
        cevaplar = iter(self._cevaplar)
        self.bekleyen = None

        def onay(oneri: Oneri) -> bool:
            cevap = next(cevaplar, None)
            if cevap is None:
                self.bekleyen = oneri
                raise _OnayBekleniyor
            return cevap

        koordinator = Koordinator(self.fabrika, onay)
        simulasyon = Simulasyon(self.fabrika, arizalar=self.arizalar, yonetici=koordinator)
        try:
            self.sonuc: Sonuc = simulasyon.calistir()
        except _OnayBekleniyor:
            pass  # karar verilene kadar eski plan geçerli kalır
        self.mesajlar = tuple(koordinator.mesajlar)
