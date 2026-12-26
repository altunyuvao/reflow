// İnternetteki sürümde ReFlow'un Python kodu burada, ziyaretçinin tarayıcısında çalışır.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";

async function hazirla() {
  const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
  const [py, kod] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE }),
    fetch("reflow.zip").then((c) => { if (!c.ok) throw new Error("reflow.zip yok"); return c.arrayBuffer(); }),
  ]);
  await py.loadPackage("pyyaml");
  py.unpackArchive(kod, "zip", { extractDir: "/reflow" });
  return py.runPython(`
import json, sys
sys.path.insert(0, "/reflow")
from ekran.gun import IstekHatasi, cagir

def _cagir(yol, govde):
    try:
        return json.dumps({"cevap": cagir(yol, json.loads(govde))})
    except IstekHatasi as hata:
        return json.dumps({"hata": str(hata)})

_cagir
`);
}

const hazir = hazirla();
self.onmessage = async ({ data: { no, yol, govde } }) => {
  try {
    const cagir = await hazir;
    self.postMessage({ no, ...JSON.parse(cagir(yol, JSON.stringify(govde))) });
  } catch (hata) {
    console.error(hata);
    self.postMessage({ no, hata: "Program yüklenemedi. İnternetini kontrol edip sayfayı yenile" });
  }
};
