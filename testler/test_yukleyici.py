import copy

import pytest

from reflow.yukleyici import FabrikaHatasi, fabrika_olustur

GECERLI = {
    "ad": "Deneme",
    "acilis": "08:00",
    "makineler": [{"id": "A", "islemler": {"kesim": 2}}],
    "urunler": [{"ad": "Kutu", "adimlar": [{"islem": "kesim", "sure": 10}]}],
    "siparisler": [{"id": "S1", "urun": "Kutu", "teslim": "09:30"}],
}


def test_gecerli_dosya_okunur():
    fabrika = fabrika_olustur(GECERLI)
    assert fabrika.siparisler[0].teslim == 90
    assert fabrika.siparisler[0].oncelik == 1
    assert fabrika.saat(90) == "09:30"
    assert fabrika.saat(17 * 60) == "01:00 (+1 gün)"


@pytest.mark.parametrize(
    "bolum, degisiklik, beklenen",
    [
        ("siparisler", {"teslim": 840}, "tırnak"),
        ("siparisler", {"teslim": "07:00"}, "açılıştan sonra"),
        ("siparisler", {"urun": "Yok"}, "tanımsız ürün"),
        ("siparisler", {"oncelik": 9}, "öncelik"),
        ("makineler", {"islemler": {"delme": 1}}, "yapabilen makine yok"),
        ("makineler", {"islemler": {"kesim": 0}}, "sıfırdan büyük"),
    ],
)
def test_hatali_dosya_aciklanir(bolum, degisiklik, beklenen):
    veri = copy.deepcopy(GECERLI)
    veri[bolum][0].update(degisiklik)
    with pytest.raises(FabrikaHatasi, match=beklenen):
        fabrika_olustur(veri)


def test_tekrarlanan_siparis_reddedilir():
    veri = copy.deepcopy(GECERLI)
    veri["siparisler"] *= 2
    with pytest.raises(FabrikaHatasi, match="birden çok"):
        fabrika_olustur(veri)
