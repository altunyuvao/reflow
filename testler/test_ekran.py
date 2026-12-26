"""Ekranın sunucusu: tarayıcının yaptığı istekler gün sonuna kadar çalışmalı."""

import pytest
from fastapi.testclient import TestClient

from ekran.gun import FABRIKALAR
from ekran.sunucu import uygulama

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
    assert {f["id"] for f in istemci.post("/api/fabrikalar", json={}).json()} == set(FABRIKALAR)


@pytest.mark.parametrize("onay", [True, False])
@pytest.mark.parametrize("fabrika", FABRIKALAR)
def test_gun_sonuna_kadar_oynar(istemci, fabrika, onay):
    gun = baslat(istemci, fabrika)
    makine = gun["fabrika"]["makineler"][0]["id"]
    durum = gonder(istemci, "boz", makine=makine, sure=60, zaman=20)
    for _ in range(200):
        if durum["oneri"]:
            oneri = durum["oneri"]
            assert oneri["gecikecek"]
            if oneri["tur"] != "bakim":  # ekran "beklersek ne olur?" sorusunu bundan yanıtlar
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


def test_acil_siparis_ve_uzayan_tamir(istemci):
    baslat(istemci, "mobilya")

    def onayla(durum):
        while durum["oneri"]:
            durum = gonder(istemci, "karar", onay=True)
        return durum

    onayla(gonder(istemci, "boz", makine="M1", sure=60, zaman=20))
    durum = onayla(gonder(istemci, "ilerle", zaman=40))
    onayla(gonder(istemci, "uzat", makine="M1", sure=45, zaman=durum["zaman"]))
    durum = onayla(gonder(istemci, "siparis", urun="Masa", sure=70, zaman=durum["zaman"]))
    assert durum["siparisler"][-1]["urun"] == "Masa" and len(durum["siparisler"]) == 21
    assert {"ariza", "uzama", "siparis"} <= {k["tur"] for k in durum["kararlar"]}
    hatali = {**GUN, "urun": "Uçak", "sure": 60, "zaman": 40}
    assert istemci.post("/api/siparis", json=hatali).status_code == 422


@pytest.mark.parametrize("fabrika", FABRIKALAR)
def test_kopyalanan_fabrika_yaml_uzerinden_ayni_kalir(istemci, fabrika):
    tanim = istemci.post("/api/tanim", json={"fabrika": fabrika}).json()
    metin = istemci.post("/api/yaml-yaz", json={"tanim": tanim}).json()
    assert istemci.post("/api/yaml-oku", json={"metin": metin}).json() == tanim
    assert istemci.post("/api/denetle", json={"tanim": tanim}).json()["geciken"] == 0
    assert istemci.post("/api/gun", json={**GUN, "tanim": tanim}).status_code == 200


@pytest.mark.parametrize(
    "bozuk, beklenen",
    [
        ({"makineler": []}, "boş olmayan"),
        ({"makineler": [{"id": f"M{i}", "islemler": {"kesim": 1}} for i in range(99)]}, "En çok 24"),
        ({"urunler": [{"ad": "X", "adimlar": [{"islem": ["a"], "sure": 5}]}]}, "beklenmeyen"),
        ({"ad": "  "}, "boş olamaz"),
        ({"acilis": 480}, "biçiminde"),
    ],
)
def test_hatali_fabrika_aciklanir(istemci, bozuk, beklenen):
    tanim = {**istemci.post("/api/tanim", json={"fabrika": "mobilya"}).json(), **bozuk}
    cevap = istemci.post("/api/denetle", json={"tanim": tanim})
    assert cevap.status_code == 422 and beklenen in cevap.json()["detail"]
