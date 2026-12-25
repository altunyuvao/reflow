"""Hazırlık süresi ve bekleme sınırı. Beklenen saatler elle hesaplandı."""

from reflow.arizalar import Ariza
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_olustur


def test_urun_degisince_hazirlik_eklenir():
    """S1 (X) 0-30; S2 (Y) 10 dk hazırlıkla 30-60; S3 (Y) hazırlıksız 60-80."""
    f = fabrika_olustur(
        {
            "ad": "Hazırlık",
            "acilis": "08:00",
            "makineler": [{"id": "A", "islemler": {"dikim": 1}, "hazirlik": {"dikim": 10}}],
            "urunler": [
                {"ad": "X", "adimlar": [{"islem": "dikim", "sure": 30}]},
                {"ad": "Y", "adimlar": [{"islem": "dikim", "sure": 20}]},
            ],
            "siparisler": [
                {"id": "S1", "urun": "X", "teslim": "09:00"},
                {"id": "S2", "urun": "Y", "teslim": "10:00"},
                {"id": "S3", "urun": "Y", "teslim": "11:00"},
            ],
        }
    )
    sonuc = Simulasyon(f).calistir()
    assert [(k.baslangic, k.hazirlik, k.bitis) for k in sonuc.kayitlar] == [
        (0, 0, 30), (30, 10, 60), (60, 0, 80),
    ]


def test_cok_bekleyen_urun_bastan_yapilir():
    """Fırın 15'te bozulur, 75'te düzelir. Hamur 15 dk sınırını aştığı için atılır:
    yeni hamur 75-85, pişirme 85-105.
    """
    f = fabrika_olustur(
        {
            "ad": "Fırın",
            "acilis": "08:00",
            "makineler": [
                {"id": "K", "islemler": {"karistirma": 1}},
                {"id": "F", "islemler": {"pisirme": 1}},
            ],
            "urunler": [
                {
                    "ad": "Ekmek",
                    "adimlar": [
                        {"islem": "karistirma", "sure": 10},
                        {"islem": "pisirme", "sure": 20, "en_cok_bekleme": 15},
                    ],
                }
            ],
            "siparisler": [{"id": "S1", "urun": "Ekmek", "teslim": "09:00"}],
        }
    )
    sonuc = Simulasyon(f, arizalar=[Ariza("F", 15, 60)]).calistir()
    assert len(sonuc.bozulanlar) == 1
    assert sonuc.bitis(f.siparisler[0]) == 105
