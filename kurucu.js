// Kendi fabrikanı kurma sayfası. Form, YAML dosyasıyla aynı tanımı düzenler; formda alanı
// olmayan bilgiler (montaj, sürekli akış, sensör, hazırlık) satırda `ham` olarak korunur.
import { iste } from "./istek.js";
import { resim } from "./urunler.js";

const $ = (id) => document.getElementById(id);
const DEPO = "reflow-fabrikalarim";
const temiz = (metin) => String(metin ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const ONCELIKLER = [[1, "Normal"], [2, "Önemli"], [3, "Acil"]];
const saatYaz = (dk) => `${String(Math.floor(dk / 60) % 24).padStart(2, "0")}:${String(Math.round(dk) % 60).padStart(2, "0")}`;
const dakikaOku = (saat) => { const [s, d] = saat.split(":").map(Number); return s * 60 + d; };

export function kayitlar() {
  // Bozulmuş bir kayıt sayfanın açılmasını engellemesin.
  try {
    const liste = JSON.parse(localStorage.getItem(DEPO));
    return Array.isArray(liste) ? liste.filter((k) => k?.id && ["makineler", "urunler", "siparisler"].every((a) => Array.isArray(k.tanim?.[a]))) : [];
  } catch { return []; }
}
function kaydet(liste) {
  try { localStorage.setItem(DEPO, JSON.stringify(liste)); } catch { /* kayıt kapalıysa bu ziyarette kalır */ }
}

const ORNEK = {
  ad: "Pizzacı", acilis: "11:00",
  makineler: [
    { ad: "Tezgâh", isler: "hazırlama", adet: 1, tamir: 20 },
    { ad: "Fırın", isler: "pişirme", adet: 2, tamir: 45 },
    { ad: "Paket", isler: "paketleme", adet: 1, tamir: 15 },
  ],
  urunler: [
    { ad: "Margarita", adimlar: [{ islem: "hazırlama", sure: 5 }, { islem: "pişirme", sure: 12 }, { islem: "paketleme", sure: 3 }] },
    { ad: "Karışık", adimlar: [{ islem: "hazırlama", sure: 8 }, { islem: "pişirme", sure: 15 }, { islem: "paketleme", sure: 3 }] },
  ],
  siparisler: [],
};

let f = null; // düzenlenen fabrika
let kimlik = null; // kayıtlı bir fabrika düzenleniyorsa kimliği
let kapaninca = () => {};
let denetimSayaci = 0, denetimNo = 0;

// --- tanım <-> form ---
function formaCevir(tanim) {
  return {
    ad: tanim.ad, acilis: tanim.acilis,
    makineler: tanim.makineler.map((m) => ({
      ad: m.ad ?? m.id, adet: 1, tamir: m.tamir_suresi ?? 60, ham: m,
      isler: Object.entries(m.islemler).map(([ad, h]) => (h === 1 ? ad : `${ad} x${h}`)).join(", "),
    })),
    urunler: tanim.urunler.map((u) => ({ ad: u.ad, adimlar: u.adimlar.map((a) => ({ islem: a.islem, sure: a.sure, ham: a })) })),
    siparisler: tanim.siparisler.map((s) => ({ urun: s.urun, teslim: s.teslim, oncelik: s.oncelik ?? 1 })),
  };
}

function isleriOku(metin) {
  const isler = {};
  for (const parca of metin.split(",")) {
    const [, ad, hiz] = parca.trim().match(/^(.*?)(?:\s*[x×]\s*(\d+(?:[.,]\d+)?))?$/);
    if (ad) isler[ad.toLocaleLowerCase("tr")] = hiz ? Number(hiz.replace(",", ".")) : 1;
  }
  return isler;
}

function tanimaCevir() {
  const makineler = f.makineler.flatMap((m) => {
    const islemler = isleriOku(m.isler);
    const { hazirlik, ...ham } = m.ham ?? {};
    const kalan = Object.fromEntries(Object.entries(hazirlik ?? {}).filter(([ad]) => ad in islemler));
    return Array.from({ length: m.adet }, (_, i) => ({
      ...ham, ad: m.adet > 1 ? `${m.ad} ${i + 1}` : m.ad, islemler, tamir_suresi: m.tamir,
      ...(Object.keys(kalan).length ? { hazirlik: kalan } : {}),
    }));
  }).map((m, i) => ({ id: `M${i + 1}`, ...m, id: `M${i + 1}` }));
  return {
    ad: f.ad.trim(), acilis: f.acilis, makineler,
    urunler: f.urunler.map((u) => ({ ad: u.ad.trim(), adimlar: u.adimlar.map((a) => ({ ...a.ham, islem: a.islem, sure: a.sure })) })),
    siparisler: f.siparisler.map((s, i) => ({
      id: `S${String(i + 1).padStart(2, "0")}`, urun: s.urun.trim(), teslim: s.teslim, oncelik: s.oncelik,
    })),
  };
}

const islemler = () => [...new Set(f.makineler.flatMap((m) => Object.keys(isleriOku(m.isler))))];

// En dolu işin hızına göre teslim saatlerini aralıklı dağıtır.
function siparisleriYaz(adet, pay) {
  const guc = {};
  for (const m of f.makineler) for (const [ad, h] of Object.entries(isleriOku(m.isler))) guc[ad] = (guc[ad] ?? 0) + h * m.adet;
  const yuk = {};
  for (const u of f.urunler) for (const a of u.adimlar) yuk[a.islem] = (yuk[a.islem] ?? 0) + a.sure / (guc[a.islem] || 1) / f.urunler.length;
  const aralik = Math.max(1, ...Object.values(yuk));
  const acilis = dakikaOku(f.acilis);
  f.siparisler = Array.from({ length: adet }, (_, i) => {
    const u = f.urunler[i % f.urunler.length];
    const tek = u.adimlar.reduce((t, a) => t + a.sure, 0);
    const teslim = acilis + (tek * 1.2 + (i + 1) * aralik) * pay;
    return { urun: u.ad, teslim: saatYaz(Math.min(1435, Math.ceil(teslim / 5) * 5)), oncelik: i % 5 === 3 ? 3 : i % 3 === 1 ? 2 : 1 };
  });
}

// --- çizim ---
const secenekler = (liste, secili) => liste.map(([d, ad]) => `<option value="${temiz(d)}" ${String(d) === String(secili) ? "selected" : ""}>${temiz(ad)}</option>`).join("");
const sil = (yol, ad) => `<button type="button" class="sil" data-sil="${yol}" aria-label="${temiz(ad)} satırını sil">×</button>`;

function ciz() {
  const isler = islemler();
  $("k-ad").value = f.ad;
  $("k-acilis").value = f.acilis;
  $("k-makineler").innerHTML = f.makineler.map((m, i) => `<div class="k-satir makine-satir">
    <label><span>Makinenin adı</span><input data-yol="makineler.${i}.ad" value="${temiz(m.ad)}" maxlength="30"></label>
    <label><span>Yaptığı iş</span><input data-yol="makineler.${i}.isler" value="${temiz(m.isler)}" maxlength="80" placeholder="kesim, delme"></label>
    <label class="dar"><span>Kaç tane</span><input type="number" min="1" max="9" data-yol="makineler.${i}.adet" value="${m.adet}"></label>
    <label class="dar"><span>Tamiri (dk)</span><input type="number" min="1" max="480" data-yol="makineler.${i}.tamir" value="${m.tamir}"></label>
    ${sil(`makineler.${i}`, m.ad)}</div>`).join("");
  $("k-urunler").innerHTML = f.urunler.map((u, i) => `<div class="k-urun">
    <div class="k-satir"><span class="k-resim">${resim(u.ad)}</span>
      <label><span>Ürünün adı</span><input data-yol="urunler.${i}.ad" value="${temiz(u.ad)}" maxlength="30"></label>${sil(`urunler.${i}`, u.ad)}</div>
    <ol class="k-adimlar">${u.adimlar.map((a, j) => {
      const ozel = a.ham?.once ? `${a.ham.once.join(" ve ")} bitince` : a.ham?.akis ? "akarak" : a.ham?.en_cok_bekleme ? `en çok ${a.ham.en_cok_bekleme} dk bekler` : "";
      return `<li><select data-yol="urunler.${i}.adimlar.${j}.islem" aria-label="${j + 1}. adımın işi">${secenekler([...new Set([...isler, a.islem])].map((x) => [x, x]), a.islem)}</select>
        <input type="number" min="1" max="1440" data-yol="urunler.${i}.adimlar.${j}.sure" value="${a.sure}" aria-label="Süresi, dakika"> dk
        ${u.adimlar.length > 1 ? sil(`urunler.${i}.adimlar.${j}`, "Adım") : ""}${ozel ? `<small>${temiz(ozel)}</small>` : ""}</li>`;
    }).join("")}<li><button type="button" class="baglanti" data-ekle="adim" data-no="${i}">+ Adım ekle</button></li></ol></div>`).join("");
  $("k-siparisler").innerHTML = f.siparisler.map((s, i) => `<div class="k-satir siparis-satir"><b>${i + 1}</b>
    <select data-yol="siparisler.${i}.urun" aria-label="Ürün">${secenekler([...new Set([...f.urunler.map((u) => u.ad), s.urun])].map((x) => [x, x]), s.urun)}</select>
    <input type="time" data-yol="siparisler.${i}.teslim" value="${s.teslim}" aria-label="Teslim saati">
    <select data-yol="siparisler.${i}.oncelik" aria-label="Öncelik">${secenekler(ONCELIKLER, s.oncelik)}</select>${sil(`siparisler.${i}`, "Sipariş")}</div>`).join("");
  $("k-siparis-ozet").textContent = `${f.siparisler.length} sipariş`;
  $("k-sil").hidden = !kimlik;
  denetle();
}

// Yazdıkça fabrikayı sorunsuz bir günde dener ve sonucu sağda gösterir.
function denetle() {
  clearTimeout(denetimSayaci);
  denetimSayaci = setTimeout(async () => {
    const no = ++denetimNo;
    let html, uygun = false;
    try {
      const d = await iste("denetle", { tanim: tanimaCevir() });
      const bitis = saatYaz(dakikaOku(f.acilis) + d.bitis);
      uygun = true;
      html = `<h2>Fabrikan çalışıyor</h2><dl><div><dt>Son iş biter</dt><dd>${bitis}</dd></div>
        <div><dt>Geç kalan</dt><dd>${d.geciken ? `${d.geciken} sipariş` : "Yok"}</dd></div>
        <div><dt>En yoğun makine</dt><dd>${temiz(d.enDolu)}, %${Math.round(d.doluluk * 100)} dolu</dd></div></dl>
        ${d.geciken ? "<p>Makine bozulmadan bile gecikme var. Teslim saatlerini ileri al veya makine ekle.</p>" : "<p>Sorunsuz bir günde her sipariş yetişiyor. Şimdi bir makineyi bozup dene.</p>"}`;
    } catch (hata) {
      html = `<h2>Bir şey eksik</h2><p class="k-hata">${temiz(hata.message)}</p>`;
    }
    if (no !== denetimNo) return;
    $("k-durum").innerHTML = html;
    $("k-dene").disabled = !uygun;
  }, 250);
}

function yolaYaz(yol, deger) {
  const adimlar = yol.split("."), son = adimlar.pop();
  adimlar.reduce((o, a) => o[a], f)[son] = deger;
}

function alanDegisti(e) {
  const { yol } = e.target.dataset;
  if (e.target.id === "k-ad") f.ad = e.target.value;
  else if (e.target.id === "k-acilis") f.acilis = e.target.value;
  else if (yol) {
    const sayi = e.target.type === "number" || yol.endsWith("oncelik");
    const parca = yol.split(".");
    // Ürünün adı değişince siparişleri de onunla değişir.
    if (parca[0] === "urunler" && parca[2] === "ad") {
      const eski = f.urunler[parca[1]].ad;
      for (const s of f.siparisler) if (s.urun === eski) s.urun = e.target.value;
    }
    yolaYaz(yol, sayi ? Number(e.target.value) : e.target.value);
  } else return;
  denetle();
}

function tikla(e) {
  const { sil: silinen, ekle, no } = e.target.dataset;
  if (silinen) {
    const parca = silinen.split("."), i = +parca.pop();
    parca.reduce((o, a) => o[a], f).splice(i, 1);
  } else if (ekle === "makine") f.makineler.push({ ad: "Yeni makine", isler: islemler()[0] ?? "", adet: 1, tamir: 60 });
  else if (ekle === "urun") f.urunler.push({ ad: `Ürün ${f.urunler.length + 1}`, adimlar: islemler().slice(0, 3).map((islem) => ({ islem, sure: 10 })) });
  else if (ekle === "adim") f.urunler[no].adimlar.push({ islem: islemler()[0] ?? "", sure: 10 });
  else if (ekle === "siparis") f.siparisler.push({ ...(f.siparisler.at(-1) ?? { urun: f.urunler[0]?.ad ?? "", teslim: saatYaz(dakikaOku(f.acilis) + 120), oncelik: 1 }) });
  else if (ekle === "siparisler") siparisleriYaz(Math.min(60, Math.max(1, +$("k-adet").value || 12)), +$("k-pay").value);
  else return;
  ciz();
}

const bildir = (metin) => { $("k-durum").innerHTML = `<h2>Olmadı</h2><p class="k-hata">${temiz(metin)}</p>`; };

function dene() {
  const liste = kayitlar();
  const kayit = { id: kimlik ?? `benim:${Date.now().toString(36)}`, tanim: tanimaCevir() };
  const yer = liste.findIndex((k) => k.id === kayit.id);
  if (yer < 0) liste.push(kayit);
  else liste[yer] = kayit;
  kaydet(liste);
  kapat(kayit);
}

function kapat(secilen = null) {
  document.body.classList.remove("kurucuda");
  $("kurucu").hidden = true;
  kapaninca(secilen);
}

async function indir() {
  try {
    const metin = await iste("yaml-yaz", { tanim: tanimaCevir() });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([metin], { type: "text/yaml" }));
    a.download = `${f.ad.trim().toLocaleLowerCase("tr").replace(/\s+/g, "-")}.yaml`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } catch (hata) { bildir(hata.message); }
}

