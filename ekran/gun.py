"""Ekranın yaptığı istekler. Kararları reflow paketi verir; burası onları ekrana hazırlar.

`cagir(yol, govde)` tek kapıdır. Bilgisayarda onu sunucu.py, internetteki sürümde ise
tarayıcının içinde çalışan Python çağırır; ikisi de aynı kodu kullanır.

Tarayıcı saati kendi ilerletir ve yalnızca `durak` anında, yani yeni bir olay
olduğunda sorar. Her tarayıcı sekmesinin kendi günü vardır.
"""

from collections import OrderedDict
from pathlib import Path

import yaml

from reflow.ajanlar import KararKaydi, Tur
from reflow.modeller import Fabrika, Urun
from reflow.oturum import Oturum
from reflow.simulasyon import Simulasyon, Sonuc
from reflow.yukleyici import FabrikaHatasi, fabrika_olustur, saat_coz

KLASOR = Path(__file__).parent.parent / "fabrikalar"
KOLAYDAN_ZORA = ["mobilya", "tekstil", "gida", "otomobil", "bisiklet", "icecek"]
FABRIKALAR = {
    y.stem: y
    for y in sorted(
        KLASOR.glob("*.yaml"),
        key=lambda y: (
            KOLAYDAN_ZORA.index(y.stem) if y.stem in KOLAYDAN_ZORA else len(KOLAYDAN_ZORA),
            y.stem,
        ),
    )
}
EN_COK_OTURUM = 50
# Kullanıcının kurduğu fabrika için: bundan büyüğü ekrana da hesaba da sığmaz.
SINIRLAR = {"makineler": 24, "urunler": 20, "siparisler": 60}
EN_COK_ADIM = 12
EN_COK_YAZI = 40
AYRINTI = {
    Tur.IS_DUYURUSU, Tur.TEKLIF, Tur.GECIKME_ETKISI, Tur.IS_ATANDI, Tur.ONE_ALMA_ISTEGI, Tur.TAKAS,
}

_oturumlar: OrderedDict[str, Oturum] = OrderedDict()


