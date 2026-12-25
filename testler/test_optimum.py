from pathlib import Path

import pytest

pytest.importorskip("ortools")
from reflow.arizalar import Ariza
from reflow.optimum import _Gozlemci, _senaryo, en_iyi_plan
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_olustur, fabrika_yukle

FABRIKALAR = Path(__file__).parent.parent / "fabrikalar"


def test_elle_hesaplanan_en_iyi_plan():
    """Tek makine 10-30 arası bozuk. En iyisi acil S2'yi öne almak: 55 (S1'i önce yapmak 115)."""
    f = fabrika_olustur(
        {
            "ad": "Küçük",
            "acilis": "08:00",
            "makineler": [{"id": "A", "islemler": {"kesim": 1}}],
            "urunler": [{"ad": "Kutu", "adimlar": [{"islem": "kesim", "sure": 30}]}],
            "siparisler": [
                {"id": "S1", "urun": "Kutu", "teslim": "08:35"},
                {"id": "S2", "urun": "Kutu", "teslim": "09:00", "oncelik": 3},
            ],
        }
    )
    gozlemci = _Gozlemci(f)
    ajan = Simulasyon(f, arizalar=[Ariza("A", 10, 20)], yonetici=gozlemci).calistir()
    cozum = en_iyi_plan(f, gozlemci.an, 5, ajan)
    assert cozum.kanitlandi
    assert cozum.gecikme == cozum.alt_sinir == 55


def test_cozucu_ajanlardan_kotu_olamaz():
    o = _senaryo(fabrika_yukle(FABRIKALAR / "mobilya.yaml"), 2, 3)
    assert o.cozum.alt_sinir <= o.cozum.gecikme <= o.ajan + 0.5


def test_desteklenmeyen_fabrika_aciklanir():
    f = fabrika_yukle(FABRIKALAR / "gida.yaml")
    with pytest.raises(ValueError, match="desteklemiyor"):
        en_iyi_plan(f, None, 1, None)
