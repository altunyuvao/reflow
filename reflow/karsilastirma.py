"""Yöntemleri aynı günlerde karşılaştıran deneyler."""

import os
import random
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

from .ajanlar import Koordinator, Mesaj, Onay
from .arizalar import Ariza, Uzama, gunun_arizalari, rastgele_arizalar, rastgele_sabah
from .modeller import Fabrika, Siparis
from .planlama import sabit_plan
from .simulasyon import Simulasyon, Sonuc
from .takas import TAKAS_DENEMESI
from .tahmin import Gozlem, OgrenenTahmin, Tahmin, varsayilan_tahmin


@dataclass(frozen=True)
class Karsilastirma:
    arizalar: tuple[Ariza, ...]
    sabit: Sonuc  # her iş ilk plandaki makinesini bekler
    kural: Sonuc  # etkilenen işler tek tek en erken bitiren makineye gider
    ajan: Sonuc  # ajanlar pazarlık eder
    mesajlar: tuple[Mesaj, ...]


def karsilastir(
    fabrika: Fabrika,
    arizalar: Iterable[Ariza],
    onay: Onay = lambda oneri: True,
    takas: int = TAKAS_DENEMESI,
    uzamalar: tuple[Uzama, ...] = (),
    gelenler: tuple[Siparis, ...] = (),
) -> Karsilastirma:
    arizalar = tuple(arizalar)
    olaylar = {"arizalar": arizalar, "uzamalar": uzamalar, "gelenler": gelenler}
    ilk_plan = Simulasyon(fabrika).calistir()
    koordinator = Koordinator(fabrika, onay, takas=takas)
    return Karsilastirma(
        arizalar,
        Simulasyon(fabrika, sabit_plan(ilk_plan), **olaylar).calistir(),
        Simulasyon(fabrika, **olaylar).calistir(),
        Simulasyon(fabrika, **olaylar, yonetici=koordinator).calistir(),
        tuple(koordinator.mesajlar),
    )


def deney(fabrika: Fabrika, adet: int) -> list[tuple[float, float, float]]:
    """0'dan başlayan tohumlarla `adet` rastgele senaryonun ağırlıklı gecikmeleri.

    Her demet (ilk plan, basit kural, ajanlar) sırasındadır; önerilen planlar
    otomatik onaylanır. Senaryolar birbirinden bağımsız olduğu için paralel çalışır.
    """
    return _paralel(partial(_senaryo, fabrika), adet)


def _paralel(senaryo, adet: int) -> list:
    isci = min(8, os.cpu_count() or 1)
    with ProcessPoolExecutor(isci) as havuz:
        return list(havuz.map(senaryo, range(adet), chunksize=max(1, min(5, adet // isci))))


def _senaryo(fabrika: Fabrika, tohum: int) -> tuple[float, float, float]:
    k = karsilastir(fabrika, rastgele_arizalar(fabrika, tohum))
    return tuple(s.agirlikli_gecikme for s in (k.sabit, k.kural, k.ajan))


def olay_deneyi(fabrika: Fabrika, adet: int) -> list[tuple[float, float, float]]:
    """`deney` gibi, ama her günde uzayan bir tamir ve acil bir sipariş vardır."""
    return _paralel(partial(_olayli_senaryo, fabrika), adet)


def _olayli_senaryo(fabrika: Fabrika, tohum: int) -> tuple[float, float, float]:
    rastgele = random.Random(tohum)
    yarisi = int(max(s.teslim for s in fabrika.siparisler)) // 2
    makine = rastgele.choice(fabrika.makineler).id
    ariza = Ariza(makine, rastgele.randint(0, yarisi), rastgele.randint(30, 90))
    # Tamirin uzayacağı, bitmesine az kala öğrenilir.
    uzama = Uzama(makine, ariza.baslangic + ariza.sure * 0.8, rastgele.randint(30, 90))
    urun = rastgele.choice(list(dict.fromkeys(s.urun for s in fabrika.siparisler)))
    gelis = rastgele.randint(0, yarisi)
    teslim = gelis + 2 * sum(a.sure for a in urun.adimlar)
    acil = Siparis("ACIL", urun, teslim, 3, gelis=gelis)
    k = karsilastir(fabrika, [ariza], uzamalar=(uzama,), gelenler=(acil,))
    return tuple(s.agirlikli_gecikme for s in (k.sabit, k.kural, k.ajan))


@dataclass(frozen=True)
class GunOzeti:
    gecikme: float
    ariza: int
    bakim: int


def bakim_deneyi(
    fabrika: Fabrika, adet: int, dunya: str = "bilinen"
) -> list[tuple[GunOzeti, GunOzeti]]:
    """Bakım ajanı olmadan ve onunla geçen günler; `dunya` için bkz. arizalar.DUNYALAR.

    Ajan, deneyden önce aynı dünyada geçmiş günlerden arızaların nasıl olduğunu öğrenir.
    """
    tahmin = OgrenenTahmin(varsayilan_tahmin(), gecmisi_topla(fabrika, dunya))
    return _paralel(partial(_bakim_senaryosu, fabrika, tahmin, dunya), adet)


GECMIS_GUN = 30


def gecmisi_topla(fabrika: Fabrika, dunya: str, gun: int = GECMIS_GUN) -> list[Gozlem]:
    """Bakım yapılmayan geçmiş günlerde her makinenin işleri. Deney günleriyle çakışmaz."""
    gozlemler = []
    for tohum in range(1_000_000, 1_000_000 + gun):
        f = rastgele_sabah(fabrika, tohum)
        omurler, arizalar = gunun_arizalari(f, tohum, dunya)
        sonuc = Simulasyon(f, arizalar=arizalar, omurler=omurler).calistir()
        for m in f.makineler:
            asinma = m.asinma
            isler = [(k.baslangic, k.is_.sure(m), False) for k in sonuc.kayitlar if k.makine is m]
            yarim = {k.bitis: k for k in sonuc.yarim_kalanlar if k.makine is m}
            for d in sonuc.duruslar:
                if d.makine_id == m.id and d.baslangic < sonuc.toplam_sure:
                    k = yarim.get(d.baslangic)  # boştayken de bozulmuş olabilir
                    isler.append((d.baslangic, k.is_.sure(m) if k else 1.0, True))
            for _, sure, bozuldu in sorted(isler):
                gozlemler.append(Gozlem(m, asinma, sure, bozuldu))
                asinma = 0.0 if bozuldu else asinma + sure
    return gozlemler


def _bakim_senaryosu(
    fabrika: Fabrika, tahmin: Tahmin, dunya: str, tohum: int
) -> tuple[GunOzeti, GunOzeti]:
    fabrika = rastgele_sabah(fabrika, tohum)
    omurler, arizalar = gunun_arizalari(fabrika, tohum, dunya)
    return tuple(
        _ozetle(
            Simulasyon(
                fabrika, arizalar=arizalar, yonetici=Koordinator(fabrika, risk=r), omurler=omurler
            )
        )
        for r in (None, tahmin)
    )


def _ozetle(simulasyon: Simulasyon) -> GunOzeti:
    sonuc = simulasyon.calistir()
    # Son iş bittikten sonraki arızalar güne dahil değildir.
    duruslar = [d for d in sonuc.duruslar if d.baslangic < sonuc.toplam_sure]
    bakim = sum(d.bakim for d in duruslar)
    return GunOzeti(sonuc.agirlikli_gecikme, len(duruslar) - bakim, bakim)
