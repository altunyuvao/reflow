"""YAML dosyasından fabrika okur ve hataları anlaşılır biçimde bildirir."""

import re
from pathlib import Path

import yaml

from .modeller import Adim, Fabrika, Makine, Sensor, Siparis, Urun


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
        makineler.append(_makine(m, kimlik, hizlar))
    _benzersiz([m.id for m in makineler], "makine")
    yapilabilen = {islem for m in makineler for islem in m.hizlar}

    urunler = {}
    for u in _liste(veri, "urunler"):
        ad = str(_al(u, "ad", "ürün"))
        if ad in urunler:
            raise FabrikaHatasi(f"Aynı ürün iki kez tanımlanmış: {ad}")
        adimlar = []
        adlar: list[str] = []
        for a in _liste(u, "adimlar", ad):
            islem = _al(a, "islem", ad)
            if islem not in yapilabilen:
                raise FabrikaHatasi(f"{ad}: '{islem}' işlemini yapabilen makine yok")
            bekleme = a.get("en_cok_bekleme")
            if bekleme is not None:
                bekleme = _pozitif(bekleme, f"{ad}/{islem} en çok bekleme süresi")
            onceki = _onceki_adimlar(a, ad, adlar)
            akis = a.get("akis")
            if akis is not None:
                akis = _pozitif(akis, f"{ad}/{islem} akış süresi")
                if len(onceki) != 1 or bekleme is not None:
                    raise FabrikaHatasi(
                        f"{ad}/{islem}: 'akis' tek önceki adım ister, 'en_cok_bekleme' ile kullanılmaz"
                    )
            sure = _pozitif(_al(a, "sure", ad), f"{ad}/{islem} süresi")
            adimlar.append(Adim(islem, sure, bekleme, onceki, akis))
            adlar.append(str(a.get("ad", islem)))
        dallanan = any(len(a.onceki) != (no > 0) for no, a in enumerate(adimlar))
        if any(a.en_cok_bekleme for a in adimlar) and (dallanan or any(a.akis for a in adimlar)):
            raise FabrikaHatasi(
                f"{ad}: 'en_cok_bekleme' montajlı veya sürekli akan üründe desteklenmiyor"
            )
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


def _onceki_adimlar(a: dict, urun: str, adlar: list[str]) -> tuple[int, ...]:
    """`once` yazılmamışsa adım, listedeki bir önceki adımı bekler."""
    if "once" not in a:
        return (len(adlar) - 1,) if adlar else ()
    if not isinstance(a["once"], list):
        raise FabrikaHatasi(f"{urun}: 'once' bir liste olmalı")
    for ad in a["once"]:
        if adlar.count(ad) != 1:
            raise FabrikaHatasi(f"{urun}: 'once' içindeki '{ad}' daha önce tam bir kez yazılmalı")
    return tuple(sorted({adlar.index(ad) for ad in a["once"]}))


def _makine(m: dict, kimlik: str, hizlar: dict[str, float]) -> Makine:
    hazirlik = m.get("hazirlik", {})
    if not isinstance(hazirlik, dict) or not hazirlik.keys() <= hizlar.keys():
        raise FabrikaHatasi(f"{kimlik}: 'hazirlik' yalnızca makinenin işlemlerini içerebilir")
    hazirlik = {ad: _pozitif(h, f"{kimlik}/{ad} hazırlığı") for ad, h in hazirlik.items()}

    sensor = m.get("sensor")
    if sensor is not None:
        if _al(sensor, "tip", f"{kimlik} sensör") not in ("L", "M", "H"):
            raise FabrikaHatasi(f"{kimlik}: sensör tipi L, M veya H olmalı")
        olcumler = ("hava", "proses", "devir", "tork")
        sensor = Sensor(
            sensor["tip"],
            *(_pozitif(_al(sensor, o, f"{kimlik} sensör"), f"{kimlik} {o}") for o in olcumler),
        )
    omur = m.get("omur")
    asinma = m.get("asinma", 0)
    if isinstance(asinma, bool) or not isinstance(asinma, (int, float)) or asinma < 0:
        raise FabrikaHatasi(f"{kimlik}: aşınma sıfır veya daha büyük bir sayı olmalı")
    return Makine(
        kimlik,
        str(m.get("ad", kimlik)),
        hizlar,
        hazirlik,
        sensor,
        None if omur is None else _pozitif(omur, f"{kimlik} ömrü"),
        float(asinma),
        _pozitif(m.get("bakim_suresi", 15), f"{kimlik} bakım süresi"),
        _pozitif(m.get("tamir_suresi", 60), f"{kimlik} tamir süresi"),
    )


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
