"""Montaj ve sürekli akış: beklenen saatler elle hesaplandı."""

import pytest
from denetim import kurallari_denetle

from reflow.ajanlar import Koordinator
from reflow.arizalar import Ariza
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import FabrikaHatasi, fabrika_olustur


def fabrika(adimlar, siparis=1):
    islemler = dict.fromkeys(a["islem"] for a in adimlar)
    return fabrika_olustur(
        {
            "ad": "Küçük",
            "acilis": "08:00",
            "makineler": [{"id": i.upper(), "islemler": {i: 1}} for i in islemler],
            "urunler": [{"ad": "Ürün", "adimlar": adimlar}],
            "siparisler": [
                {"id": f"S{n + 1}", "urun": "Ürün", "teslim": "09:00"} for n in range(siparis)
            ],
        }
    )


MONTAJ = [
    {"islem": "govde", "sure": 20},
    {"islem": "teker", "sure": 35, "once": []},
    {"islem": "montaj", "sure": 10, "once": ["govde", "teker"]},
]
AKIS = [{"islem": "dolum", "sure": 30}, {"islem": "etiket", "sure": 10, "akis": 5}]


def zamanlar(sonuc):
    return {k.is_.adim.islem: (k.baslangic, k.bitis) for k in sonuc.kayitlar}


def test_montaj_son_parcayi_bekler():
    sonuc = Simulasyon(fabrika(MONTAJ)).calistir()
    kurallari_denetle(sonuc)
    assert zamanlar(sonuc) == {"govde": (0, 20), "teker": (0, 35), "montaj": (35, 45)}


def test_bir_parca_gecikince_montaj_bir_kez_ve_gec_yapilir():
    """Gövde 10'da yarım kalır, 40'ta baştan başlar ve 60'ta biter."""
    f = fabrika(MONTAJ)
    sonuc = Simulasyon(f, arizalar=[Ariza("GOVDE", 10, 30)], yonetici=Koordinator(f)).calistir()
    kurallari_denetle(sonuc)
    assert zamanlar(sonuc)["montaj"] == (60, 70)


def test_akan_urun_onceki_adim_bitmeden_islenir():
    """Etiketleme 5'te başlar; dolum 30'da bittiği için son ürün 35'te çıkar."""
    sonuc = Simulasyon(fabrika(AKIS)).calistir()
    kurallari_denetle(sonuc)
    assert zamanlar(sonuc) == {"dolum": (0, 30), "etiket": (5, 35)}


def test_besleyen_makine_bozulunca_akis_kesilir():
    """Dolum 12'de durur, etiketleme de durur. Dolum 32'de baştan başlar."""
    f = fabrika(AKIS)
    for yonetici in (None, Koordinator(f)):
        sonuc = Simulasyon(f, arizalar=[Ariza("DOLUM", 12, 20)], yonetici=yonetici).calistir()
        kurallari_denetle(sonuc)
        assert zamanlar(sonuc) == {"dolum": (32, 62), "etiket": (37, 67)}
        yarim = {(k.makine.id, k.baslangic, k.bitis) for k in sonuc.yarim_kalanlar}
        assert yarim == {("DOLUM", 0, 12), ("ETIKET", 5, 12)}


def test_alan_makine_bozulunca_besleyen_surer():
    """Etiketleme 10'da durur, 20'de baştan başlar; dolum etkilenmez."""
    f = fabrika(AKIS)
    sonuc = Simulasyon(f, arizalar=[Ariza("ETIKET", 10, 10)], yonetici=Koordinator(f)).calistir()
    kurallari_denetle(sonuc)
    assert zamanlar(sonuc) == {"dolum": (0, 30), "etiket": (20, 35)}


@pytest.mark.parametrize("sure", [2, 5, 9, 30, 31])
def test_fotograftan_surdurulen_gun_ayni_biter(sure):
    f = fabrika(AKIS, siparis=4)
    koordinator = Koordinator(f)
    sonuc = Simulasyon(f, arizalar=[Ariza("DOLUM", sure, 15)], yonetici=koordinator).calistir()
    ongoru = koordinator.kararlar[-1].secilen
    assert {(k.is_, k.baslangic, k.bitis) for k in ongoru.kayitlar} == {
        (k.is_, k.baslangic, k.bitis) for k in sonuc.kayitlar
    }


@pytest.mark.parametrize(
    "adimlar, beklenen",
    [
        ([{"islem": "a", "sure": 5, "once": ["b"]}, {"islem": "b", "sure": 5}], "daha önce"),
        ([{"islem": "a", "sure": 5, "akis": 2}], "tek önceki adım"),
        ([*MONTAJ[:2], {**MONTAJ[2], "en_cok_bekleme": 5}], "desteklenmiyor"),
    ],
)
def test_hatali_akis_aciklanir(adimlar, beklenen):
    with pytest.raises(FabrikaHatasi, match=beklenen):
        fabrika(adimlar)
