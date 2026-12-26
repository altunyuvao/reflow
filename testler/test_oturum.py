from pathlib import Path

import pytest

from reflow.ajanlar import Tur
from reflow.oturum import MakineHali, Oturum
from reflow.yukleyici import fabrika_yukle

MOBILYA = Path(__file__).parent.parent / "fabrikalar" / "mobilya.yaml"


@pytest.fixture
def oturum():
    return Oturum(fabrika_yukle(MOBILYA))


def makine(oturum, kimlik):
    return next(m for m in oturum.fabrika.makineler if m.id == kimlik)


def gunu_bitir(oturum):
    while not oturum.bitti:
        oturum.ilerle(10_000)
        if oturum.bekleyen:
            oturum.cevapla(True)


def test_saat_ilerler_ve_gun_sonunda_durur(oturum):
    assert oturum.makine_gorunumu(makine(oturum, "M1")).hal is MakineHali.CALISIYOR
    assert oturum.makine_gorunumu(makine(oturum, "M5")).hal is MakineHali.BOS
    gunu_bitir(oturum)
    assert oturum.bitti
    assert oturum.zaman == oturum.sonuc.toplam_sure
    assert len(oturum.biten_siparisler()) == 20


def test_gecikme_olacaksa_saat_onaya_kadar_durur(oturum):
    oturum.ilerle(60)
    onceki = oturum.sonuc
    oturum.boz("M1", 60)
    assert oturum.bekleyen and oturum.sonuc is onceki
    assert oturum.gosterilen is oturum.bekleyen.tahmin
    assert oturum.makine_gorunumu(makine(oturum, "M1")).hal is MakineHali.BOZUK
    oturum.ilerle(30)
    assert oturum.zaman == 60
    with pytest.raises(ValueError, match="bekleyen"):
        oturum.boz("M2", 30)

    beklenen = oturum.bekleyen.tahmin.agirlikli_gecikme
    oturum.cevapla(True)
    assert oturum.bekleyen is None
    assert oturum.sonuc.agirlikli_gecikme == pytest.approx(beklenen)
    gunu_bitir(oturum)
    assert oturum.sonuc.agirlikli_gecikme < oturum.tepkisiz_gun().agirlikli_gecikme


def test_ret_siradaki_oneriyi_getirir(oturum):
    oturum.ilerle(60)
    oturum.boz("M1", 60)
    ilk = oturum.bekleyen.baslik
    oturum.cevapla(False)
    assert oturum.bekleyen.baslik != ilk
    while oturum.bekleyen:
        oturum.cevapla(False)
    assert oturum.kararlar[-1].baslik == "Tamiri bekle"  # hepsi reddedildi
    assert [m.tur for m in oturum.mesajlar].count(Tur.RED) >= 2


def test_yeni_ariza_gecmisi_degistirmez(oturum):
    oturum.ilerle(60)
    oturum.boz("M1", 60)
    oturum.cevapla(True)
    oturum.ilerle(45)
    gecmis = [k for k in oturum.sonuc.kayitlar if k.bitis <= oturum.zaman]
    oturum.boz("M3", 60)
    while oturum.bekleyen:
        oturum.cevapla(True)
    assert gecmis and all(k in oturum.sonuc.kayitlar for k in gecmis)


def test_tamirdeki_makine_yeniden_bozulamaz(oturum):
    oturum.ilerle(200)
    oturum.boz("M2", 15)
    while oturum.bekleyen:
        oturum.cevapla(True)
    with pytest.raises(ValueError, match="zaten çalışmıyor"):
        oturum.boz("M2", 15)


def test_gelecekteki_olaylar_saati_gelmeden_gosterilmez(oturum):
    """Hesap günün sonuna kadar gider, ama ekran yalnızca olmuş olayları bilmeli."""
    while not oturum.bitti:
        assert all(m.zaman <= oturum.zaman + 1e-6 for m in oturum.mesajlar)
        assert all(d.baslangic <= oturum.zaman + 1e-6 for d in oturum.sonuc.duruslar)
        if oturum.bekleyen:
            oturum.cevapla(False)
        oturum.ilerle(7)
    assert any(d.makine_id == "M3" for d in oturum.sonuc.duruslar)
