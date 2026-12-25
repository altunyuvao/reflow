"""YAML dosyasından fabrika okur ve hataları anlaşılır biçimde bildirir."""

import re
from pathlib import Path

import yaml

from .modeller import Adim, Fabrika, Makine, Siparis, Urun


class FabrikaHatasi(ValueError):
    """Fabrika dosyası eksik veya tutarsız."""


def fabrika_yukle(yol: str | Path) -> Fabrika:
    try:
        veri = yaml.safe_load(Path(yol).read_text(encoding="utf-8"))
    except yaml.YAMLError as hata:
        raise FabrikaHatasi(f"YAML okunamadı: {hata}") from hata
    return fabrika_olustur(veri)


def fabrika_olustur(veri: dict) -> Fabrika:
    acilis = saat_coz(_al(veri, "acilis", "fabrika"), "acilis")

    makineler = []
    for m in _liste(veri, "makineler"):
        kimlik = str(_al(m, "id", "makine"))
        hizlar = _al(m, "islemler", kimlik)
        if not isinstance(hizlar, dict) or not hizlar:
            raise FabrikaHatasi(f"{kimlik}: 'islemler' işlem: hız biçiminde olmalı")
        hizlar = {ad: _pozitif(h, f"{kimlik}/{ad} hızı") for ad, h in hizlar.items()}
        makineler.append(Makine(kimlik, str(m.get("ad", kimlik)), hizlar))
    _benzersiz([m.id for m in makineler], "makine")
    yapilabilen = {islem for m in makineler for islem in m.hizlar}

    urunler = {}
    for u in _liste(veri, "urunler"):
        ad = str(_al(u, "ad", "ürün"))
        if ad in urunler:
            raise FabrikaHatasi(f"Aynı ürün iki kez tanımlanmış: {ad}")
        adimlar = []
        for a in _liste(u, "adimlar", ad):
            islem = _al(a, "islem", ad)
            if islem not in yapilabilen:
                raise FabrikaHatasi(f"{ad}: '{islem}' işlemini yapabilen makine yok")
            adimlar.append(Adim(islem, _pozitif(_al(a, "sure", ad), f"{ad}/{islem} süresi")))
        urunler[ad] = Urun(ad, tuple(adimlar))

    siparisler = []
    for s in _liste(veri, "siparisler"):
        kimlik = str(_al(s, "id", "sipariş"))
        urun = _al(s, "urun", kimlik)
        if urun not in urunler:
            raise FabrikaHatasi(f"{kimlik}: tanımsız ürün '{urun}'")
        teslim = saat_coz(_al(s, "teslim", kimlik), f"{kimlik} teslim") - acilis
        if teslim <= 0:
            raise FabrikaHatasi(f"{kimlik}: teslim saati açılıştan sonra olmalı")
        oncelik = s.get("oncelik", 1)
        if oncelik not in (1, 2, 3):
            raise FabrikaHatasi(f"{kimlik}: öncelik 1, 2 veya 3 olmalı")
        siparisler.append(Siparis(kimlik, urunler[urun], teslim, oncelik))
    _benzersiz([s.id for s in siparisler], "sipariş")

    return Fabrika(str(_al(veri, "ad", "fabrika")), acilis, tuple(makineler), tuple(siparisler))


def _al(veri, anahtar: str, nerede: str):
    if not isinstance(veri, dict) or anahtar not in veri:
        raise FabrikaHatasi(f"{nerede}: '{anahtar}' alanı eksik")
    return veri[anahtar]


def _liste(veri, anahtar: str, nerede: str = "fabrika") -> list:
    deger = _al(veri, anahtar, nerede)
    if not isinstance(deger, list) or not deger:
        raise FabrikaHatasi(f"{nerede}: '{anahtar}' boş olmayan bir liste olmalı")
    return deger


def _pozitif(deger, nerede: str) -> float:
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not deger > 0:
        raise FabrikaHatasi(f"{nerede} sıfırdan büyük bir sayı olmalı")
    return float(deger)


def saat_coz(deger, nerede: str) -> int:
    # YAML tırnaksız 14:00 değerini 840 sayısına çevirir, bu yüzden metin şart.
    if not isinstance(deger, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", deger):
        raise FabrikaHatasi(f'{nerede}: saat tırnak içinde "SS:DD" biçiminde olmalı')
    saat, dakika = deger.split(":")
    return int(saat) * 60 + int(dakika)


def _benzersiz(kimlikler: list[str], tur: str) -> None:
    tekrar = {k for k in kimlikler if kimlikler.count(k) > 1}
    if tekrar:
        raise FabrikaHatasi(f"Aynı {tur} id'si birden çok kez var: {', '.join(sorted(tekrar))}")
