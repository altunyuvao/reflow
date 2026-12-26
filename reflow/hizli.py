"""Bir planın sonucunu SimPy'yi çalıştırmadan, yaklaşık on kat hızlı hesaplar.

Takas turu binlerce planı yalnızca gecikmelerine bakarak karşılaştırır. Her adımın
makinesi ve siparişlerin sırası belli olduğu, yeni arıza da olmadığı için günün kalanı
küçük bir olay döngüsüyle oynatılabilir. Kurallar simulasyon.py ile aynıdır; seçilen
plan sonunda asıl simülasyonla yeniden hesaplanır.
"""

from collections.abc import Mapping
from heapq import heappop, heappush

from .modeller import Fabrika, Is
from .simulasyon import Durum

AN = 1e-9
Adim = tuple[str, int]  # (sipariş, adım no)


class HizliHesap:
    def __init__(self, fabrika: Fabrika, durum: Durum, kalan: set[Adim]):
        """`kalan`: henüz başlamamış adımlar. Kuyruktakiler `durum` içinde hazır bekler."""
        self._zaman = durum.zaman
        self._siparisler = {s.id: s for s in fabrika.siparisler}
        self._sinir = {}  # adım -> en çok bekleme
        self._akis = {}
        self._sonrakiler = {}
        self._bekledigi = {}  # adım -> bitmesi gereken kalan adım sayısı
        self._kaynak = {}  # akan adım -> onu besleyen adım
        self._sureler: dict[tuple[Adim, str], tuple[float, float]] = {}
        suren = {(m.aktif.siparis.id, m.aktif.adim_no) for m in durum.makineler.values() if m.aktif}
        for s in fabrika.siparisler:
            for no, a in enumerate(s.urun.adimlar):
                adim = s.id, no
                self._sonrakiler[adim] = [
                    (s.id, n) for n in s.urun.sonrakiler[no] if (s.id, n) in kalan
                ]
                if adim not in kalan:
                    continue
                self._bekledigi[adim] = sum(
                    (s.id, o) in kalan or (s.id, o) in suren for o in a.onceki
                )
                self._sinir[adim] = a.en_cok_bekleme if a.onceki else None
                self._akis[adim] = a.akis
                if a.akis is not None:
                    self._kaynak[adim] = s.id, a.onceki[0]
                is_ = Is(s, no)
                for m in fabrika.uygun_makineler(a.islem):
                    self._sureler[adim, m.id] = is_.sure(m), m.hazirlik.get(a.islem, 0.0)
        self._hazirlar = [
            ((i.siparis.id, i.adim_no), i.hazir)
            for isler in (*(m.kuyruk for m in durum.makineler.values()), durum.dagitilacak)
            for i in isler
        ]
        self._makineler = [
            (k, (m.aktif.siparis.id, m.aktif.adim_no) if m.aktif else None, m.mesgul_bitis,
             m.tamir_bitis, m.son_urun, m.baslangic + m.hazirlik)
            for k, m in durum.makineler.items()
        ]
        self._urun = {s.id: s.urun.ad for s in fabrika.siparisler}
        self._biten = {}
        for k in durum.kayitlar:
            kimlik = k.is_.siparis.id
            self._biten[kimlik] = max(k.bitis, self._biten.get(kimlik, 0.0))

    def dene(self, yer: Mapping[str, int], makine: Mapping[Adim, str]) -> dict[str, float] | None:
        """Sipariş -> bitiş. Bir ürün beklerken bozulacaksa None: o günü simülasyon hesaplar."""
        bitis = dict(self._biten)
        bekledigi = dict(self._bekledigi)
        sonrakiler, sureler, akis = self._sonrakiler, self._sureler, self._akis
        kuyruk: dict[str, list] = {}
        son_urun, mesgul, calisan = {}, {}, {}  # calisan: adım -> bitişi
        olaylar: list = []  # (an, sıra no, makine, biten adım, hazır olan adım)
        verilen = set()  # hazır olmuş adımlar
        no = 0

        def hazir(adim: Adim, an: float) -> None:
            nonlocal no
            verilen.add(adim)
            no += 1
            heappush(kuyruk[makine[adim]], (yer[adim[0]], no, adim, an))

        def akit(adim: Adim, basla: float, bit: float) -> None:
            nonlocal no
            for s in sonrakiler[adim]:
                if akis[s] is not None and s not in verilen and basla + akis[s] < bit:
                    verilen.add(s)
                    no += 1
                    heappush(olaylar, (max(self._zaman, basla + akis[s]), no, None, None, s))

        for kimlik, *_ in self._makineler:
            kuyruk[kimlik] = []
        for adim, an in self._hazirlar:
            hazir(adim, an)
        for kimlik, aktif, bit, tamir, urun, basladi in self._makineler:
            son_urun[kimlik] = urun
            mesgul[kimlik] = False
            if tamir > self._zaman or aktif:
                mesgul[kimlik] = True
                no += 1
                son = tamir if tamir > self._zaman else bit
                heappush(olaylar, (son, no, kimlik, aktif, None))
                if aktif:
                    calisan[aktif] = bit
                    akit(aktif, basladi, bit)

        an = self._zaman
        while True:
            for kimlik, sira in kuyruk.items():
                if not sira or mesgul[kimlik]:
                    continue
                _, _, adim, hazir_an = heappop(sira)
                sinir = self._sinir[adim]
                if sinir is not None and an - hazir_an > sinir + AN:
                    return None
                sure, ayar = sureler[adim, kimlik]
                urun = self._urun[adim[0]]
                if son_urun[kimlik] in (None, urun):
                    ayar = 0.0
                bit = an + ayar + sure
                if akis[adim] is not None:
                    kaynak = calisan.get(self._kaynak[adim])
                    if kaynak is not None:
                        bit = max(bit, kaynak + akis[adim])
                son_urun[kimlik] = urun
                mesgul[kimlik] = True
                calisan[adim] = bit
                no += 1
                heappush(olaylar, (bit, no, kimlik, adim, None))
                if sonrakiler[adim]:
                    akit(adim, an + ayar, bit)
            if not olaylar:
                return bitis
            an = olaylar[0][0]
            while olaylar and olaylar[0][0] <= an + AN:
                _, _, kimlik, adim, akan = heappop(olaylar)
                if akan:
                    no += 1
                    heappush(kuyruk[makine[akan]], (yer[akan[0]], no, akan, an))
                    continue
                mesgul[kimlik] = False
                if adim is None:  # tamir veya bakım bitti
                    continue
                del calisan[adim]
                bitis[adim[0]] = max(an, bitis.get(adim[0], 0.0))
                for s in sonrakiler[adim]:
                    bekledigi[s] -= 1
                    if not bekledigi[s] and s not in verilen:
                        hazir(s, an)

    def puan(self, bitis: Mapping[str, float]) -> float:
        """Ağırlıklı gecikme."""
        return sum(
            max(0.0, bitis[s.id] - s.teslim) * s.oncelik for s in self._siparisler.values()
        )
