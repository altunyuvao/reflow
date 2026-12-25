from itertools import pairwise
from pathlib import Path

import pytest

from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_olustur, fabrika_yukle

FABRIKALAR = sorted((Path(__file__).parent.parent / "fabrikalar").glob("*.yaml"))


@pytest.fixture(params=FABRIKALAR, ids=lambda yol: yol.stem)
def sonuc(request):
    """Klasöre eklenen her yeni fabrika bu testlerden otomatik geçer."""
    return Simulasyon(fabrika_yukle(request.param)).calistir()


def test_her_adim_bir_kez_ve_sirayla_yapilir(sonuc):
    for siparis in sonuc.fabrika.siparisler:
        kayitlar = sorted(
            (k for k in sonuc.kayitlar if k.is_.siparis == siparis), key=lambda k: k.baslangic
        )
        assert [k.is_.adim_no for k in kayitlar] == list(range(len(siparis.urun.adimlar)))
        assert all(once.bitis <= sonra.baslangic for once, sonra in pairwise(kayitlar))


def test_makine_yalnizca_yapabildigi_isi_tek_tek_yapar(sonuc):
    for makine in sonuc.fabrika.makineler:
        kayitlar = sorted(
            (k for k in sonuc.kayitlar if k.makine == makine), key=lambda k: k.baslangic
        )
        assert all(makine.yapabilir_mi(k.is_.adim.islem) for k in kayitlar)
        assert all(once.bitis <= sonra.baslangic for once, sonra in pairwise(kayitlar))


def test_ayni_fabrika_ayni_sonucu_verir(sonuc):
    assert Simulasyon(sonuc.fabrika).calistir() == sonuc


def test_elle_hesaplanan_ornek():
    """Tek hızlı kesim, tek paketleme. Beklenen saatler elle hesaplandı.

    Kesim (hız 2): S1 0-10, S2 10-20. Paketleme: S1 10-40, S2 40-70.
    S2'nin teslimi 60. dakikada, önceliği 3: 10 dk gecikme x 3 = 30.
    """
    sonuc = Simulasyon(
        fabrika_olustur(
            {
                "ad": "Küçük",
                "acilis": "08:00",
                "makineler": [
                    {"id": "K", "islemler": {"kesim": 2}},
                    {"id": "P", "islemler": {"paketleme": 1}},
                ],
                "urunler": [
                    {
                        "ad": "Kutu",
                        "adimlar": [
                            {"islem": "kesim", "sure": 20},
                            {"islem": "paketleme", "sure": 30},
                        ],
                    }
                ],
                "siparisler": [
                    {"id": "S1", "urun": "Kutu", "teslim": "08:50"},
                    {"id": "S2", "urun": "Kutu", "teslim": "09:00", "oncelik": 3},
                ],
            }
        )
    ).calistir()
    s1, s2 = sonuc.fabrika.siparisler
    assert (sonuc.bitis(s1), sonuc.bitis(s2)) == (40, 70)
    assert sonuc.geciken_siparisler == [s2]
    assert sonuc.agirlikli_gecikme == 30
    assert sonuc.toplam_sure == 70


def test_arizasiz_gunde_gecikme_olmaz(sonuc):
    """Örnek fabrikalarda gecikme varsa nedeni arıza olmalı, kötü veri değil."""
    assert not sonuc.geciken_siparisler
