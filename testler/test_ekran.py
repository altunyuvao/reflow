"""Ekranın sunucusu: tarayıcının yaptığı istekler gün sonuna kadar çalışmalı."""

import pytest
from fastapi.testclient import TestClient

from ekran.sunucu import FABRIKALAR, uygulama

GUN = {"oturum": "test-oturumu"}


@pytest.fixture
def istemci():
    return TestClient(uygulama)


def baslat(istemci, fabrika):
    cevap = istemci.post("/api/gun", json={**GUN, "fabrika": fabrika})
    assert cevap.status_code == 200
    return cevap.json()


def gonder(istemci, yol, **govde):
    cevap = istemci.post(f"/api/{yol}", json={**GUN, **govde})
    assert cevap.status_code == 200, cevap.text
    return cevap.json()


def test_sayfa_acilir(istemci):
    assert "ReFlow" in istemci.get("/").text
    assert istemci.get("/ekran.js").status_code == 200
    assert {f["id"] for f in istemci.get("/api/fabrikalar").json()} == set(FABRIKALAR)


@pytest.mark.parametrize("onay", [True, False])
@pytest.mark.parametrize("fabrika", FABRIKALAR)
def test_gun_sonuna_kadar_oynar(istemci, fabrika, onay):
    gun = baslat(istemci, fabrika)
    makine = gun["fabrika"]["makineler"][0]["id"]
    durum = gonder(istemci, "boz", makine=makine, sure=60, zaman=20)
    for _ in range(200):
        if durum["oneri"]:
            oneri = durum["oneri"]
            assert oneri["gecikecek"] and oneri["sure"] > 0
            if oneri["tur"] == "ariza":  # ekran "beklersek ne olur?" sorusunu bundan yanıtlar
                kalan = {(x["siparis"], x["adim"]) for x in durum["isler"]}
                assert {(x["siparis"], x["adim"]) for x in oneri["bekleme"]["isler"]} == kalan
            puanlar = {s["ad"]: s["puan"] for s in oneri["secenekler"]}
            assert puanlar[oneri["baslik"]] == pytest.approx(durum["puan"])
            durum = gonder(istemci, "karar", onay=onay)
        elif durum["bitti"]:
            break
        else:
            assert durum["durak"] > durum["zaman"]
            durum = gonder(istemci, "ilerle", zaman=durum["durak"])
    assert durum["bitti"]
    assert durum["tepkisiz"] is not None
    assert any(d["makine"] == makine and not d["bakim"] for d in durum["duruslar"])


def test_hatali_istekler_aciklanir(istemci):
    baslat(istemci, "mobilya")
    assert istemci.post("/api/gun", json={**GUN, "fabrika": "yok"}).status_code == 404
    assert istemci.post("/api/karar", json={**GUN, "onay": True}).status_code == 409
    assert istemci.post("/api/ilerle", json={"oturum": "bilinmeyen", "zaman": 1}).status_code == 404
