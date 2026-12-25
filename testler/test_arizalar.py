from itertools import pairwise
from pathlib import Path

import pytest

from reflow.arizalar import Ariza, rastgele_arizalar
from reflow.karsilastirma import karsilastir
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_olustur, fabrika_yukle

FABRIKALAR = sorted((Path(__file__).parent.parent / "fabrikalar").glob("*.yaml"))


@pytest.fixture
def iki_makine():
    """Aynı hızda iki makine, 30 dakikalık üç iş. İlk plan: A -> S1, S3; B -> S2."""
    return fabrika_olustur(
        {
            "ad": "İki makine",
            "acilis": "08:00",
            "makineler": [{"id": i, "islemler": {"kesim": 1}} for i in "AB"],
            "urunler": [{"ad": "Kutu", "adimlar": [{"islem": "kesim", "sure": 30}]}],
            "siparisler": [
                {"id": "S1", "urun": "Kutu", "teslim": "08:35"},
                {"id": "S2", "urun": "Kutu", "teslim": "08:40"},
                {"id": "S3", "urun": "Kutu", "teslim": "09:10"},
            ],
        }
    )


def bitisler(sonuc):
    return [sonuc.bitis(s) for s in sonuc.fabrika.siparisler]


def test_elle_hesaplanan_ariza(iki_makine):
    """A 10. dakikada bozulur, 70'te düzelir.

    İlk plan:     A tamirden sonra S1'i baştan yapar 70-100, S3 100-130.
    Yeniden plan: B'de S2 0-30, S1 30-60, S3 60-90.
    """
    k = karsilastir(iki_makine, [Ariza("A", 10, 60)])
    assert bitisler(k.sabit) == [100, 30, 130]
    assert k.sabit.agirlikli_gecikme == 65 + 60
    assert bitisler(k.kural) == [60, 30, 90]
    assert k.kural.agirlikli_gecikme == 25 + 20
    assert [(y.baslangic, y.bitis) for y in k.kural.yarim_kalanlar] == [(0, 10)]


def test_kisa_arizada_tamiri_beklemek_secilebilir(iki_makine):
    """5 dakikalık tamirde A'yı beklemek (45), B'nin sırasından (60) daha erken biter."""
    sonuc = Simulasyon(iki_makine, arizalar=[Ariza("A", 10, 5)]).calistir()
    s1 = next(k for k in sonuc.kayitlar if k.is_.siparis.id == "S1")
    assert (s1.makine.id, s1.baslangic, s1.bitis) == ("A", 15, 45)


def test_tam_ariza_aninda_biten_is_tamamlanmis_sayilir(iki_makine):
    sonuc = Simulasyon(iki_makine, arizalar=[Ariza("A", 30, 60)]).calistir()
    assert bitisler(sonuc)[0] == 30
    assert not sonuc.yarim_kalanlar


def test_tamirdeyken_tekrar_bozulan_makine_gec_tamiri_bekler(iki_makine):
    k = karsilastir(iki_makine, [Ariza("A", 10, 60), Ariza("A", 20, 10), Ariza("A", 40, 60)])
    assert bitisler(k.sabit) == [130, 30, 160]


def test_hatali_ariza_reddedilir(iki_makine):
    with pytest.raises(ValueError, match="tanımsız makine"):
        Simulasyon(iki_makine, arizalar=[Ariza("Z", 0, 10)])
    with pytest.raises(ValueError, match="sıfırdan büyük"):
        Ariza("A", 0, 0)


@pytest.mark.parametrize("ilk_tohum", [0, 25, 50, 75])
@pytest.mark.parametrize("yol", FABRIKALAR, ids=lambda yol: yol.stem)
def test_rastgele_arizalarda_kurallar_bozulmaz(yol, ilk_tohum):
    fabrika = fabrika_yukle(yol)
    for tohum in range(ilk_tohum, ilk_tohum + 25):
        arizalar = rastgele_arizalar(fabrika, tohum, adet=4)
        k = karsilastir(fabrika, arizalar)
        for sonuc in (k.sabit, k.kural, k.ajan):
            _kurallari_denetle(sonuc, arizalar)
        assert Simulasyon(fabrika, arizalar=arizalar).calistir() == k.kural


def _kurallari_denetle(sonuc, arizalar):
    # Her adım tam bir kez tamamlanır ve bir önceki adım bitmeden başlamaz.
    for siparis in sonuc.fabrika.siparisler:
        adimlar = sorted(
            (k for k in sonuc.kayitlar if k.is_.siparis == siparis), key=lambda k: k.is_.adim_no
        )
        assert [k.is_.adim_no for k in adimlar] == list(range(len(siparis.urun.adimlar)))
        assert all(a.bitis <= b.baslangic for a, b in pairwise(adimlar))
    for makine in sonuc.fabrika.makineler:
        isler = [k for k in sonuc.kayitlar + sonuc.yarim_kalanlar if k.makine == makine]
        isler.sort(key=lambda k: k.baslangic)
        assert all(makine.yapabilir_mi(k.is_.adim.islem) for k in isler)
        assert all(a.bitis <= b.baslangic for a, b in pairwise(isler))
        # Tamir sırasında hiçbir iş yapılmaz.
        for a in arizalar:
            if a.makine_id == makine.id:
                assert all(
                    k.bitis <= a.baslangic or k.baslangic >= a.baslangic + a.sure for k in isler
                )
