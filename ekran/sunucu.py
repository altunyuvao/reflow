"""Ekranın sunucusu. Kararları reflow paketi verir; burası onları ekrana hazırlar.

Tarayıcı saati kendi ilerletir ve yalnızca `durak` anında, yani yeni bir olay
olduğunda sunucuya sorar. Her tarayıcı sekmesinin kendi günü vardır.
"""

from collections import Counter, OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from reflow.ajanlar import Oneri, Tur
from reflow.modeller import Fabrika, Urun
from reflow.oturum import Oturum
from reflow.yukleyici import fabrika_yukle

KOK = Path(__file__).parent
FABRIKALAR = {y.stem: y for y in sorted((KOK.parent / "fabrikalar").glob("*.yaml"))}
EN_COK_OTURUM = 50
AYRINTI = {Tur.IS_DUYURUSU, Tur.TEKLIF, Tur.GECIKME_ETKISI, Tur.IS_ATANDI, Tur.ONE_ALMA_ISTEGI, Tur.TAKAS}

uygulama = FastAPI(title="ReFlow")
_oturumlar: OrderedDict[str, Oturum] = OrderedDict()


class Gun(BaseModel):
    oturum: str = Field(min_length=8, max_length=64)


class YeniGun(Gun):
    fabrika: str


class Ilerleme(Gun):
    zaman: float = Field(ge=0)


class Bozma(Ilerleme):
    makine: str
    sure: float = Field(gt=0, le=240)


class Karar(Gun):
    onay: bool


@uygulama.get("/api/fabrikalar")
def fabrikalar() -> list[dict]:
    return [{"id": k, "ad": fabrika_yukle(y).ad} for k, y in FABRIKALAR.items()]


@uygulama.post("/api/gun")
def yeni_gun(istek: YeniGun) -> dict:
    if istek.fabrika not in FABRIKALAR:
        raise HTTPException(404, "Böyle bir fabrika yok")
    oturum = Oturum(fabrika_yukle(FABRIKALAR[istek.fabrika]))
    _oturumlar[istek.oturum] = oturum
    _oturumlar.move_to_end(istek.oturum)
    while len(_oturumlar) > EN_COK_OTURUM:
        _oturumlar.popitem(last=False)
    return {"fabrika": _fabrika(oturum.fabrika), "durum": _durum(oturum)}


@uygulama.post("/api/ilerle")
def ilerle(istek: Ilerleme) -> dict:
    oturum = _bul(istek)
    oturum.ilerle(istek.zaman - oturum.zaman)
    return _durum(oturum)


@uygulama.post("/api/boz")
def boz(istek: Bozma) -> dict:
    oturum = _bul(istek)
    oturum.ilerle(min(istek.zaman, oturum.sonraki_durak) - oturum.zaman)
    try:
        oturum.boz(istek.makine, istek.sure)
    except ValueError as hata:
        raise HTTPException(409, str(hata)) from hata
    return _durum(oturum)


@uygulama.post("/api/karar")
def karar(istek: Karar) -> dict:
    oturum = _bul(istek)
    try:
        oturum.cevapla(istek.onay)
    except ValueError as hata:
        raise HTTPException(409, str(hata)) from hata
    return _durum(oturum)


def _bul(istek: Gun) -> Oturum:
    if istek.oturum not in _oturumlar:
        raise HTTPException(404, "Gün bulunamadı")
    return _oturumlar[istek.oturum]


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
                "asama": min(sira[i] for i in m.hizlar),
            }
            for m in f.makineler
        ],
        "urunler": list(dict.fromkeys(s.urun.ad for s in f.siparisler)),
        "siparisler": [
            {
                "id": s.id,
                "urun": s.urun.ad,
                "teslim": s.teslim,
                "oncelik": s.oncelik,
                "adimlar": [a.islem for a in s.urun.adimlar],
                "kollar": _kollar(s.urun),
            }
            for s in f.siparisler
        ],
    }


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


def _durum(o: Oturum) -> dict:
    s = o.gosterilen
    return {
        "zaman": o.zaman,
        "durak": o.sonraki_durak,
        "bitti": o.bitti,
        "isler": [
            {
                "siparis": k.is_.siparis.id,
                "adim": k.is_.adim_no,
                "islem": k.is_.adim.islem,
                "makine": k.makine.id,
                "bas": k.baslangic,
                "bit": k.bitis,
                "risk": round(o.risk(k), 3),
            }
            for k in s.kayitlar
        ],
        "yarim": [
            {"siparis": k.is_.siparis.id, "makine": k.makine.id, "bas": k.baslangic, "bit": k.bitis}
            for k in s.yarim_kalanlar
        ],
        "duruslar": [
            {"makine": d.makine_id, "bas": d.baslangic, "bit": d.bitis, "bakim": d.bakim}
            for d in s.duruslar
        ],
        "gecikme": {x.id: s.gecikme(x) for x in s.geciken_siparisler},
        "puan": s.agirlikli_gecikme,
        "bozulan": sorted({i.siparis.id for i in s.bozulanlar}),
        "oneri": _oneri(o.fabrika, o.bekleyen) if o.bekleyen else None,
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
        "tepkisiz": o.tepkisiz_gecikme() if o.bitti else None,
    }


def _oneri(f: Fabrika, oneri: Oneri) -> dict:
    tur, makine_id, *_ = oneri.kimlik
    durus = next(d for d in reversed(oneri.tahmin.duruslar) if d.makine_id == makine_id)
    adlar = {m.id: m.ad for m in f.makineler}
    dagilim = Counter(oneri.plan.atamalar.values())
    kalan = dagilim.pop(makine_id, 0)
    return {
        "tur": tur,
        "makine": makine_id,
        "makineAdi": adlar[makine_id],
        "baslik": oneri.baslik,
        "sure": durus.bitis - oneri.zaman,
        "bitis": durus.bitis,
        "risk": oneri.risk,
        "tasinan": [{"makine": adlar[m], "adet": n} for m, n in dagilim.most_common()],
        "bekleyen": kalan,
        "yeniSira": bool(oneri.plan.one_alinan),
        "gecikecek": [
            {"siparis": s.id, "urun": s.urun.ad, "oncelik": s.oncelik, "dakika": dk}
            for s, dk in sorted(oneri.gecikme_artisi.items(), key=lambda g: -g[1])
        ],
        "secenekler": [{"ad": ad, "puan": puan} for ad, puan in oneri.secenekler],
    }


uygulama.mount("/", StaticFiles(directory=KOK / "sayfa", html=True))