class IstekHatasi(Exception):
    """Kullanıcıya gösterilecek açıklama ve HTTP kodu."""

    def __init__(self, kod: int, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod


def cagir(yol: str, govde: dict) -> object:
    if yol not in _YOLLAR:
        raise IstekHatasi(404, "Böyle bir istek yok")
    if not isinstance(govde, dict):
        raise IstekHatasi(422, "İstek anlaşılmadı")
    try:
        return _YOLLAR[yol](govde)
    except FabrikaHatasi as hata:
        raise IstekHatasi(422, str(hata)) from hata


# --- fabrikalar ---


def _fabrikalar(_: dict) -> list[dict]:
    return [{"id": k, "ad": _tanim_oku(k)["ad"]} for k in FABRIKALAR]


def _tanim(govde: dict) -> dict:
    """Hazır bir fabrikanın düzenlenebilir hâli."""
    return _tanim_oku(_yazi(govde, "fabrika"))


def _tanim_oku(kimlik: str) -> dict:
    if kimlik not in FABRIKALAR:
        raise IstekHatasi(404, "Böyle bir fabrika yok")
    return yaml.safe_load(FABRIKALAR[kimlik].read_text(encoding="utf-8"))


def _denetle(govde: dict) -> dict:
    """Kurulan fabrikayı sorunsuz bir günde dener: iş ne zaman biter, kaç sipariş gecikir?"""
    f = _kur(govde.get("tanim"))
    s = Simulasyon(f).calistir()
    en_dolu = max(f.makineler, key=s.doluluk)
    return {
        "bitis": s.toplam_sure,
        "geciken": len(s.geciken_siparisler),
        "enDolu": en_dolu.ad,
        "doluluk": s.doluluk(en_dolu),
    }


def _yaml_yaz(govde: dict) -> str:
    _kur(govde.get("tanim"))
    return yaml.safe_dump(govde["tanim"], allow_unicode=True, sort_keys=False, width=100)


def _yaml_oku(govde: dict) -> dict:
    metin = _yazi(govde, "metin", 200_000)
    try:
        tanim = yaml.safe_load(metin)
    except yaml.YAMLError as hata:
        raise IstekHatasi(422, "Dosya okunamadı: geçerli bir YAML değil") from hata
    _kur(tanim)
    return tanim


def _kur(tanim: object) -> Fabrika:
    if not isinstance(tanim, dict):
        raise IstekHatasi(422, "Fabrika tanımı eksik")
    for alan, sinir in SINIRLAR.items():
        if isinstance(tanim.get(alan), list) and len(tanim[alan]) > sinir:
            raise IstekHatasi(422, f"En çok {sinir} {_COGUL[alan]} eklenebilir")
    try:
        f = fabrika_olustur(tanim)
    except (TypeError, AttributeError) as hata:
        raise IstekHatasi(422, "Fabrika tanımında beklenmeyen bir değer var") from hata
    for s in f.siparisler:
        if len(s.urun.adimlar) > EN_COK_ADIM:
            raise IstekHatasi(422, f"{s.urun.ad}: en çok {EN_COK_ADIM} adım olabilir")
        if max(a.sure for a in s.urun.adimlar) > 1440:
            raise IstekHatasi(422, f"{s.urun.ad}: bir adım en çok 24 saat sürebilir")
    for ad in (f.ad, *(m.ad for m in f.makineler), *(s.urun.ad for s in f.siparisler)):
        if not ad.strip() or len(ad) > EN_COK_YAZI:
            raise IstekHatasi(422, f"Adlar boş olamaz ve en çok {EN_COK_YAZI} harf olabilir")
    return f


_COGUL = {"makineler": "makine", "urunler": "ürün", "siparisler": "sipariş"}


# --- gün ---


def _gun(govde: dict) -> dict:
    kimlik = _yazi(govde, "oturum", 64)
    tanim = govde.get("tanim")
    f = _kur(tanim if tanim is not None else _tanim(govde))
    oturum = Oturum(f)
    _oturumlar[kimlik] = oturum
    _oturumlar.move_to_end(kimlik)
    while len(_oturumlar) > EN_COK_OTURUM:
        _oturumlar.popitem(last=False)
    return {"fabrika": _fabrika(f), "durum": _durum(oturum)}


def _ilerle(govde: dict) -> dict:
    oturum = _bul(govde)
    oturum.ilerle(_sayi(govde, "zaman", 0, 1e6) - oturum.zaman)
    return _durum(oturum)


def _boz(govde: dict) -> dict:
    return _olay(govde, lambda o: o.boz(_yazi(govde, "makine"), _sayi(govde, "sure", 1, 480)))


def _uzat(govde: dict) -> dict:
    return _olay(
        govde, lambda o: o.tamiri_uzat(_yazi(govde, "makine"), _sayi(govde, "sure", 1, 480))
    )


def _siparis(govde: dict) -> dict:
    def ekle(o: Oturum) -> None:
        ad = _yazi(govde, "urun")
        urun = next((s.urun for s in o.fabrika.siparisler if s.urun.ad == ad), None)
        if urun is None:
            raise IstekHatasi(422, "Bu fabrikada böyle bir ürün yok")
        o.siparis_ekle(urun, o.zaman + _sayi(govde, "sure", 1, 1440), 3)

    return _olay(govde, ekle)


def _karar(govde: dict) -> dict:
    onay = govde.get("onay")
    if not isinstance(onay, bool):
        raise IstekHatasi(422, "İstek anlaşılmadı")
    return _dene(_bul(govde), lambda o: o.cevapla(onay))


def _olay(govde: dict, yap) -> dict:
    """Saati ekrandaki ana getirip olayı uygular."""
    oturum = _bul(govde)
    oturum.ilerle(min(_sayi(govde, "zaman", 0, 1e6), oturum.sonraki_durak) - oturum.zaman)
    return _dene(oturum, yap)


def _dene(oturum: Oturum, yap) -> dict:
    try:
        yap(oturum)
    except ValueError as hata:
        raise IstekHatasi(409, str(hata)) from hata
    return _durum(oturum)


def _bul(govde: dict) -> Oturum:
    kimlik = _yazi(govde, "oturum", 64)
    if kimlik not in _oturumlar:
        raise IstekHatasi(404, "Gün bulunamadı")
    return _oturumlar[kimlik]


def _yazi(govde: dict, alan: str, en_cok: int = 100) -> str:
    deger = govde.get(alan)
    if not isinstance(deger, str) or not 0 < len(deger) <= en_cok:
        raise IstekHatasi(422, "İstek anlaşılmadı")
    return deger


def _sayi(govde: dict, alan: str, en_az: float, en_cok: float) -> float:
    deger = govde.get(alan)
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not en_az <= deger <= en_cok:
        raise IstekHatasi(422, "İstek anlaşılmadı")
    return deger


_YOLLAR = {
    "fabrikalar": _fabrikalar,
    "tanim": _tanim,
    "denetle": _denetle,
    "yaml-yaz": _yaml_yaz,
    "yaml-oku": _yaml_oku,
    "gun": _gun,
    "ilerle": _ilerle,
    "boz": _boz,
    "uzat": _uzat,
    "siparis": _siparis,
    "karar": _karar,
}


# --- ekrana hazırlama ---


def _fabrika(f: Fabrika) -> dict:
    sira = _islem_sirasi(f)
    return {
        "ad": f.ad,
        "acilis": f.acilis,
        "makineler": [
            {
                "id": m.id,
                "ad": m.ad,
                "islemler": sorted(m.hizlar, key=sira.get),
                "tamir": m.tamir_suresi,
                "asama": min(sira[i] for i in m.hizlar),
            }
            for m in f.makineler
        ],
        "urunler": list(dict.fromkeys(s.urun.ad for s in f.siparisler)),
        "sureler": {s.urun.ad: sum(a.sure for a in s.urun.adimlar) for s in f.siparisler},
    }


def _siparisler(f: Fabrika) -> list[dict]:
    return [
        {
            "id": s.id,
            "urun": s.urun.ad,
            "teslim": s.teslim,
            "oncelik": s.oncelik,
            "gelis": s.gelis,
            "adimlar": [a.islem for a in s.urun.adimlar],
            "kollar": _kollar(s.urun),
        }
        for s in f.siparisler
    ]


def _islem_sirasi(f: Fabrika) -> dict[str, int]:
    """Her işlemin üretim hattındaki yeri: kendisinden önce gelen en uzun zincir."""
    sira = {islem: 0 for m in f.makineler for islem in m.hizlar}
    for _ in range(len(sira)):
        for s in f.siparisler:
            for adim in s.urun.adimlar:
                for no in adim.onceki:
                    once = s.urun.adimlar[no].islem
                    if once != adim.islem:
                        yer = min(sira[once] + 1, len(sira))
                        sira[adim.islem] = max(sira[adim.islem], yer)
    return sira


def _kollar(urun: Urun) -> list[int]:
    """Ekranda ayrı kutu olarak ilerleyen parçalar: montajda birleşip tek kutu olurlar."""
    kollar: list[int] = []
    for adim in urun.adimlar:
        bos = max(kollar, default=-1) + 1
        kollar.append(min((kollar[no] for no in adim.onceki), default=bos))
    return kollar


def _isler(o: Oturum, sonuc: Sonuc) -> list[dict]:
    return [
        {
            "siparis": k.is_.siparis.id,
            "adim": k.is_.adim_no,
            "islem": k.is_.adim.islem,
            "makine": k.makine.id,
            "bas": k.baslangic,
            "bit": k.bitis,
            "risk": round(o.risk(k), 3),
        }
        for k in sonuc.kayitlar
    ]


def _durum(o: Oturum) -> dict:
    s = o.gosterilen
    return {
        "zaman": o.zaman,
        "durak": o.sonraki_durak,
        "bitti": o.bitti,
        "siparisler": _siparisler(s.fabrika),
        "isler": _isler(o, s),
        "yarim": [
            {"siparis": k.is_.siparis.id, "makine": k.makine.id, "bas": k.baslangic, "bit": k.bitis}
            for k in s.yarim_kalanlar
        ],
        "duruslar": [
            {"makine": d.makine_id, "bas": d.baslangic, "bit": d.bitis, "bakim": d.bakim}
            for d in s.duruslar
        ],
        "gecikme": _gecikmeler(s),
        "puan": s.agirlikli_gecikme,
        "bozulan": sorted({i.siparis.id for i in s.bozulanlar}),
        "oneri": _oneri(o) if o.bekleyen else None,
        "mesajlar": [
            {
                "zaman": m.zaman,
                "kimden": m.kimden,
                "kime": m.kime,
                "tur": m.tur.value,
                "metin": m.icerik,
                "ayrinti": m.tur in AYRINTI,
            }
            for m in o.mesajlar
        ],
        "kararlar": [_karar_ozeti(k) for k in o.kararlar],
        "tepkisiz": _tepkisiz(o) if o.bitti else None,
    }


def _gecikmeler(s: Sonuc) -> dict[str, float]:
    return {x.id: s.gecikme(x) for x in s.geciken_siparisler}


def _tepkisiz(o: Oturum) -> dict:
    s = o.tepkisiz_gun()
    return {"puan": s.agirlikli_gecikme, "gecikme": _gecikmeler(s)}


def _karar_ozeti(k: KararKaydi) -> dict:
    tur, hedef, _ = k.kimlik
    return {
        "tur": tur,
        "hedef": hedef,
        "zaman": k.zaman,
        "baslik": k.baslik,
        "soruldu": k.soruldu,
        "puan": k.secilen.agirlikli_gecikme,
        "beklemePuani": k.bekleme_puani,
        "gecikme": sum(_gecikmeler(k.secilen).values()),
        "beklemeGecikme": k.bekleme and sum(_gecikmeler(k.bekleme).values()),
    }


def _oneri(o: Oturum) -> dict:
    f, oneri = o.fabrika, o.bekleyen
    tur, hedef, *_ = oneri.kimlik
    makine = next((m for m in f.makineler if m.id == hedef), None) if tur != "siparis" else None
    durus = None
    if makine:
        durus = next(d for d in reversed(oneri.tahmin.duruslar) if d.makine_id == hedef)
    return {
        "tur": tur,
        "once": _isler(o, o.sonuc),  # onaylanana kadar sahada geçerli plan görünür
        "siparis": None if makine else hedef,
        "makine": makine and makine.id,
        "makineAdi": makine and makine.ad,
        "baslik": oneri.baslik,
        "sure": durus and durus.bitis - oneri.zaman,
        "bitis": durus and durus.bitis,
        "risk": oneri.risk,
        "bekleme": oneri.bekleme
        and {
            "isler": _isler(o, oneri.bekleme),
            "gecikme": _gecikmeler(oneri.bekleme),
            "puan": oneri.bekleme.agirlikli_gecikme,
        },
        "yeniSira": bool(oneri.plan.one_alinan),
        "gecikecek": [
            {"siparis": s.id, "urun": s.urun.ad, "oncelik": s.oncelik, "dakika": dk}
            for s, dk in sorted(oneri.gecikme_artisi.items(), key=lambda g: -g[1])
        ],
        "secenekler": [{"ad": ad, "puan": puan} for ad, puan in oneri.secenekler],
    }
