import { iste } from "./istek.js";
import { kayitlar, kurucuyuAc } from "./kurucu.js";
import { kisaAd, resim } from "./urunler.js";

// Saat tarayıcıda akar; `durum.durak` anında yeni bir olay vardır ve Python'a sorulur.
const $ = (id) => document.getElementById(id);
const oturum = crypto.randomUUID();
const AN = 1e-6;
const SIMGELER = {
  makine: '<path d="M4 20V10l5 3v-3l5 3V5h5v15z"/>',
  siparis: '<path d="M4 8l8-4 8 4v9l-8 4-8-4zM4 8l8 4 8-4M12 12v9"/>',
  bakim: '<path d="M14 6a4 4 0 0 0 5 5l-8.500 8.500a2.100 2.100 0 0 1-3-3L16 8M14 6l2-2"/>',
  koordinator: '<path d="M5 5h14v10H10l-5 4z"/>',
  sen: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>',
};

let fabrika, durum, zaman = 0, oynuyor = false, hiz = 6, mesgul = false, sonKare = 0;
let sonrakiDegisim = 0, ayrinti = false;
let degisim = null; // son plan değişikliği: { kararlar, tasinan }
let anlatim = null; // arızayı iş iş anlatan sahneler: { sahneler, no }
let duraklama = 0; // değişen kutular fark edilsin diye saat kısa süre bekler
let tur = null; // ilk açılış tanıtımı: { no, siparis, makineler, durak }
let satirSayisi = 2, hazirlar = [];
let kutular = new Map(), makineler = new Map(), siparisler = new Map();

