"""Ajanların planı mümkün olan en iyi plana ne kadar yakın?

Arızadan sonra kalan bütün işler OR-Tools CP-SAT ile yeniden sıralanır. Çözücü süre
sınırında kesilirse bulduğu plan en iyisi olmayabilir; alt sınır, hiçbir planın
ondan daha az gecikemeyeceğini kanıtlar.

Hazırlık, bekleme sınırı veya sürekli akış olan fabrikalar bu modelin dışındadır.
"""

import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial

from ortools.sat.python import cp_model

from .ajanlar import Koordinator
from .arizalar import rastgele_arizalar
from .modeller import Fabrika, Is
from .simulasyon import Durum, Simulasyon, Sonuc

BIRIM = 60  # çözücü tam sayı ister: süreler saniyeye çevrilir
IS_PARCACIGI = 4


@dataclass(frozen=True)
class Cozum:
    gecikme: float
    alt_sinir: float
    kanitlandi: bool  # daha iyisinin olmadığı kesin mi?


@dataclass(frozen=True)
class OptimumOzeti:
    kural: float
    ajan: float
    ajan_suresi: float  # saniye
    cozum: Cozum


def en_iyi_plan(fabrika: Fabrika, durum: Durum, sure_siniri: float, ornek: Sonuc) -> Cozum:
    """`durum` anından sonrası için ağırlıklı gecikmeyi en aza indirir.

    `ornek`, çözücüye başlangıç noktası olarak verilir; sonuç ondan kötü olamaz.
    """
    if any(m.hazirlik for m in fabrika.makineler) or any(
        a.en_cok_bekleme or a.akis for s in fabrika.siparisler for a in s.urun.adimlar
    ):
        raise ValueError("OR-Tools modeli hazırlık, bekleme sınırı ve sürekli akışı desteklemiyor")

    def tam(dakika: float) -> int:
        return round(dakika * BIRIM)

    model = cp_model.CpModel()
    simdi = tam(durum.zaman)
    ufuk = tam(max(ornek.toplam_sure, durum.zaman)) * 2 + 1
    makine_isleri = {m.id: [] for m in fabrika.makineler}
    for kimlik, m in durum.makineler.items():
        serbest = max(simdi, tam(m.tamir_bitis), tam(m.mesgul_bitis) if m.aktif else 0)
        if serbest > simdi:
            makine_isleri[kimlik].append(
                model.new_fixed_size_interval_var(simdi, serbest - simdi, f"dolu_{kimlik}")
            )

    ornek_yeri = {(k.is_.siparis.id, k.is_.adim_no): k for k in ornek.kayitlar}
    hedef = []
    for siparis in fabrika.siparisler:
        bitisler = {no: tam(b) for no, b in _baslamis_adimlar(durum, siparis).items()}
        for no, adim in enumerate(siparis.urun.adimlar):
            if no in bitisler:
                continue
            is_ = Is(siparis, no)
            ad = f"{siparis.id}_{no}"
            yer = ornek_yeri[siparis.id, no]
            baslangic = model.new_int_var(simdi, ufuk, f"bas_{ad}")
            son = model.new_int_var(simdi, ufuk, f"son_{ad}")
            for onceki in adim.onceki:
                model.add(baslangic >= bitisler[onceki])
            model.add_hint(baslangic, tam(yer.baslangic))
            model.add_hint(son, tam(yer.bitis))
            secimler = []
            for m in fabrika.uygun_makineler(is_.adim.islem):
                secildi = model.new_bool_var(f"{ad}_{m.id}")
                model.add_hint(secildi, yer.makine.id == m.id)
                makine_isleri[m.id].append(
                    model.new_optional_interval_var(
                        baslangic, tam(is_.sure(m)), son, secildi, f"is_{ad}_{m.id}"
                    )
                )
                secimler.append(secildi)
            model.add_exactly_one(secimler)
            bitisler[no] = son
        gecikme = model.new_int_var(0, ufuk, f"gecikme_{siparis.id}")
        for bitis in bitisler.values():
            model.add(gecikme >= bitis - tam(siparis.teslim))
        hedef.append(siparis.oncelik * gecikme)

    for isler in makine_isleri.values():
        model.add_no_overlap(isler)
    model.minimize(sum(hedef))

    cozucu = cp_model.CpSolver()
    cozucu.parameters.max_time_in_seconds = sure_siniri
    cozucu.parameters.num_workers = IS_PARCACIGI
    durum_kodu = cozucu.solve(model)
    if durum_kodu not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"OR-Tools plan bulamadı: {cozucu.status_name(durum_kodu)}")
    return Cozum(
        cozucu.objective_value / BIRIM,
        max(0.0, cozucu.best_objective_bound / BIRIM),
        durum_kodu == cp_model.OPTIMAL,
    )


def _baslamis_adimlar(durum: Durum, siparis) -> dict[int, float]:
    """Siparişin bitmiş veya sürmekte olan adımları ve bitiş anları."""
    return {
        **{k.is_.adim_no: k.bitis for k in durum.kayitlar if k.is_.siparis == siparis},
        **{
            m.aktif.adim_no: m.mesgul_bitis
            for m in durum.makineler.values()
            if m.aktif and m.aktif.siparis == siparis
        },
    }


class _Gozlemci(Koordinator):
    """Çözücüye aynı başlangıç noktasını verebilmek için arıza anını saklar."""

    an: Durum | None = None

    def arizayi_yonet(self, ariza, once, sonra, etkilenen):
        self.an = replace(sonra, dagitilacak=etkilenen)
        basla = time.perf_counter()
        plan = super().arizayi_yonet(ariza, once, sonra, etkilenen)
        self.sure = time.perf_counter() - basla
        return plan


def optimum_deneyi(fabrika: Fabrika, adet: int, sure_siniri: float = 10) -> list[OptimumOzeti]:
    """Her senaryoda tek arıza: basit kural, ajanlar ve OR-Tools."""
    isci = max(1, min(adet, (os.cpu_count() or 1) // IS_PARCACIGI))
    with ProcessPoolExecutor(isci) as havuz:
        return list(havuz.map(partial(_senaryo, fabrika, sure_siniri), range(adet)))


def _senaryo(fabrika: Fabrika, sure_siniri: float, tohum: int) -> OptimumOzeti:
    arizalar = rastgele_arizalar(fabrika, tohum, adet=1)
    gozlemci = _Gozlemci(fabrika)
    ajan = Simulasyon(fabrika, arizalar=arizalar, yonetici=gozlemci).calistir()
    return OptimumOzeti(
        Simulasyon(fabrika, arizalar=arizalar).calistir().agirlikli_gecikme,
        ajan.agirlikli_gecikme,
        gozlemci.sure,
        en_iyi_plan(fabrika, gozlemci.an, sure_siniri, ajan),
    )
