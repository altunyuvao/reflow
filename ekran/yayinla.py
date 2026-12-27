"""python -m ekran.yayinla KLASOR: sunucusuz çalışan siteyi hazırlar.

Sayfanın yanına ReFlow'un Python kodunu, fabrikaları ve SimPy'yi tek bir zip olarak
koyar; python.js bunları tarayıcıda açar.
"""

import argparse
import shutil
import zipfile
from importlib.metadata import files
from pathlib import Path

import simpy

KOK = Path(__file__).parent.parent
DOSYALAR = ["LICENSE", "reflow/*.py", "reflow/veri/model.json", "ekran/__init__.py", "ekran/gun.py", "fabrikalar/*.yaml"]
GEREKMEYEN = {"egitim.py", "optimum.py", "karsilastirma.py", "__main__.py"}


def hazirla(hedef: Path) -> None:
    shutil.copytree(KOK / "ekran" / "sayfa", hedef, dirs_exist_ok=True)
    sayfa = hedef / "index.html"
    html = sayfa.read_text(encoding="utf-8")
    isaretli = html.replace('<html lang="tr">', '<html lang="tr" data-yayin>')
    if isaretli == html:
        raise RuntimeError("index.html içinde <html> etiketi bulunamadı")
    sayfa.write_text(isaretli, encoding="utf-8")
    (hedef / ".nojekyll").touch()

    with zipfile.ZipFile(hedef / "reflow.zip", "w", zipfile.ZIP_DEFLATED) as arsiv:
        for desen in DOSYALAR:
            for dosya in sorted(KOK.glob(desen)):
                if dosya.name not in GEREKMEYEN:
                    arsiv.write(dosya, dosya.relative_to(KOK))
        paket = Path(simpy.__file__).parent
        for dosya in sorted(paket.rglob("*.py")):
            arsiv.write(dosya, dosya.relative_to(paket.parent))
        for dosya in files("simpy") or ():  # SimPy'nin lisansı da onunla dağıtılmalı
            if "LICENSE" in dosya.name:
                arsiv.write(dosya.locate(), f"simpy/{dosya.name}")


if __name__ == "__main__":
    ayristirici = argparse.ArgumentParser(prog="ekran.yayinla")
    ayristirici.add_argument("klasor", type=Path)
    hazirla(ayristirici.parse_args().klasor)
