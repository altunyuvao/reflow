import random
from pathlib import Path

import pytest

from denetim import kurallari_denetle
from reflow.ajanlar import Koordinator, Tur
from reflow.arizalar import Ariza, rastgele_arizalar
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_olustur, fabrika_yukle

FABRIKALAR = sorted((Path(__file__).parent.parent / "fabrikalar").glob("*.yaml"))


def fabrika(makineler, siparisler):
    """Her siparişi 30 dakikalık tek kesimden oluşan küçük fabrika."""
    return fabrika_olustur(
        {
            "ad": "Küçük",
            "acilis": "08:00",
            "makineler": [{"id": m, "islemler": {"kesim": 1}} for m in makineler],
            "urunler": [{"ad": "Kutu", "adimlar": [{"islem": "kesim", "sure": 30}]}],
            "siparisler": [
                {"id": i, "urun": "Kutu", "teslim": t, "oncelik": o} for i, t, o in siparisler
            ],
        }
    )


def calistir(f, arizalar, onay=lambda oneri: True):
    koordinator = Koordinator(f, onay, takas=500)
    sonuc = Simulasyon(f, arizalar=arizalar, yonetici=koordinator).calistir()
    return sonuc, koordinator.mesajlar


def turler(mesajlar):
    return [m.tur for m in mesajlar]


def test_yedegi_olmayan_makinede_acil_siparis_one_alinir():
    """Tek makine 10. dakikada 20 dk bozulur; işler 30'dan sonra yapılabilir.

    Teslime göre sıra: S1 30-60 (25 dk x 1), S2 60-90 (30 dk x 3) = 115.
    S2 öne alınınca:   S2 30-60 (0),          S1 60-90 (55 dk x 1) = 55.
    """
    f = fabrika("A", [("S1", "08:35", 1), ("S2", "09:00", 3)])
    sonuc, mesajlar = calistir(f, [Ariza("A", 10, 20)])
    assert [sonuc.bitis(s) for s in f.siparisler] == [90, 60]
    assert sonuc.agirlikli_gecikme == 55
    assert Tur.KABUL in turler(mesajlar)


def test_gecikme_yoksa_sorulmadan_uygulanir():
    f = fabrika("AB", [("S1", "12:00", 1), ("S2", "12:00", 1)])

    def sorulmamali(oneri):
        raise AssertionError("onay istenmemeliydi")

    sonuc, mesajlar = calistir(f, [Ariza("A", 10, 60)], sorulmamali)
    assert not sonuc.geciken_siparisler
    assert Tur.PLAN_ONERISI in turler(mesajlar)


def test_gecikme_varsa_sorulur_ve_ret_sonraki_plani_getirir():
    """A'nın işi B'ye geçerse 60'ta (25 dk geç), tamiri beklerse 100'de (65 dk geç) biter."""
    f = fabrika("AB", [("S1", "08:35", 1), ("S2", "08:40", 1)])
    sorulan = []

    def reddet(oneri):
        sorulan.append((oneri.baslik, list(oneri.gecikme_artisi.values())))
        return False

    onayli, _ = calistir(f, [Ariza("A", 10, 60)])
    assert onayli.bitis(f.siparisler[0]) == 60

    reddedilen, mesajlar = calistir(f, [Ariza("A", 10, 60)], reddet)
    assert sorulan == [("Teklifler", [25]), ("Tamiri bekle", [65])]
    assert reddedilen.bitis(f.siparisler[0]) == 100
    assert turler(mesajlar).count(Tur.RED) == 2


def test_makine_teklifi_kuyrukta_one_gececek_isleri_sayar():
    """B'de S2 sürüyor (30'a kadar), S4 bekliyor.

    S1 ve ardından S3, teslimleri daha yakın olduğu için S4'ün önüne girer: 60 ve 90.
    """
    f = fabrika(
        "AB", [("S1", "08:35", 1), ("S2", "08:40", 1), ("S3", "09:10", 1), ("S4", "09:20", 1)]
    )
    _, mesajlar = calistir(f, [Ariza("A", 10, 200)])
    teklifler = [m.icerik for m in mesajlar if m.tur is Tur.TEKLIF and m.kimden == "B"]
    assert teklifler == ["S1 kesim: 09:00 gibi bitiririm", "S3 kesim: 09:30 gibi bitiririm"]


@pytest.mark.parametrize("yol", FABRIKALAR, ids=lambda yol: yol.stem)
def test_tek_arizada_basit_kuraldan_kotu_olmaz_ve_tahmin_tutar(yol):
    """Başka arıza çıkmadığında ajanların öngörüsü gerçekleşen sonuçla aynı olmalı.

    Kuralın planı denenen seçeneklerden biri olduğu için sonuç ondan kötü olamaz.
    """
    f = fabrika_yukle(yol)
    son = int(max(s.teslim for s in f.siparisler))
    rastgele = random.Random(1)
    for _ in range(60):
        ariza = Ariza(
            rastgele.choice(f.makineler).id, rastgele.randint(0, son), rastgele.randint(30, 120)
        )
        oneriler = []

        def onayla(oneri):
            oneriler.append(oneri)
            return True

        ajan, _ = calistir(f, [ariza], onayla)
        kural = Simulasyon(f, arizalar=[ariza]).calistir()
        assert ajan.agirlikli_gecikme <= kural.agirlikli_gecikme + 1e-6
        if oneriler:
            assert oneriler[-1].tahmin.agirlikli_gecikme == pytest.approx(ajan.agirlikli_gecikme)


def test_takas_turu_plani_iyilestirir_ve_ongorusu_tutar():
    fabrika = fabrika_yukle(next(y for y in FABRIKALAR if y.stem == "mobilya"))
    toplam = {0: 0.0, 300: 0.0}
    for tohum in range(4):
        arizalar = rastgele_arizalar(fabrika, tohum, adet=1)
        gecikme = {}
        for takas in toplam:
            koordinator = Koordinator(fabrika, takas=takas)
            sonuc = Simulasyon(fabrika, arizalar=arizalar, yonetici=koordinator).calistir()
            kurallari_denetle(sonuc)
            ongoru = koordinator.kararlar[-1].secilen.agirlikli_gecikme
            assert ongoru == pytest.approx(sonuc.agirlikli_gecikme)
            gecikme[takas] = sonuc.agirlikli_gecikme
            toplam[takas] += gecikme[takas]
        assert gecikme[300] <= gecikme[0] + 1e-6
    assert toplam[300] < toplam[0]
