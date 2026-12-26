"""Hızlı hesap, asıl simülasyonla aynı bitiş saatlerini vermeli."""

import random
from pathlib import Path

import pytest

from reflow.hizli import HizliHesap
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_yukle

FABRIKALAR = sorted((Path(__file__).parent.parent / "fabrikalar").glob("*.yaml"))


class Fotograf(Exception):
    pass


class Fotografci:
    """Arıza anındaki durumu yakalayan sahte yönetici."""

    def arizayi_yonet(self, ariza, once, sonra, etkilenen):
        raise Fotograf(sonra, etkilenen)

    def riskli_mi(self, *_):
        return False


@pytest.mark.parametrize("yol", FABRIKALAR, ids=lambda y: y.stem)
def test_simulasyonla_ayni(yol):
    from dataclasses import replace

    from reflow.arizalar import Ariza
    from reflow.takas import yerlestir

    f = fabrika_yukle(yol)
    rastgele = random.Random(1)
    karsilastirilan = 0
    for _ in range(25):
        ariza = Ariza(rastgele.choice(f.makineler).id, rastgele.uniform(0, 200), 60)
        with pytest.raises(Fotograf) as yakalanan:
            Simulasyon(f, arizalar=[ariza], yonetici=Fotografci()).calistir()
        durum, etkilenen = yakalanan.value.args
        durum = yerlestir(durum, {i: ariza.makine_id for i in etkilenen})
        bekleyen = {(i.siparis.id, i.adim_no): i for m in durum.makineler.values() for i in m.kuyruk}
        baslamis = {(k.is_.siparis.id, k.is_.adim_no) for k in durum.kayitlar} | {
            (m.aktif.siparis.id, m.aktif.adim_no) for m in durum.makineler.values() if m.aktif
        }
        kalan = {(s.id, no) for s in f.siparisler for no in range(len(s.urun.adimlar))}
        kalan -= {a for a in baslamis if a not in bekleyen}
        siparis = {s.id: s for s in f.siparisler}
        hesap = HizliHesap(f, durum, kalan)
        for _ in range(8):
            makine = {
                (s, no): rastgele.choice(f.uygun_makineler(siparis[s].urun.adimlar[no].islem)).id
                for s, no in sorted(kalan)
            }
            sira = [s.id for s in f.siparisler]
            rastgele.shuffle(sira)
            yer = {s: i for i, s in enumerate(sira)}
            bitis = hesap.dene(yer, makine)
            if bitis is None:
                continue
            yeni = yerlestir(durum, {i: makine[a] for a, i in bekleyen.items()})
            rota = {a: m for a, m in makine.items() if a not in bekleyen}
            sonuc = Simulasyon(f, durum=replace(yeni, one_alinan=yer, rotalar=rota)).calistir()
            assert hesap.puan(bitis) == pytest.approx(sonuc.agirlikli_gecikme, abs=1e-3)
            karsilastirilan += 1
    assert karsilastirilan > 20
