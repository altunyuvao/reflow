from dataclasses import replace
from pathlib import Path

import pytest
from denetim import kurallari_denetle

from reflow.ajanlar import Koordinator, Tur
from reflow.arizalar import DUNYALAR, gercek_omurler, gunun_arizalari, rastgele_sabah
from reflow.simulasyon import Simulasyon
from reflow.egitim import model_olustur, modeli_degerlendir, veriyi_oku
from reflow.karsilastirma import gecmisi_topla
from reflow.tahmin import OgrenenTahmin, varsayilan_tahmin
from reflow.yukleyici import fabrika_olustur, fabrika_yukle

FABRIKALAR = sorted((Path(__file__).parent.parent / "fabrikalar").glob("*.yaml"))


class KesinTahmin:
    """Aşınma 140 dakikayı geçecekse arızayı kesin bilir."""

    def olasilik(self, makine, asinma, sure):
        return 1.0 if asinma + sure > 140 else 0.0


def kucuk_fabrika(ikinci_teslim):
    """Aşınması 100 olan tek makine, 30 dakikalık iki iş. Makine 140'ta bozulur."""
    return fabrika_olustur(
        {
            "ad": "Küçük",
            "acilis": "08:00",
            "makineler": [{"id": "A", "islemler": {"kesim": 1}, "asinma": 100}],
            "urunler": [{"ad": "Kutu", "adimlar": [{"islem": "kesim", "sure": 30}]}],
            "siparisler": [
                {"id": "S1", "urun": "Kutu", "teslim": "08:35"},
                {"id": "S2", "urun": "Kutu", "teslim": ikinci_teslim},
            ],
        }
    )


def test_bakim_arizayi_onler():
    """Ajansız: S2 40. dakikada yarım kalır, tamir 100'e kadar, bitiş 130 (55 dk geç).
    Ajanla: 30-45 bakım, S2 45-75, gecikme yok ve onay gerekmez.
    """
    f = kucuk_fabrika("09:15")
    ajansiz = Simulasyon(f, yonetici=Koordinator(f), omurler={"A": 140}).calistir()
    assert ajansiz.agirlikli_gecikme == 55

    def sorulmamali(oneri):
        raise AssertionError("onay istenmemeliydi")

    koordinator = Koordinator(f, sorulmamali, KesinTahmin())
    ajanli = Simulasyon(f, yonetici=koordinator, omurler={"A": 140}).calistir()
    assert ajanli.agirlikli_gecikme == 0
    assert [(d.baslangic, d.bitis, d.bakim) for d in ajanli.duruslar] == [(30, 45, True)]
    assert koordinator.mesajlar[0].tur is Tur.RISK
    assert koordinator.kararlar[-1].secilen.agirlikli_gecikme == 0


def test_bakim_reddedilirse_bir_kez_sorulur_ve_makine_bozulur():
    f = kucuk_fabrika("09:10")  # bakım S2'yi 5 dakika geciktirir
    sorulan = []

    def reddet(oneri):
        sorulan.append(oneri.baslik)
        return False

    sonuc = Simulasyon(
        f, yonetici=Koordinator(f, reddet, KesinTahmin()), omurler={"A": 140}
    ).calistir()
    assert sorulan[0] == "Teklifler"
    assert len(sorulan) == 2  # biri bakım, biri arızadan sonraki plan
    assert [d.bakim for d in sonuc.duruslar] == [False]


def test_risk_asinmayla_artar():
    tahmin = varsayilan_tahmin()
    makineler = {m.id: m for m in fabrika_yukle(FABRIKALAR[0].parent / "mobilya.yaml").makineler}
    for kimlik in ("M3", "M5"):  # biri sensörlü, biri sensörsüz
        m = makineler[kimlik]
        assert tahmin.olasilik(m, 0, 20) < 0.05
        assert tahmin.olasilik(m, 220, 20) > tahmin.olasilik(m, 0, 20)
    assert tahmin.olasilik(makineler["M3"], 200, 20) > 0.8
    assert tahmin.olasilik(replace(makineler["M5"], omur=None), 9999, 20) == 0


def test_model_gormedigi_veride_ise_yarar():
    olcum = modeli_degerlendir()
    assert olcum["ortalama kesinlik"] > 0.7  # rastgele tahminde 0,034 olurdu


def test_kayitli_model_egitilenle_ayni():
    x, y = veriyi_oku()
    model = model_olustur().fit(x, y)
    tahmin = varsayilan_tahmin()
    beklenen = model.predict_proba(x[::97])[:, 1]
    assert [tahmin._modelle(list(s)) for s in x[::97]] == pytest.approx(list(beklenen))


def test_gecmisten_arizalarin_rastgele_oldugu_ogrenilir():
    f = fabrika_yukle(FABRIKALAR[0].parent / "tekstil.yaml")
    guven = {
        dunya: 1 - OgrenenTahmin(varsayilan_tahmin(), gecmisi_topla(f, dunya)).rastgelelik
        for dunya in DUNYALAR
    }
    assert guven["bilinen"] > 0.9
    assert guven["rastgele"] < 0.1


@pytest.mark.parametrize("yol", FABRIKALAR, ids=lambda yol: yol.stem)
def test_asinma_ve_bakimla_kurallar_bozulmaz(yol):
    for tohum in range(8):
        f = rastgele_sabah(fabrika_yukle(yol), tohum)
        koordinator = Koordinator(f, risk=varsayilan_tahmin())
        kurallari_denetle(
            Simulasyon(f, yonetici=koordinator, omurler=gercek_omurler(f, tohum)).calistir()
        )


@pytest.mark.parametrize("dunya", DUNYALAR)
def test_bakim_ajani_tanimadigi_arizalarda_da_kurallara_uyar(dunya):
    f = rastgele_sabah(fabrika_yukle(next(y for y in FABRIKALAR if y.stem == "mobilya")), 1)
    omurler, arizalar = gunun_arizalari(f, 1, dunya)
    assert (omurler, arizalar) == gunun_arizalari(f, 1, dunya)  # tekrarlanabilir
    assert all(omurler[m.id] >= m.asinma for m in f.makineler if m.id in omurler)
    koordinator = Koordinator(f, risk=varsayilan_tahmin())
    sonuc = Simulasyon(f, arizalar=arizalar, omurler=omurler, yonetici=koordinator).calistir()
    kurallari_denetle(sonuc)
    # Rastgele arızaları bakım önleyemez, hepsi yine olur.
    oncekiler = [a for a in arizalar if a.baslangic < sonuc.toplam_sure]
    assert sum(not d.bakim for d in sonuc.duruslar) >= len(oncekiler)