// --- yardımcılar ---
const saat = (dk) => {
  const t = Math.round(fabrika.acilis + dk) % 1440;
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
const dakika = (dk) => {
  const t = Math.max(1, Math.round(dk)), s = Math.floor(t / 60), k = t % 60;
  return s ? `${s} saat${k ? ` ${k} dk` : ""}` : `${t} dk`;
};
const temiz = (metin) => String(metin).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const buyuk = (metin) => metin.charAt(0).toLocaleUpperCase("tr") + metin.slice(1);
const renk = (urun) => `var(--urun-${fabrika.urunler.indexOf(urun) % 5})`;
const siparisNo = (id) => id.replace(/\D/g, "").replace(/^0+/, "") || id;
const siparisAdi = (id) => `${kisaAd(siparisler.get(id).urun)} ${siparisNo(id)}`;
const icindeMi = (x) => x.bas <= zaman + AN && zaman + AN < x.bit;

async function sor(yol, govde) {
  mesgul = true;
  document.body.classList.add("bekliyor");
  try {
    const veri = await iste(yol, { oturum, ...govde });
    $("uyari").hidden = true;
    return veri;
  } catch (hata) {
    oynuyor = false;
    $("uyari").textContent = `${hata.message}.`;
    $("uyari").hidden = false;
    kumandayiCiz();
    return null;
  } finally {
    mesgul = false;
    document.body.classList.remove("bekliyor");
  }
}

const hedefi = (o) => o?.makine ?? o?.siparis;

function yeniDurum(gelen) {
  if (!gelen) return;
  const once = durum?.oneri ? durum.oneri.once : durum?.isler;
  const baskaPlan = durum?.oneri && hedefi(durum.oneri) === hedefi(gelen.oneri) && durum.zaman === gelen.zaman;
  const onceki = durum?.kararlar.length ?? 0;
  durum = gelen;
  siparisler = new Map(durum.siparisler.map((s) => [s.id, s]));
  zaman = durum.zaman;
  if (durum.bitti) oynuyor = false;
  const kararlar = durum.kararlar.slice(onceki);
  if (once && kararlar.length && !durum.oneri) {
    degisim = { kararlar, tasinan: tasinanlar(once, durum.isler) };
    duraklama = performance.now() + 1800;
  }
  // Aynı olay için ikinci plan istendiyse anlatım tekrarlanmaz, doğrudan karara gelinir.
  anlatim = durum.oneri && durum.oneri.tur !== "bakim" ? { sahneler: sahneleriKur(durum.oneri), no: 0 } : null;
  if (anlatim && baskaPlan) anlatim.no = anlatim.sahneler.length - 1;
  hepsiniCiz();
}

async function yeniGun() {
  oynuyor = false;
  const kimlik = $("fabrika").value;
  const benim = kayitlar().find((k) => k.id === kimlik);
  $("kur").textContent = benim ? "Fabrikanı düzenle" : "Kendi fabrikanı kur";
  const gelen = await sor("gun", benim ? { tanim: benim.tanim } : { fabrika: kimlik });
  if (!gelen) return;
  fabrika = gelen.fabrika;
  durum = degisim = anlatim = null;
  ayrinti = false;
  turuBitir();
  sahayiKur();
  yeniDurum(gelen.durum);
}

// --- saha ---
function sahayiKur() {
  const saha = $("saha");
  saha.replaceChildren();
  kutular.clear();
  makineler.clear();
  const grupBoyu = (a) => fabrika.makineler.filter((m) => m.asama === a).length;
  const asamalar = [...new Set(fabrika.makineler.map((m) => m.asama))].sort((a, b) => a - b);
  saha.style.setProperty("--satir", satirSayisi = Math.max(...asamalar.map(grupBoyu)) > 2 ? 2 : 3);
  for (const asama of asamalar) {
    const grup = fabrika.makineler.filter((m) => m.asama === asama);
    const sutun = document.createElement("div");
    sutun.className = "asama";
    const adlar = [...new Set(grup.map((m) => m.islemler[0]))];
    sutun.innerHTML = `<h3>${adlar.map((a) => temiz(buyuk(a))).join(", ")}</h3>`;
    for (const m of grup) {
      const ek = m.islemler.length > 1 ? ` (${m.islemler.join(", ")})` : "";
      const kap = document.createElement("div");
      kap.className = "istasyon";
      kap.innerHTML = `<button type="button" class="makine" title="${temiz(m.ad + ek)}">
          <span class="ad">${temiz(m.ad)}<i class="isik"></i></span>
          <span class="hazne" style="display:block"><span class="dolum"></span></span>
          <span class="soz" style="display:block"></span></button>
        <div class="kuyruk"><span class="fazla"></span></div>`;
      const dugme = kap.querySelector(".makine");
      dugme.addEventListener("click", () => (makineler.get(m.id).bozuk ? uzatmayiSor(m) : bozmayiSor(m.id)));
      makineler.set(m.id, {
        ...m, dugme, isik: kap.querySelector(".isik"), hazne: kap.querySelector(".hazne"),
        dolum: kap.querySelector(".dolum"), soz: kap.querySelector(".soz"),
        kuyruk: kap.querySelector(".kuyruk"), fazla: kap.querySelector(".fazla"),
      });
      sutun.append(kap);
    }
    saha.append(sutun);
  }
  const cikis = document.createElement("div");
  cikis.className = "asama cikis";
  cikis.innerHTML = `<h3>Hazır</h3><div class="raf" id="raf"><div><b></b><span></span></div></div>`;
  saha.append(cikis);
  saha.insertAdjacentHTML("beforeend", '<svg class="oklar" aria-hidden="true"></svg>');
  // Kutudaki kısa ad ürünü ayırt etmeye yetmiyorsa renklerin anlamı da yazılır.
  const yeterli = new Set(fabrika.urunler.map(kisaAd)).size === fabrika.urunler.length;
  $("urunler").innerHTML = yeterli ? "" : fabrika.urunler
    .map((u) => `<li><i style="--renk:${renk(u)}"></i>${temiz(u)}</li>`).join("");
}

// Şu an bir makinede olan veya makine bekleyen parçalar
function parcalar(isler = durum.isler) {
  const acik = new Map();
  for (const x of isler) {
    if (x.bit <= zaman + AN) continue;
    const anahtar = `${x.siparis}/${siparisler.get(x.siparis).kollar[x.adim]}`;
    if (!acik.has(anahtar) || x.bas < acik.get(anahtar).bas) acik.set(anahtar, x);
  }
  // Sürekli akışta aynı sipariş birden çok makinede olabilir: her birinde bir kutu görünür.
  const cizilen = new Set(acik.values());
  for (const x of isler) {
    if (icindeMi(x) && !cizilen.has(x)) acik.set(`${x.siparis}/akis${x.adim}`, x);
  }
  return acik;
}

// İki plan arasında makinesi değişen parçalar
function tasinanlar(once, sonra) {
  const yeni = parcalar(sonra);
  return [...parcalar(once)].flatMap(([anahtar, x]) => {
    const y = yeni.get(anahtar);
    if (!y || y.adim !== x.adim || y.makine === x.makine) return [];
    return [{ anahtar, siparis: x.siparis, eski: x.makine, yeni: y.makine }];
  });
}

const KUTU_EN = 108, MINI_EN = 32;

function sahayiCiz() {
  const alan = $("saha").getBoundingClientRect();
  const yer = (el) => { const r = el.getBoundingClientRect(); return [r.left - alan.left, r.top - alan.top, r.width, r.height]; };
  // Karar beklerken kutular yerinde durur; önerilen değişiklik oklarla gösterilir.
  const isler = durum.oneri ? durum.oneri.once : durum.isler;
  const sahne = anlatim?.sahneler[anlatim.no];
  const odak = new Set(sahne?.odak);
  const hepsi = !durum.oneri ? [] : sahne?.oklar ?? tasinanlar(isler, durum.isler);
  // Kalabalık olmasın: oklar olayın olduğu makineden çıkan işleri gösterir, yoksa hepsini.
  const cikan = hepsi.filter((t) => t.eski === durum.oneri?.makine);
  const tasinacak = cikan.length ? cikan : hepsi;
  document.body.classList.toggle("anlatimda", odak.size > 0);
  const parlayan = new Set(tasinacak.map((t) => t.anahtar));
  const tasinan = new Set(durum.oneri ? [] : degisim?.tasinan.map((t) => t.anahtar));
  const acik = parcalar(isler);
  const yeniSiparis = durum.oneri?.siparis;
  if (yeniSiparis) {
    for (const [anahtar, x] of parcalar()) if (x.siparis === yeniSiparis) acik.set(anahtar, x);
  }
  const kuyruklar = new Map([...makineler.keys()].map((k) => [k, []]));
  const hedefler = new Map();

  for (const m of makineler.values()) {
    const onerilen = durum.oneri?.tur === "bakim" && durum.oneri.makine === m.id;
    const durus = onerilen ? null : durum.duruslar.find((d) => d.makine === m.id && icindeMi(d));
    const is = isler.find((x) => x.makine === m.id && icindeMi(x));
    const sirada = isler.filter((x) => x.makine === m.id && x.bit > zaman + AN)
      .reduce((a, b) => (!a || b.bas < a.bas ? b : a), null);
    const risk = sirada?.risk ?? 0;
    let sinif = "", isik = "", soz = "Sırada iş yok";
    if (durus?.bakim) {
      [sinif, isik] = ["bakim", "sari"];
      soz = `Bakımda, bitiş ${saat(durus.bit)}`;
    } else if (durus) {
      [sinif, isik, soz] = ["bozuk", "kirmizi", `Bozuk, tamir ${saat(durus.bit)}`];
    } else if (is) {
      isik = "yesil";
      soz = `Bitiş ${saat(is.bit)}`;
    } else if (sirada) {
      soz = "İş bekliyor";
    }
    if (!durus && risk >= 0.05) {
      isik = "sari";
      soz = `Bozulabilir (%${Math.round(risk * 100)})`;
      if (onerilen) sinif = "bakim";
    }
    m.is = durus ? null : is;
    m.bozuk = Boolean(durus && !durus.bakim);
    const yeniBozuldu = m.bozuk && zaman - durus.bas < 1 - AN;
    if (tasinacak.some((t) => t.yeni === m.id)) sinif += " hedef";
    const turNo = tur?.no === 2 ? tur.makineler.indexOf(m.id) + 1 : 0;
    if (turNo) m.dugme.dataset.no = turNo;
    else delete m.dugme.dataset.no;
    m.dugme.className = `makine ${sinif}${turNo ? " yol" : ""}`;
    m.dugme.disabled = Boolean(durus?.bakim || yeniBozuldu || durum.oneri || durum.bitti);
    m.dugme.setAttribute("aria-label", `${m.ad}, ${soz}: ${m.bozuk ? "tamiri uzatmak" : "bozmak"} için tıkla`);
    m.isik.className = `isik ${isik}`;
    m.soz.textContent = soz;
    m.dolum.style.transform = "scaleX(0)";
  }

  for (const [anahtar, x] of acik) {
    const m = makineler.get(x.makine);
    if (m.is === x) {
      const [sol, ust, en, boy] = yer(m.hazne);
      hedefler.set(anahtar, [sol + en / 2 - KUTU_EN / 2, ust + boy / 2 - 15]);
    } else kuyruklar.get(x.makine).push([anahtar, x]);
  }
  for (const [kimlik, sira] of kuyruklar) {
    const m = makineler.get(kimlik);
    const [sol, ust, en] = yer(m.kuyruk);
    // Sıradaki ilk iş adıyla, arkasındakiler yalnızca numarasıyla görünür. Anlatılan iş öne çıkar.
    const one = (a) => (a[0] === sahne?.is?.anahtar || a[1].siparis === yeniSiparis ? 0 : 1);
    sira.sort((a, b) => one(a) - one(b) || a[1].bas - b[1].bas);
    const yerler = [[6, 5]];
    for (let satir = 0; satir < satirSayisi; satir++) {
      for (let x = satir ? 6 : KUTU_EN + 12; x + MINI_EN <= en - 4; x += MINI_EN + 5) yerler.push([x, 5 + satir * 30]);
    }
    const sigan = sira.length > yerler.length ? yerler.length - 1 : sira.length;
    sira.forEach(([anahtar], i) => {
      const [x, y] = yerler[Math.min(i, sigan)] ?? yerler.at(-1);
      hedefler.set(anahtar, [sol + x, ust + y, i >= sigan, i > 0]);
    });
    m.fazla.textContent = sira.length > sigan ? `+${sira.length - sigan}` : "";
  }

  const bitenler = durum.siparisler.filter((s) => bitisi(s.id) <= zaman + AN).length;
  const [rs, ru, re, rb] = yer($("raf"));
  for (const [anahtar, el] of kutular) {
    if (hedefler.has(anahtar)) continue;
    // Birleşen parça ana kutunun yanına, biten sipariş rafa gider.
    const ana = hedefler.get(`${anahtar.split("/")[0]}/0`);
    hedefler.set(anahtar, ana ? [ana[0], ana[1], true] : [rs + re / 2 - KUTU_EN / 2, ru + rb / 2 - 12, true]);
  }
  if (tur?.durak) {
    const [sol, ust, en, boy] = yer(tur.durak === "raf" ? $("raf") : makineler.get(tur.durak).hazne);
    hedefler.set(tur.anahtar, [sol + en / 2 - KUTU_EN / 2, ust + boy / 2 - 15]);
  }
  for (const [anahtar, [x, y, gizli, mini]] of hedefler) {
    let el = kutular.get(anahtar);
    if (!el) {
      const s = siparisler.get(anahtar.split("/")[0]);
      el = document.createElement("span");
      el.innerHTML = `${resim(s.urun)}<span>${temiz(kisaAd(s.urun))}</span> <b>${temiz(siparisNo(s.id))}</b>`;
      el.style.setProperty("--renk", renk(s.urun));
      kutular.set(anahtar, el);
      $("saha").append(el);
    }
    const kimlik = anahtar.split("/")[0];
    el.className = [
      "kutu",
      gizli && "gizli",
      mini && "mini",
      !durum.oneri && durum.gecikme[kimlik] && "gec",
      siparisler.get(kimlik).oncelik === 3 && "acil",
      (parlayan.has(anahtar) || kimlik === yeniSiparis) && "tasinacak",
      tasinan.has(anahtar) && "tasindi",
      ((tur?.no < 3 && tur.anahtar === anahtar) || odak.has(anahtar)) && "izlenen",
    ].filter(Boolean).join(" ");
    el.style.transform = `translate(${x}px, ${y}px)`;
    el.style.opacity = gizli ? 0 : 1;
  }
  $("raf").querySelector("b").textContent = bitenler;
  $("raf").querySelector("span").textContent = `/ ${durum.siparisler.length} sipariş`;

  oklariCiz(tasinacak, yer);

  const gec = Object.keys(durum.gecikme).length;
  if (durum.oneri) {
    $("skor").innerHTML = odak.size ? `<b>${olayAdi(durum.oneri)}.</b> Sağdaki açıklamayı izle.` : tasinacak.length
      ? "<b>Kararın bekleniyor.</b> Sarı oklar önerilen değişikliği gösteriyor."
      : "<b>Kararın bekleniyor.</b> Hiçbir iş makine değiştirmiyor, sıra değişiyor.";
    return;
  }
  $("skor").innerHTML = gec
    ? `<b class="kotu">${gec} sipariş</b> ${durum.bitti ? "geç kaldı" : "geç kalacak"}, ${durum.siparisler.length - gec} tanesi zamanında`
    : `<b class="iyi">${durum.bitti ? "Bütün siparişler zamanında bitti" : "Bütün siparişler yetişecek"}</b>`;
}

const olayAdi = (o) => {
  const ad = temiz(o.makine ? makineler.get(o.makine).ad : siparisAdi(o.siparis));
  return { ariza: `${ad} bozuldu`, uzama: `${ad} tamiri uzadı`, bakim: `${ad} bozulabilir`, siparis: `Acil sipariş geldi: ${ad}` }[o.tur];
};

// Aynı iki makine arasındaki taşımalar tek okta toplanır.
function yolaGore(tasinacak) {
  const gruplar = new Map();
  for (const t of tasinacak) {
    const anahtar = `${t.eski}>${t.yeni}`;
    gruplar.set(anahtar, [...(gruplar.get(anahtar) ?? []), t]);
  }
  const duran = durum.oneri?.makine; // önce olayın olduğu makineden çıkanlar
  return [...gruplar.values()].sort(
    (a, b) => (b[0].eski === duran) - (a[0].eski === duran) || b.length - a.length,
  );
}

// Eğrinin başa yakın noktası: ters yöndeki okların yazıları üst üste binmez.
const egride = (a, b, c, d, t = 0.3) =>
  (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * c + t ** 3 * d;

function oklariCiz(tasinacak, yer) {
  const cizim = yolaGore(tasinacak).map((grup, i) => {
    const [ax, ay, aw, ah] = yer(makineler.get(grup[0].eski).dugme);
    const [bx, by, bw, bh] = yer(makineler.get(grup[0].yeni).dugme);
    const pay = i * 9;
    let yol, ox, oy;
    if (Math.abs(ax - bx) < 10) {
      const x = ax + aw - 6, y1 = ay + ah / 2 + pay, y2 = by + bh / 2 + pay;
      yol = `M${x} ${y1} C${x + 34} ${y1} ${x + 34} ${y2} ${x + 8} ${y2}`;
      [ox, oy] = [egride(x, x + 34, x + 34, x + 8), egride(y1, y1, y2, y2)];
    } else {
      const saga = bx > ax, x1 = saga ? ax + aw : ax, x2 = saga ? bx - 8 : bx + bw + 8;
      const y1 = ay + ah / 2 + pay, y2 = by + bh / 2 + pay;
      yol = `M${x1} ${y1} C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}`;
      const orta = (x1 + x2) / 2;
      [ox, oy] = [egride(x1, orta, orta, x2), egride(y1, y1, y2, y2)];
    }
    return [`<path class="ok" d="${yol}" marker-end="url(#uc)"/>`, `<rect x="${ox - 22}" y="${oy - 12}" width="44" height="24" rx="5"/><text x="${ox}" y="${oy + 5}">${grup.length} iş</text>`];
  });
  document.querySelector(".oklar").innerHTML = `<defs><marker id="uc" viewBox="0 0 10 10" refX="6" refY="5"
    markerWidth="16" markerHeight="16" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="#ffc21a"/></marker></defs>${cizim.map(([ok]) => ok).join("")}${cizim.map(([, yazi]) => yazi).join("")}`;
}

const bitisi = (id) => durum.isler.reduce((a, x) => (x.siparis === id ? Math.max(a, x.bit) : a), 0);

// --- yan panel ---
function paneliCiz() {
  const p = $("panel");
  p.className = "panel";
  if (tur) return turuCiz(p);
  if (durum.oneri) return kararCiz(p, durum.oneri);
  if (durum.bitti) return sonucCiz(p);
  if (degisim) return degisimiCiz(p);
  if (zaman > 0 || oynuyor) {
    p.innerHTML = `<h2>Şimdi bir sorun çıkar</h2>
      <p>Ajanlar yeni bir plan bulacak. Bir sipariş gecikecekse son kararı sen vereceksin.</p>${OLAY_DUGMELERI}`;
    return;
  }
  p.innerHTML = `<h2>Bir makine bozulursa siparişler yetişir mi?</h2>
    <p>Günü başlat, bir makineyi boz ve ajanların nasıl toparladığını gör.</p>
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="basla">Günü başlat</button>
    <button class="baglanti" type="button" data-is="tanit">Nasıl çalışır?</button></div>`;
}

const OLAY_DUGMELERI = `<div class="olaylar">
  <button class="dugme" type="button" data-is="boz"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 3L5 14h6l-1 7 8-11h-6z"/></svg>Bir makineyi boz</button>
  <button class="dugme" type="button" data-is="siparis"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8l8-4 8 4v9l-8 4-8-4zM4 8l8 4 8-4M12 12v9"/></svg>Acil sipariş gelsin</button></div>
  <p class="not">Bozuk bir makineye tıklarsan tamiri de uzatabilirsin.</p>`;

const cubuklar = (liste) => {
  const enCok = Math.max(1, ...liste.map((x) => x.puan));
  return `<div class="kiyas">${liste.map((x) => `<div class="${x.iyi ? "iyi" : ""}"><span>${temiz(x.ad)}</span>
    <b>${Math.round(x.puan)}</b><span class="cubuk" style="--en:${(x.puan / enCok) * 100}%"></span></div>`).join("")}</div>`;
};
const PUAN_NOTU = '<p class="not">Gecikme puanı: her siparişin geciken dakikası, önemli siparişte 2, acil siparişte 3 ile çarpılıp toplanır. Düşük olan iyi.</p>';
const PLAN_ADLARI = {
  "Takas": "Takaslarla en iyi plan",
  "Teklifler": "İşleri paylaştır",
  "Teklifler ve öne alma": "Paylaştır, bazılarını öne al",
  "Tamiri bekle": "Bir şey yapma, tamiri bekle",
  "Sona ekle": "Sıranın sonuna koy",
  "Bakımsız devam": "Bakım yapmadan devam et",
};

// --- arızanın iş iş anlatımı ---
const EN_COK_ORNEK = 3;

function sahneleriKur(o) {
  if (o.tur === "siparis") {
    const odak = [...parcalar()].filter(([, x]) => x.siparis === o.siparis).map(([anahtar]) => anahtar);
    const digerleri = o.gecikecek.filter((g) => g.siparis !== o.siparis);
    return [
      { tur: "geldi", odak, oklar: [] },
      ...(digerleri.length ? [{
        tur: "yer", oklar: [], digerleri,
        odak: [...parcalar(o.once)].filter(([, x]) => digerleri.some((g) => g.siparis === x.siparis)).map(([anahtar]) => anahtar),
      }] : []),
      { tur: "karar" },
    ];
  }
  const hepsi = [...parcalar(o.once)].filter(([, x]) => x.makine === o.makine);
  const gidenler = tasinanlar(o.once, durum.isler).filter((t) => t.eski === o.makine);
  const giden = new Set(gidenler.map((t) => t.anahtar));
  const kalanlar = hepsi.filter(([anahtar]) => !giden.has(anahtar));

  const ornekler = gidenler.map((t) => {
    const { adim, islem } = hepsi.find(([anahtar]) => anahtar === t.anahtar)[1];
    const bul = (isler) => isler.find((x) => x.siparis === t.siparis && x.adim === adim);
    return {
      ...t, islem,
      bekler: { bitis: bul(o.bekleme.isler)?.bit, gec: o.bekleme.gecikme[t.siparis] ?? 0 },
      gider: { bitis: bul(durum.isler)?.bit, gec: durum.gecikme[t.siparis] ?? 0 },
    };
  }).sort((a, b) => (b.bekler.gec - b.gider.gec) - (a.bekler.gec - a.gider.gec));

  return [
    { tur: "olay", odak: hepsi.map(([anahtar]) => anahtar), oklar: [], isler: hepsi.map(([, x]) => x.siparis),
      gelecek: o.once.filter((x) => x.makine === o.makine && x.bas > zaman).length - hepsi.filter(([, x]) => x.bas > zaman).length,
      yedek: fabrika.makineler.some((m) => m.id !== o.makine && m.islemler.some((i) => makineler.get(o.makine).islemler.includes(i))) },
    ...ornekler.slice(0, EN_COK_ORNEK).map((is, i) => ({
      tur: "is", odak: [is.anahtar], oklar: [is], is, sira: i + 1, toplam: ornekler.length,
    })),
    ...(kalanlar.length ? [{
      tur: "kalan", odak: kalanlar.map(([anahtar]) => anahtar), oklar: [],
      isler: kalanlar.map(([, x]) => x.siparis), islemler: [...new Set(kalanlar.map(([, x]) => x.islem))], hicbiri: !gidenler.length,
    }] : []),
    { tur: "karar" },
  ];
}

const adListesi = (idler) => {
  const adlar = idler.slice(0, 4).map((id) => temiz(siparisAdi(id)));
  return adlar.join(", ") + (idler.length > 4 ? ` ve ${idler.length - 4} iş daha` : "");
};
const gecSozu = (gec) => (gec ? `Sipariş ${dakika(gec)} geç kalır` : "Sipariş zamanında yetişir");
const secenek = (baslik, satirlar, iyi, cizim = "") => `<div class="secenek${iyi ? " iyi" : ""}"><b>${baslik}</b>${satirlar.map((x) => `<span>${x}</span>`).join("")}${cizim}</div>`;

function sahneyiCiz(p, o, sahne) {
  const ad = temiz(o.makineAdi);
  let baslik, govde;
  if (sahne.tur === "geldi") {
    const s = siparisler.get(o.siparis);
    const son = (isler) => Math.max(...isler.filter((x) => x.siparis === s.id).map((x) => x.bit));
    baslik = "Acil bir sipariş geldi";
    govde = `<p>Müşteri <b>${temiz(siparisAdi(s.id))}</b> için en geç <b>${saat(s.teslim)}</b> diyor. Makinelerin sırası ise dolu. İki yol var:</p>
      ${secenek("Sıranın sonuna girer", [`Bitişi ${saat(son(o.bekleme.isler))}`, gecSozu(o.bekleme.gecikme[s.id])])}
      ${secenek("Ajanlar ona yer açar", [`Bitişi ${saat(son(durum.isler))}`, gecSozu(durum.gecikme[s.id])], true)}`;
  } else if (sahne.tur === "yer") {
    baslik = "Yer açınca kim bekliyor?";
    govde = `<p>Araya giren sipariş yüzünden şunlar biraz daha geç bitecek:</p>
      <ul class="gecikenler">${sahne.digerleri.slice(0, 6).map((g) => `<li><span>${temiz(siparisAdi(g.siparis))}</span><span>${dakika(g.dakika)}</span></li>`).join("")}</ul>
      ${sahne.digerleri.length > 6 ? `<p class="not">ve ${sahne.digerleri.length - 6} sipariş daha</p>` : ""}`;
  } else if (sahne.tur === "olay") {
    const yarim = durum.yarim.find((x) => x.makine === o.makine && Math.abs(x.bit - zaman) < 0.001);
    baslik = olayAdi(o);
    govde = `<p>Tamiri ${o.tur === "uzama" ? "beklenenden uzun: daha" : ""} <b>${dakika(o.sure)}</b> sürecek, saat ${saat(o.bitis)} gibi yeniden çalışacak.</p>
      ${sahne.isler.length ? `<p>Parlayan <b>${sahne.isler.length} iş</b> bu makinede yapılacaktı, şimdi ortada kaldı: ${adListesi(sahne.isler)}.</p>` : ""}
      ${sahne.gelecek ? `<p>Bugün buraya <b>${sahne.gelecek} iş</b> daha gelecek.${sahne.yedek ? "" : " Bu işi yapabilen başka makine yok, o yüzden ajanlar yalnızca sırayı değiştirebilir."}</p>` : ""}
      ${yarim ? `<p>${temiz(siparisAdi(yarim.siparis))} o sırada makinedeydi. Yarım kaldığı için baştan yapılacak.</p>` : ""}`;
  } else if (sahne.tur === "is") {
    const { is } = sahne, hedef = temiz(makineler.get(is.yeni).ad), islem = temiz(is.islem);
    const kazanc = is.bekler.gec - is.gider.gec;
    const neden = kazanc >= 1 ? `Bu yüzden ajanlar onu <b>${hedef}</b> makinesine veriyor.`
      : "Bu siparişe faydası yok, ama böylece başka siparişler daha az gecikiyor.";
    baslik = `${temiz(siparisAdi(is.siparis))} ne olacak?`;
    govde = `<p>Sıradaki adımı <b>${islem}</b>. İki yol var:</p>
      ${secenek(`${ad} tamir olana kadar bekler`, [`${buyuk(islem)} bitişi ${saat(is.bekler.bitis)}`, gecSozu(is.bekler.gec)])}
      ${secenek(`${hedef} makinesine geçer`, [`${buyuk(islem)} bitişi ${saat(is.gider.bitis)}`, gecSozu(is.gider.gec)], true)}
      <p>${neden}</p>
      ${sahne.toplam > EN_COK_ORNEK && sahne.sira === EN_COK_ORNEK ? `<p class="not">Aynı şekilde ${sahne.toplam - EN_COK_ORNEK} iş daha taşınıyor.</p>` : ""}`;
  } else {
    const baska = fabrika.makineler.filter((m) => m.id !== o.makine && sahne.islemler.some((i) => m.islemler.includes(i)));
    baslik = sahne.hicbiri ? "İşler tamiri bekleyecek" : `Kalan ${sahne.isler.length} iş neden bekliyor?`;
    govde = `<p>${adListesi(sahne.isler)}, ${ad} tamir olana kadar bekleyecek.</p>
      <p>${baska.length
        ? `${baska.map((m) => temiz(m.ad)).join(" ve ")} de bu işi yapabiliyor ama ${baska.length > 1 ? "onların" : "onun"} da kendi sırası var. Ajanların denediği dağılımlar içinde gecikmesi en az olan bu.`
        : "Çünkü bu işi yapabilen başka makine yok."}</p>`;
  }
  const son = anlatim.sahneler.length;
  p.innerHTML = `<p class="sayac">${anlatim.no + 1} / ${son}</p><h2>${baslik}</h2><div class="anlati">${govde}</div>
    <div class="eylem"><button class="dugme ana" type="button" data-is="sonraki">${anlatim.no + 2 === son ? "Karara geç" : "Devam"}</button>
    ${anlatim.no + 2 < son ? '<button class="baglanti" type="button" data-is="karara">Doğrudan karara geç</button>' : ""}</div>`;
}

const toplamGec = (gecikme) => Object.values(gecikme).reduce((a, b) => a + b, 0);
const gecOzeti = (gecikme) => {
  const dk = Object.values(gecikme);
  return dk.length ? [`Toplam gecikme <b>${dakika(toplamGec(gecikme))}</b>`, `${dk.length} sipariş geç kalır, en geci ${dakika(Math.max(...dk))}`] : ["Hiçbir sipariş geç kalmaz"];
};

function kararCiz(p, o) {
  p.classList.add("karar");
  const sahne = anlatim?.sahneler[anlatim.no];
  if (sahne && sahne.tur !== "karar") return sahneyiCiz(p, o, sahne);

  const bakim = o.tur === "bakim", yeni = o.tur === "siparis";
  const hepsi = tasinanlar(o.once, durum.isler);
  const cikan = yolaGore(hepsi.filter((t) => t.eski === o.makine));
  const diger = hepsi.filter((t) => t.eski !== o.makine).length;
  const bekleyen = yeni ? 0 : [...parcalar(o.once).values()].filter((x) => x.makine === o.makine).length - cikan.flat().length;
  const plan = cikan.map((g) => `<b>${g.length} iş</b> ${temiz(makineler.get(g[0].yeni).ad)} makinesine geçer`);
  if (bekleyen) plan.push(`<b>${bekleyen} iş</b> ${bakim ? "bakımın" : "tamirin"} bitmesini bekler`);
  if (diger) plan.push(`Yer açmak için <b>${diger} iş</b> ${yeni ? "" : "daha "}makine değiştirir`);
  if (o.yeniSira) plan.push("Bazı siparişlerin sırası değişir");

  const hareketsiz = yeni ? "Sona ekle" : "Tamiri bekle";
  const sonPlan = !bakim && o.secenekler.at(-1).ad === o.baslik;
  const ayniPlan = !bakim && o.baslik === hareketsiz;
  const buPlan = gecOzeti(durum.gecikme);
  const hareketsizAd = yeni ? "Sıranın sonuna girerse" : "Her iş tamiri beklerse";
  let kutular;
  if (bakim) {
    kutular = secenek("Bakım yapmazsak", [`<b>%${Math.round(o.risk * 100)}</b> ihtimalle bozulur`, `Bozulursa tamiri ${dakika(makineler.get(o.makine).tamir)} sürer`])
      + secenek(`Şimdi ${dakika(o.sure)} bakım yaparsak`, buPlan, true);
  } else {
    // İki plan aynı saat ölçeğinde: olayın olduğu iş kolundaki makineler, şu andan sonrası.
    const ilgili = ilgiliMakineler(o);
    const planlar = [[o.bekleme.isler, o.bekleme.gecikme], [durum.isler, durum.gecikme]];
    const son = Math.max(...planlar.flatMap(([isler]) => isler.filter((x) => ilgili.includes(x.makine)).map((x) => x.bit)), zaman + 30);
    const ciz = ([isler, gecikme]) => miniCizelge(isler, gecikme, ilgili, son, o);
    kutular = (ayniPlan ? "" : secenek(hareketsizAd, gecOzeti(o.bekleme.gecikme), false, ciz(planlar[0])))
      + secenek(ayniPlan ? hareketsizAd : "Ajanların planıyla", buPlan, !ayniPlan, ciz(planlar[1]))
      + `<p class="not mini-not"><i class="ornek-gec"></i>Geç kalacak sipariş</p>`;
  }
  const sayi = (g) => Object.keys(g).length, enGec = (g) => Math.max(0, ...Object.values(g));
  let not = "";
  if (!bakim && !ayniPlan) {
    if (toplamGec(durum.gecikme) >= toplamGec(o.bekleme.gecikme)) {
      not = "Bu plan acil ve önemli siparişleri koruyor, karşılığında diğerleri biraz daha gecikiyor.";
    } else if (sayi(durum.gecikme) > sayi(o.bekleme.gecikme)) {
      not = "Daha çok sipariş gecikiyor ama her biri daha az. Toplam gecikme düşüyor.";
    } else if (enGec(durum.gecikme) > enGec(o.bekleme.gecikme) + 1) {
      not = "Bir sipariş daha çok gecikiyor ama toplam gecikme düşüyor.";
    }
  }
  const liste = o.secenekler.map((x) => ({ ad: PLAN_ADLARI[x.ad] ?? x.ad, puan: x.puan, iyi: x.ad === o.baslik }));

  p.innerHTML = `${anlatim ? `<p class="sayac">${anlatim.no + 1} / ${anlatim.sahneler.length}</p>` : ""}
    <h2>${bakim ? olayAdi(o) : "Bu planı uygulayalım mı?"}</h2>
    <div class="anlati">${kutular}${not ? `<p>${not}</p>` : ""}</div>
    <div class="eylem">
      <button class="dugme ana" type="button" data-is="onay">${bakim ? "Bakımı yap" : "Bu planı uygula"}</button>
      <button class="dugme" type="button" data-is="ret">${bakim ? "Bakım yapmadan devam et" : !sonPlan ? "Başka plan göster" : yeni ? "İstemiyorum, sona koy" : "İstemiyorum, tamiri bekle"}</button>
      ${anlatim ? '<button class="baglanti" type="button" data-is="basaDon">Baştan anlat</button>' : ""}
    </div>
    <details class="ayrintilar"><summary>Ayrıntılar</summary>
      <h3>Bu planda</h3><ul class="plan">${plan.map((x) => `<li>${x}</li>`).join("")}</ul>
      ${liste.length > 1 ? `<h3>Denenen planlar</h3>${cubuklar(liste)}${PUAN_NOTU}` : ""}
      <h3>Bu olay yüzünden gecikecekler</h3><ul class="gecikenler">${o.gecikecek
        .map((g) => `<li><span>${temiz(siparisAdi(g.siparis))}${g.oncelik === 3 ? ", acil" : ""}</span><span>${dakika(g.dakika)}</span></li>`).join("")}</ul></details>`;
}

const EN_COK_SATIR = 4;

function ilgiliMakineler(o) {
  const isler = o.makine ? makineler.get(o.makine).islemler : siparisler.get(o.siparis).adimlar;
  const secilen = fabrika.makineler.filter((m) => m.islemler.some((i) => isler.includes(i))).map((m) => m.id);
  const kullanilan = new Set(durum.isler.filter((x) => (o.makine ? x.bit > zaman : x.siparis === o.siparis)).map((x) => x.makine));
  const sirasi = (id) => fabrika.makineler.findIndex((m) => m.id === id);
  // Önce olayın kendisi, sonra planda kullanılanlar.
  return secilen.sort((a, b) => (b === o.makine) - (a === o.makine) || kullanilan.has(b) - kullanilan.has(a))
    .slice(0, EN_COK_SATIR).sort((a, b) => sirasi(a) - sirasi(b));
}

function miniCizelge(isler, gecikme, ilgili, son, o) {
  const yuzde = (dk) => (Math.max(0, dk - zaman) / (son - zaman)) * 100;
  const blok = (x, sinif, yazi, stil = "") => `<i class="${sinif}" style="left:${yuzde(x.bas)}%;width:${Math.max(0.8, yuzde(x.bit) - yuzde(x.bas))}%;${stil}">${x.bit - Math.max(zaman, x.bas) > (son - zaman) / 16 ? yazi : ""}</i>`;
  const satirlar = ilgili.map((m) => {
    const benim = (liste) => liste.filter((x) => x.makine === m && x.bit > zaman + AN);
    return `<div><span>${temiz(makineler.get(m).ad)}</span><div class="ray">${[
      ...benim(isler).map((x) => blok(x, `${gecikme[x.siparis] ? "gec" : ""}${x.siparis === o.siparis ? " yeni" : ""}`, siparisNo(x.siparis), `--renk:${renk(siparisler.get(x.siparis).urun)}`)),
      ...benim(durum.duruslar).map((x) => blok(x, x.bakim ? "bakimda" : "tamir", x.bakim ? "" : "Tamir")),
    ].join("")}</div></div>`;
  }).join("");
  return `<div class="mini-cizelge" aria-hidden="true">${satirlar}<div class="olcek"><b>${saat(zaman)}</b><b>${saat(son)}</b></div></div>`;
}

const kararAdi = (k) => {
  const ad = temiz(k.tur === "siparis" ? siparisAdi(k.hedef) : makineler.get(k.hedef).ad);
  return { ariza: `${ad} bozuldu`, uzama: `${ad} tamiri uzadı`, bakim: `${ad} bakıma girdi`, siparis: `Acil ${ad} geldi` }[k.tur];
};

function degisimiCiz(p) {
  const { kararlar, tasinan } = degisim;
  const sorulmadi = kararlar.every((k) => !k.soruldu);
  const goster = tasinan.slice(0, 5);
  p.innerHTML = `<h2>${kararAdi(kararlar.at(-1))}</h2>
    <p>${tasinan.length ? "Bu yüzden şu işler makine değiştirdi:" : "Hiçbir iş makine değiştirmedi, gerekenler sırasını bekliyor."}</p>
    <ul class="degisen">${goster.map((t) => `<li><b>${temiz(siparisAdi(t.siparis))}</b>
      <span>${temiz(makineler.get(t.eski).ad)} → ${temiz(makineler.get(t.yeni).ad)}</span></li>`).join("")}</ul>
    ${tasinan.length > goster.length ? `<p class="not">ve ${tasinan.length - goster.length} iş daha</p>` : ""}
    ${sorulmadi ? "<p>Hiçbir sipariş daha geç kalmadığı için ajanlar planı sana sormadan uyguladı.</p>" : ""}
    ${sorulmadi && !oynuyor && !durum.bitti ? '<div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="basla">Tamam, devam et</button></div>'
      : OLAY_DUGMELERI}`;
}

// --- gün sonu özeti ---
function sonucCiz(p) {
  const toplam = durum.siparisler.length, sayi = (g) => Object.keys(g).length;
  const biz = toplamGec(durum.gecikme), ajansiz = toplamGec(durum.tepkisiz.gecikme);
  const fark = durum.tepkisiz.puan - durum.puan;
  const sure = (dk) => (dk > 0.5 ? dakika(dk) : "0 dk");
  const satir = (k) => {
    let soz = "Bozulmadan önce önlem alındı.";
    if (k.beklemeGecikme !== null) {
      const kazanc = k.beklemeGecikme - k.gecikme;
      soz = kazanc > 0.5 ? `<b>${dakika(kazanc)}</b> kazandırdı: gecikme ${sure(k.beklemeGecikme)} yerine ${sure(k.gecikme)}.`
        : k.beklemePuani - k.puan > 0.5 ? "Toplam gecikme azalmadı ama acil ve önemli siparişler korundu."
        : k.soruldu ? "Beklemekten daha iyi bir yol yoktu." : "Kimseyi geciktirmeden çözüldü.";
    }
    return `<li class="${k.tur}"><time>${saat(k.zaman)}</time><div><b>${kararAdi(k)}</b><span>${soz}</span></div></li>`;
  };
  p.innerHTML = `<h2>${sayi(durum.gecikme) ? `${toplam} siparişten ${toplam - sayi(durum.gecikme)} tanesi yetişti` : "Bütün siparişler yetişti"}</h2>
    ${durum.kararlar.length ? `<table class="ozet"><thead><tr><td></td><th scope="col">Ajanlarla</th><th scope="col">Ajansız</th></tr></thead>
      <tbody><tr><th scope="row">Toplam gecikme</th><td class="${biz < ajansiz ? "iyi" : ""}">${sure(biz)}</td><td>${sure(ajansiz)}</td></tr>
      <tr><th scope="row">Geç kalan</th><td class="${sayi(durum.gecikme) < sayi(durum.tepkisiz.gecikme) ? "iyi" : ""}">${sayi(durum.gecikme)}</td><td>${sayi(durum.tepkisiz.gecikme)}</td></tr></tbody></table>
      ${fark > 0.5 ? "" : "<p>Bugün ajanlar fark yaratmadı.</p>"}
      <h3>Verilen kararlar</h3><ol class="karar-listesi">${durum.kararlar.map(satir).join("")}</ol>
      <p class="not">Kazançlar, karar anındaki tahminlerdir. Sonraki olaylar yüzünden toplamları tabloyu tutmayabilir.</p>`
    : "<p>Bugün hiçbir sorun çıkmadı. Yeni günde bir makineyi bozmayı dene.</p>"}
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="bastan">Yeni gün</button></div>
    ${durum.kararlar.length ? `<details class="ayrintilar"><summary>Ayrıntılar</summary>
      ${cubuklar([{ ad: "Ajanlarla", puan: durum.puan, iyi: true }, { ad: "Ajanlar olmasaydı", puan: durum.tepkisiz.puan }])}${PUAN_NOTU}</details>` : ""}`;
}

// --- günün şeridi: ne zaman ne oldu ---
function seridiCiz() {
  const son = Math.max(...durum.isler.map((x) => x.bit));
  const yuzde = (dk) => Math.min(100, (dk / son) * 100);
  const adim = son > 600 ? 120 : 60, ilk = (adim - (fabrika.acilis % adim)) % adim;
  const saatler = Array.from({ length: Math.max(0, Math.ceil((son - ilk) / adim)) }, (_, i) => ilk + i * adim);
  const olaylar = durum.kararlar.map((k) => ({ ...k, ad: kararAdi(k) }));
  if (durum.oneri) olaylar.push({ tur: durum.oneri.tur, zaman, ad: olayAdi(durum.oneri) });
  $("gun-seridi").innerHTML = `<div class="ray"><i class="gecen" style="width:${yuzde(zaman)}%"></i>
    ${saatler.map((dk) => `<span style="left:${yuzde(dk)}%">${saat(dk)}</span>`).join("")}
    ${olaylar.map((k) => `<b class="${k.tur}" style="left:${yuzde(k.zaman)}%" title="${saat(k.zaman)}, ${k.ad}"></b>`).join("")}</div>`;
  $("gun-seridi").dataset.son = son;
}

// --- ilk açılış tanıtımı ---
const TUR_ANAHTARI = "reflow-tanitim-goruldu";
let turSayaci = 0;

function turuBaslat() {
  const siparis = durum.siparisler[0].id;
  const yol = durum.isler.filter((x) => x.siparis === siparis).sort((a, b) => a.bas - b.bas);
  tur = { no: 1, siparis, anahtar: `${siparis}/0`, makineler: [...new Set(yol.map((x) => x.makine))], durak: null };
  turuGoster();
}

function turuGoster() {
  document.body.classList.add("turda");
  document.body.classList.toggle("tur-3", tur.no === 3);
  clearInterval(turSayaci);
  tur.durak = null;
  if (tur.no === 2) {
    const duraklar = [...tur.makineler, "raf"];
    let i = 0;
    tur.durak = duraklar[0];
    turSayaci = setInterval(() => {
      tur.durak = duraklar[++i % duraklar.length];
      sahayiCiz();
    }, 1500);
  }
  sahayiCiz();
  paneliCiz();
}

function turuBitir() {
  if (!tur) return;
  clearInterval(turSayaci);
  tur = null;
  document.body.classList.remove("turda", "tur-3");
  try { localStorage.setItem(TUR_ANAHTARI, "1"); } catch { /* kayıt kapalıysa tanıtım yine gösterilir */ }
}

function turuCiz(p) {
  const s = siparisler.get(tur.siparis), ad = temiz(siparisAdi(s.id));
  const metin = {
    1: ["Bu bir sipariş", `Parlayan kutu <b>${ad}</b>. Müşteri onu en geç saat ${saat(s.teslim)} için istiyor. Bugün böyle ${durum.siparisler.length} sipariş var.`],
    2: ["Makineden makineye ilerler", `${ad} sırayla <b>${tur.makineler.map((m) => temiz(makineler.get(m).ad)).join(", ")}</b> adımlarından geçer. Bitince Hazır bölümüne girer.`],
    3: ["Peki işler ters giderse?", "Bir makineyi bozacak veya araya acil sipariş sokacaksın. Ajanlar işleri yeniden dağıtan bir plan önerecek, uygulanıp uygulanmayacağına sen karar vereceksin."],
  }[tur.no];
  p.classList.add("karar");
  p.innerHTML = `<p class="sayac">Tanıtım ${tur.no} / 3</p><h2>${metin[0]}</h2><p>${metin[1]}</p>
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="${tur.no < 3 ? "ileri" : "basla"}">${tur.no < 3 ? "İleri" : "Günü başlat"}</button>
    ${tur.no < 3 ? '<button class="baglanti" type="button" data-is="gec">Tanıtımı geç</button>' : ""}</div>`;
}

// --- ajan konuşmaları ---
function kim(ad) {
  if (makineler.has(ad)) return [makineler.get(ad).ad, "makine", "#d8e6e8"];
  if (siparisler.has(ad)) return [siparisAdi(ad), "siparis", renk(siparisler.get(ad).urun)];
  if (ad === "Bakım ajanı") return [ad, "bakim", "#ffe08a"];
  if (ad === "Kullanıcı") return ["Sen", "sen", "#fff0c2"];
  return [ad, "koordinator", "#bfe3d0"];
}

const gizlenir = (m) => m.ayrinti || m.metin.startsWith("Toplam gecikmeyi azaltmıyor");

function mesajlariCiz() {
  const secilen = durum.mesajlar.filter((m) => ayrinti || !gizlenir(m)).reverse();
  $("mesajlar").innerHTML = secilen.length
    ? secilen.map((m) => {
        const [ad, simge, fon] = kim(m.kimden);
        let metin = m.metin.replace(/\b[A-Z]\d{1,2}\b/g, (k) => makineler.get(k)?.ad ?? (siparisler.has(k) ? siparisAdi(k) : k))
          .replace("ağırlıklı gecikme", "gecikme puanı").replace("Takas:", "Takaslarla en iyi plan:").replace("Teklifler ve öne alma", "Paylaştır ve öne al").replace("Teklifler", "İşleri paylaştır").replace("Sona ekle", "Sıranın sonuna koy");
        if (m.tur === "ONAY") metin = "Plan uygun, uygulayın.";
        if (m.tur === "RED") metin = "Bu planı istemiyorum.";
        return `<li><span class="yuz" style="--fon:${fon}"><svg viewBox="0 0 24 24">${SIMGELER[simge]}</svg></span>
          <span><span class="kim">${temiz(ad)}, ${saat(m.zaman)}</span><br>${temiz(metin)}</span></li>`;
      }).join("")
    : '<li class="bos">Henüz sessizler. Bir makine bozulunca burada pazarlık ederler.</li>';
  const gizli = durum.mesajlar.filter(gizlenir).length;
  $("ayrinti").hidden = !gizli;
  $("ayrinti").textContent = ayrinti ? "Yalnızca önemlileri göster" : `Pazarlığın tamamını göster (${gizli} mesaj daha)`;
}

// --- siparişler ve gün planı ---
function siparisleriCiz() {
  const acik = [...parcalar().values()];
  $("siparisler").innerHTML = durum.siparisler.map((s) => {
    const bitis = bitisi(s.id), gec = durum.gecikme[s.id], bitti = bitis <= zaman + AN;
    const benim = acik.filter((x) => x.siparis === s.id);
    const soz = bitti ? (gec ? `${dakika(gec)} geç bitti` : `Bitti, ${saat(bitis)}`)
      : gec ? `${dakika(gec)} gecikecek` : `Yetişecek, ${saat(bitis)}`;
    const yol = s.adimlar.map((a, i) => {
      const suren = benim.find((x) => x.adim === i);
      const sonra = durum.isler.some((x) => x.siparis === s.id && x.adim === i && x.bit > zaman + AN);
      return `<span class="${suren && icindeMi(suren) ? "suruyor" : sonra ? "" : "tamam"}" title="${temiz(a)}"></span>`;
    }).join("");
    return `<article class="fis${gec ? " gec" : ""}${bitti ? " bitti" : ""}" style="--renk:${renk(s.urun)}">
      <div class="bas"><i>${resim(s.urun)}</i>${temiz(s.urun)} ${siparisNo(s.id)}${s.oncelik === 3 ? '<span class="acil">Acil</span>' : ""}</div>
      <div class="yol">${yol}</div>
      <div class="soz">${soz}</div><div class="soz" style="color:var(--soluk);font-weight:400">Teslim ${saat(s.teslim)}</div></article>`;
  }).join("");
}

function takvimiCiz() {
  const son = Math.max(...durum.isler.map((x) => x.bit), ...durum.duruslar.map((d) => d.bit));
  const yuzde = (dk) => (dk / son) * 100;
  const blok = (x, sinif, yazi, baslik, stil = "") =>
    `<span class="blok ${sinif}" title="${temiz(baslik)}, ${saat(x.bas)} - ${saat(x.bit)}" style="left:${yuzde(x.bas)}%;width:${yuzde(x.bit - x.bas)}%;${stil}">${x.bit - x.bas >= son / 34 ? yazi : ""}</span>`;
  const satirlar = fabrika.makineler.map((m) => {
    const benim = (liste) => liste.filter((x) => x.makine === m.id);
    return `<div class="satir"><b>${temiz(m.ad)}</b>${[
      ...benim(durum.isler).map((x) => blok(x, x.bas > zaman ? "plan" : "", siparisNo(x.siparis), `${siparisAdi(x.siparis)}, ${x.islem}`, `--renk:${renk(siparisler.get(x.siparis).urun)}`)),
      ...benim(durum.yarim).map((x) => blok(x, "yarim", siparisNo(x.siparis), `${siparisAdi(x.siparis)} yarım kaldı`)),
      ...benim(durum.duruslar).map((x) => blok(x, x.bakim ? "bakimda" : "tamir", x.bakim ? "Bakım" : "Tamir", x.bakim ? "Bakım" : "Tamir")),
    ].join("")}</div>`;
  }).join("");
  const adim = son > 420 ? 60 : 30;
  const saatler = Array.from({ length: Math.floor(son / adim) + 1 }, (_, i) => `<span style="left:${yuzde(i * adim)}%">${saat(i * adim)}</span>`).join("");
  $("takvim").innerHTML = `<p class="not" style="margin-bottom:12px">Sayılar sipariş numarası. Koyu kutular yapılan, soluk kutular planlanan işler. Dikey çizgi şu an.</p>
    <div class="cizelge"><div style="position:relative">${satirlar}<i class="simdi" style="bottom:0;left:${yuzde(Math.min(zaman, son))}%"></i></div><div class="saatler">${saatler}</div></div>`;
  $("takvim").dataset.son = son;
}

function kumandayiCiz() {
  $("oynat").textContent = durum?.bitti ? "Gün bitti" : oynuyor && !durum.oneri ? "Durdur" : zaman > 0 ? "Devam et" : "Başlat";
  $("oynat").disabled = !durum || Boolean(durum.oneri) || durum.bitti;
}

function hepsiniCiz() {
  // İşler ve duruşlar yalnızca bu anlarda değişir; arada yalnızca saat ve doluluk akar.
  const anlar = [...durum.isler, ...durum.duruslar].flatMap((x) => [x.bas, x.bit]).filter((a) => a > zaman + AN);
  // Yeni bozulan makinenin tamiri bir dakika sonra uzatılabilir.
  for (const x of durum.duruslar) if (icindeMi(x) && zaman - x.bas < 1) anlar.push(x.bas + 1 + AN);
  sonrakiDegisim = Math.min(...anlar, Infinity);
  $("saat").textContent = saat(zaman);
  kumandayiCiz();
  seridiCiz();
  sahayiCiz();
  doluluguCiz();
  paneliCiz();
  mesajlariCiz();
  altiCiz();
}
const altiCiz = () => ($("takvim").hidden ? siparisleriCiz() : takvimiCiz());

function doluluguCiz() {
  for (const m of makineler.values()) {
    if (m.is) m.dolum.style.transform = `scaleX(${Math.min(1, (zaman - m.is.bas) / (m.is.bit - m.is.bas))})`;
  }
  document.querySelector(".gun-seridi .gecen").style.width = `${Math.min(100, (zaman / $("gun-seridi").dataset.son) * 100)}%`;
  const cizgi = document.querySelector(".simdi");
  if (cizgi && !$("takvim").hidden) cizgi.style.left = `${(Math.min(zaman, +$("takvim").dataset.son) / $("takvim").dataset.son) * 100}%`;
}

// --- akış ---
async function kare(an) {
  const gecen = Math.min(0.25, (an - sonKare) / 1000);
  sonKare = an;
  if (oynuyor && !mesgul && !durum.oneri && an >= duraklama) {
    zaman = Math.min(zaman + gecen * hiz, durum.durak);
    $("saat").textContent = saat(zaman);
    if (zaman >= durum.durak - AN) yeniDurum(await sor("ilerle", { zaman: durum.durak }));
    else if (zaman >= sonrakiDegisim - AN) hepsiniCiz();
    else doluluguCiz();
  }
  requestAnimationFrame(kare);
}

function oynat(deger) {
  if (deger && tur) {
    turuBitir();
    sahayiCiz();
  }
  oynuyor = deger;
  kumandayiCiz();
  if (!durum.oneri) paneliCiz();
}

// --- kullanıcının çıkardığı olaylar ---
let devamEdecek = false;

function pencereAc(kimlik) {
  devamEdecek = oynuyor || zaman === 0;
  oynat(false);
  $(kimlik).returnValue = "";
  $(kimlik).showModal();
}

function pencereKapaninca(kimlik, govde, yol) {
  $(kimlik).addEventListener("close", async () => {
    if ($(kimlik).returnValue === "tamam") {
      const gelen = await sor(yol, { ...govde(new FormData($(kimlik).querySelector("form"))), zaman });
      yeniDurum(gelen);
      // Ajanlar sormadan çözdüyse gün, kullanıcı açıklamayı okuyana kadar durur.
      if (gelen && !durum.oneri) return;
    }
    if (devamEdecek && !durum.bitti) oynat(true);
  });
}

function bozmayiSor(kimlik) {
  const saglam = fabrika.makineler.filter((m) => !durum.duruslar.some((d) => d.makine === m.id && icindeMi(d)));
  if (!saglam.length) return;
  // Seçilmediyse, yedeği olan makinelerden en çok işi bekleteni: dağıtım en iyi orada görülür.
  const yedekli = (m) => fabrika.makineler.some((x) => x !== m && x.islemler.some((i) => m.islemler.includes(i)));
  const isi = (m) => durum.isler.filter((x) => x.makine === m.id && x.bit > zaman).length + (yedekli(m) ? 1000 : 0);
  const secili = kimlik ?? saglam.reduce((a, b) => (isi(b) > isi(a) ? b : a)).id;
  $("boz-makine").innerHTML = saglam.map((m) => `<option value="${temiz(m.id)}" ${m.id === secili ? "selected" : ""}>${temiz(m.ad)}</option>`).join("");
  const anlat = () => {
    const n = durum.isler.filter((x) => x.makine === $("boz-makine").value && x.bit > zaman).length;
    $("boz-durum").textContent = n ? `Bugün bu makinede ${n} iş daha yapılacak.` : "Bugün bu makinede yapılacak iş kalmadı.";
  };
  $("boz-makine").onchange = anlat;
  anlat();
  pencereAc("boz");
}
pencereKapaninca("boz", (form) => ({ makine: form.get("makine"), sure: +form.get("sure") }), "boz");

let uzayan = null;
function uzatmayiSor(m) {
  uzayan = m.id;
  $("uzat-durum").textContent = `${m.ad} tamirde, ${makineler.get(m.id).soz.textContent.replace("Bozuk, tamir ", "bitişi ")}. Usta "daha uzun sürecek" derse ajanlar yeniden plan yapar.`;
  pencereAc("uzat");
}
pencereKapaninca("uzat", (form) => ({ makine: uzayan, sure: +form.get("sure") }), "uzat");

function siparisiSor() {
  $("siparis-urun").innerHTML = fabrika.urunler.map((u) => `<option>${temiz(u)}</option>`).join("");
  const sureler = () => {
    const tek = fabrika.sureler[$("siparis-urun").value];
    const yuvarla = (dk) => Math.ceil((fabrika.acilis + zaman + dk) / 5) * 5 - fabrika.acilis - zaman;
    $("siparis-sure").innerHTML = `<legend>En geç ne zaman?</legend>${[[1.3, "Çok sıkışık"], [2, "Sıkışık"], [3.5, "Rahat"]].map(([kat, ad], i) =>
      `<label><input type="radio" name="sure" value="${yuvarla(tek * kat)}" ${i === 1 ? "checked" : ""}><span>${saat(zaman + yuvarla(tek * kat))}<small>${ad}</small></span></label>`).join("")}`;
  };
  $("siparis-urun").onchange = sureler;
  sureler();
  pencereAc("siparis-gelsin");
}
pencereKapaninca("siparis-gelsin", (form) => ({ urun: form.get("urun"), sure: +form.get("sure") }), "siparis");

async function karar(onay) {
  yeniDurum(await sor("karar", { onay }));
  if (!durum.oneri && !durum.bitti) oynat(true);
}

function sahneyeGit(no) {
  anlatim.no = no;
  sahayiCiz();
  paneliCiz();
}

$("panel").addEventListener("click", (e) => {
  const is = e.target.closest("[data-is]")?.dataset.is;
  if (!is || mesgul) return;
  ({
    basla: () => oynat(true), boz: () => bozmayiSor(), siparis: siparisiSor, onay: () => karar(true), ret: () => karar(false), bastan: yeniGun, tanit: turuBaslat,
    sonraki: () => sahneyeGit(anlatim.no + 1),
    karara: () => sahneyeGit(anlatim.sahneler.length - 1),
    basaDon: () => sahneyeGit(0),
    ileri: () => { tur.no += 1; turuGoster(); },
    gec: () => { turuBitir(); hepsiniCiz(); },
  })[is]();
});
$("oynat").addEventListener("click", () => oynat(!oynuyor));
$("bastan").addEventListener("click", yeniGun);
$("fabrika").addEventListener("change", yeniGun);
$("ayrinti").addEventListener("click", () => { ayrinti = !ayrinti; mesajlariCiz(); });
document.querySelector(".hiz").addEventListener("click", (e) => {
  if (!e.target.dataset.hiz) return;
  hiz = +e.target.dataset.hiz;
  for (const d of document.querySelectorAll(".hiz button")) d.setAttribute("aria-pressed", d === e.target);
});
for (const [sekme, diger] of [["siparis", "takvim"], ["takvim", "siparis"]]) {
  $(`s-${sekme}`).addEventListener("click", () => {
    $(`s-${sekme}`).setAttribute("aria-selected", true);
    $(`s-${diger}`).setAttribute("aria-selected", false);
    $("siparisler").hidden = sekme !== "siparis";
    $("takvim").hidden = sekme !== "takvim";
    altiCiz();
  });
}
new ResizeObserver(() => durum && sahayiCiz()).observe($("saha"));

function fabrikalariCiz(secili) {
  const grup = (ad, liste) => (liste.length ? `<optgroup label="${ad}">${liste.map((f) => `<option value="${temiz(f.id)}" ${f.id === secili ? "selected" : ""}>${temiz(f.ad)}</option>`).join("")}</optgroup>` : "");
  $("fabrika").innerHTML = grup("Senin fabrikaların", kayitlar().map((k) => ({ id: k.id, ad: k.tanim.ad }))) + grup("Hazır fabrikalar", hazirlar);
}
$("kur").addEventListener("click", () => {
  if (mesgul) return;
  oynat(false);
  const once = $("fabrika").value;
  kurucuyuAc(hazirlar, kayitlar().find((k) => k.id === once), (kayit) => {
    const kaldi = kayitlar().some((k) => k.id === once) || hazirlar.some((h) => h.id === once);
    fabrikalariCiz(kayit?.id ?? (kaldi ? once : "mobilya"));
    if (kayit || !kaldi) yeniGun();
    else hepsiniCiz();
  });
});

if ("yayin" in document.documentElement.dataset) {
  $("acilis-not").textContent = "ReFlow tarayıcında çalışıyor. İlk açılış 10-20 saniye sürebilir.";
}
try {
  hazirlar = await iste("fabrikalar");
} catch (hata) {
  $("uyari").textContent = `${hata.message}.`;
  $("uyari").hidden = false;
  throw hata;
}
document.body.classList.remove("aciliyor");
fabrikalariCiz("mobilya");
await yeniGun();
let goruldu = false;
try { goruldu = Boolean(localStorage.getItem(TUR_ANAHTARI)); } catch { /* tanıtım gösterilir */ }
if (durum && !goruldu) turuBaslat();
requestAnimationFrame((an) => { sonKare = an; kare(an); });
