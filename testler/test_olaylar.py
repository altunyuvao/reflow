"""Gün içinde gelen sipariş ve beklenenden uzun süren tamir."""

from pathlib import Path

import pytest

from denetim import kurallari_denetle
from reflow.ajanlar import Koordinator, Tur
from reflow.arizalar import Ariza, Uzama
from reflow.modeller import Siparis
from reflow.oturum import Oturum
from reflow.simulasyon import Simulasyon
from reflow.yukleyici import fabrika_yukle

KOK = Path(__file__).parent.parent / "fabrikalar"
FABRIKALAR = sorted(KOK.glob("*.yaml"))


def gelen(f, zaman, sure=120):
    return Siparis("S99", f.siparisler[0].urun, zaman + sure, 3, zaman)


@pytest.mark.parametrize("ajanli", [False, True])
@pytest.mark.parametrize("yol", FABRIKALAR, ids=lambda y: y.stem)
def test_olayli_gun_kurallara_uyar(yol, ajanli):
    f = fabrika_yukle(yol)
    m = f.makineler[0].id
    sonuc = Simulasyon(
        f,
        arizalar=[Ariza(m, 40, 60)],
        uzamalar=[Uzama(m, 70, 45)],
        gelenler=[gelen(f, 90)],
        yonetici=Koordinator(f, takas=200) if ajanli else None,
    ).calistir()
    kurallari_denetle(sonuc)
    assert len(sonuc.fabrika.siparisler) == len(f.siparisler) + 1
    yeni = [k for k in sonuc.kayitlar if k.is_.siparis.id == "S99"]
    assert min(k.baslangic for k in yeni) >= 90
    assert [d.bitis for d in sonuc.duruslar if d.makine_id == m] == [145]


def test_biten_tamir_uzamaz():
    f = fabrika_yukle(KOK / "mobilya.yaml")
    sonuc = Simulasyon(f, arizalar=[Ariza("M1", 40, 20)], uzamalar=[Uzama("M1", 80, 45)]).calistir()
    assert [d.bitis for d in sonuc.duruslar] == [60]


@pytest.fixture
def oturum():
    return Oturum(fabrika_yukle(KOK / "mobilya.yaml"))


def onayla(oturum):
    while oturum.bekleyen:
        oturum.cevapla(True)


def test_acil_siparis_sona_eklenmekten_iyi_planlanir(oturum):
    oturum.ilerle(60)
    once = oturum.sonuc
    yeni = oturum.siparis_ekle(oturum.fabrika.siparisler[0].urun, 130, 3)
    assert yeni.id == "S21" and oturum.bekleyen.kimlik[0] == "siparis"
    assert oturum.sonuc is once  # onaylanana kadar eski plan geçerli
    oneri = oturum.bekleyen
    assert oneri.tahmin.agirlikli_gecikme < oneri.bekleme.agirlikli_gecikme
    onayla(oturum)
    assert oturum.sonuc.bitis(yeni) > 60
    assert Tur.YENI_SIPARIS in [m.tur for m in oturum.mesajlar]


def test_reddedilen_siparis_sona_eklenir(oturum):
    oturum.ilerle(60)
    oturum.siparis_ekle(oturum.fabrika.siparisler[0].urun, 130, 3)
    while oturum.bekleyen:
        oturum.cevapla(False)
    assert oturum.kararlar[-1].baslik == "Sona ekle"


def test_uzayan_tamir_yeniden_planlanir(oturum):
    oturum.ilerle(30)
    oturum.boz("M1", 60)
    onayla(oturum)
    with pytest.raises(ValueError, match="yeni başladı"):
        oturum.tamiri_uzat("M1", 30)
    oturum.ilerle(20)
    oturum.tamiri_uzat("M1", 60)
    onayla(oturum)
    durus = next(d for d in oturum.sonuc.duruslar if d.makine_id == "M1")
    assert (durus.baslangic, durus.bitis) == (30, 150)
    assert [k.kimlik[0] for k in oturum.kararlar] == ["ariza", "uzama"]
    with pytest.raises(ValueError, match="tamirde değil"):
        oturum.tamiri_uzat("M2", 30)


def test_gecmis_teslimli_siparis_alinmaz(oturum):
    oturum.ilerle(60)
    with pytest.raises(ValueError, match="sonra olmalı"):
        oturum.siparis_ekle(oturum.fabrika.siparisler[0].urun, 60, 3)
