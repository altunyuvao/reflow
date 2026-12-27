import json
import subprocess
import sys
import zipfile

from ekran.yayinla import hazirla


def test_yayindaki_zip_tek_basina_calisir(tmp_path):
    """Tarayıcıdaki Python'da yalnızca PyYAML ve bu zip vardır."""
    hazirla(tmp_path / "site")
    assert "data-yayin" in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "site" / "reflow.zip") as arsiv:
        arsiv.extractall(tmp_path / "kod")
        assert {"LICENSE", "simpy/LICENSE.rst"} <= set(arsiv.namelist())
    kod = """
import json, sys
for ad in ("numpy", "sklearn", "fastapi", "ortools"):
    sys.modules[ad] = None  # içe aktarılırsa hata verir
from ekran.gun import cagir
cagir("gun", {"oturum": "x", "fabrika": "mobilya"})
durum = cagir("boz", {"oturum": "x", "makine": "M1", "sure": 60, "zaman": 40})
print(json.dumps([len(cagir("fabrikalar", {})), "isler" in durum]))
"""
    cikti = subprocess.run(
        [sys.executable, "-c", kod], cwd=tmp_path / "kod", capture_output=True, text=True, check=True
    )
    adet, calisti = json.loads(cikti.stdout)
    assert adet >= 6 and calisti
