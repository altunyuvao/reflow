// İstekler bilgisayarda sunucuya, internetteki sürümde tarayıcıda çalışan Python'a gider.
const YAYIN = "yayin" in document.documentElement.dataset;
const bekleyenler = new Map();
let isci, sayac = 0;

function isciyeSor(yol, govde) {
  isci ??= isciKur();
  return new Promise((tamam, olmadi) => {
    bekleyenler.set(++sayac, { tamam, olmadi });
    isci.postMessage({ no: sayac, yol, govde });
  });
}

function isciKur() {
  const yeni = new Worker("python.js", { type: "module" });
  yeni.onmessage = ({ data }) => {
    const { tamam, olmadi } = bekleyenler.get(data.no);
    bekleyenler.delete(data.no);
    if (data.hata) olmadi(new Error(data.hata));
    else tamam(data.cevap);
  };
  yeni.onerror = () => {
    for (const { olmadi } of bekleyenler.values()) olmadi(new Error("Program yüklenemedi. İnternetini kontrol edip sayfayı yenile"));
    bekleyenler.clear();
  };
  return yeni;
}

async function sunucuyaSor(yol, govde) {
  let cevap;
  try {
    cevap = await fetch(`api/${yol}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde),
    });
  } catch {
    throw new Error("Programa ulaşılamıyor. ReFlow penceresinin açık olduğunu kontrol et");
  }
  const veri = await cevap.json();
  if (!cevap.ok) throw new Error(typeof veri.detail === "string" ? veri.detail : "İstek anlaşılmadı");
  return veri;
}

export const iste = (yol, govde = {}) => (YAYIN ? isciyeSor : sunucuyaSor)(yol, govde);