async function yukle(e) {
  const dosya = e.target.files[0];
  e.target.value = "";
  if (!dosya) return;
  try {
    const metin = await dosya.text();
    if (!metin.trim()) throw new Error("Dosya boş");
    f = formaCevir(await iste("yaml-oku", { metin }));
    ciz();
  } catch (hata) { bildir(hata.message); }
}

async function baslangicSec(e) {
  const secilen = e.target.value;
  try {
    f = secilen === "ornek" ? structuredClone(ORNEK) : formaCevir(await iste("tanim", { fabrika: secilen }));
    if (!f.siparisler.length) siparisleriYaz(12, 1.4);
    ciz();
  } catch (hata) { bildir(hata.message); }
}

/** kayit verilirse o düzenlenir. Kapanınca `bitince(kayıt | null)` çağrılır. */
export function kurucuyuAc(hazirlar, kayit, bitince) {
  kapaninca = bitince;
  kimlik = kayit?.id ?? null;
  f = kayit ? formaCevir(kayit.tanim) : structuredClone(ORNEK);
  if (!f.siparisler.length) siparisleriYaz(12, 1.4);
  $("k-baslangic").innerHTML = `<option value="ornek">Küçük bir örnek (pizzacı)</option>${secenekler(hazirlar.map((h) => [h.id, h.ad]))}`;
  $("k-baslangic").closest("label").hidden = Boolean(kayit);
  document.body.classList.add("kurucuda");
  $("kurucu").hidden = false;
  ciz();
  scrollTo(0, 0);
}

$("kurucu").addEventListener("input", alanDegisti);
// Makinelerin işleri değişince ürün adımlarındaki seçenekler de değişir.
$("kurucu").addEventListener("change", (e) => { if (/\.(isler|ad)$/.test(e.target.dataset.yol ?? "")) ciz(); });
$("kurucu").addEventListener("click", tikla);
$("k-dene").addEventListener("click", dene);
$("k-vazgec").addEventListener("click", () => kapat());
$("k-indir").addEventListener("click", indir);
$("k-yukle").addEventListener("change", yukle);
$("k-baslangic").addEventListener("change", baslangicSec);
$("k-sil").addEventListener("click", () => {
  if (!confirm(`"${f.ad}" silinsin mi? Geri alınamaz.`)) return;
  kaydet(kayitlar().filter((k) => k.id !== kimlik));
  kapat();
});
