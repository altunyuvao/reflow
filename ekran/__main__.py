"""python -m ekran: ekranı açar."""

import argparse
import threading
import webbrowser

import uvicorn

from .sunucu import uygulama

if __name__ == "__main__":
    ayristirici = argparse.ArgumentParser(prog="ekran")
    ayristirici.add_argument("--port", type=int, default=8501)
    ayristirici.add_argument("--tarayici-acma", action="store_true")
    secenekler = ayristirici.parse_args()
    adres = f"http://localhost:{secenekler.port}"
    if not secenekler.tarayici_acma:
        threading.Timer(1.5, webbrowser.open, [adres]).start()
    print(f"ReFlow: {adres}  (kapatmak için Ctrl+C)", flush=True)
    # Yalnızca bu bilgisayardan erişilir.
    uvicorn.run(uygulama, host="127.0.0.1", port=secenekler.port, log_level="warning")
