"""Ekranı bu bilgisayarda sunar; istekleri gun.py yanıtlar."""

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from .gun import IstekHatasi, cagir

uygulama = FastAPI(title="ReFlow", docs_url=None, redoc_url=None, openapi_url=None)


@uygulama.post("/api/{yol}")
def istek(yol: str, govde: dict = Body(default_factory=dict)) -> object:
    try:
        return cagir(yol, govde)
    except IstekHatasi as hata:
        raise HTTPException(hata.kod, str(hata)) from hata


uygulama.mount("/", StaticFiles(directory=Path(__file__).parent / "sayfa", html=True))
