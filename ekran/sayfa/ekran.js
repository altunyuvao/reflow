import { kisaAd, resim } from "./urunler.js";

// Saat tarayıcıda akar; `durum.durak` anında yeni bir olay vardır ve sunucuya sorulur.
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
let sonrakiDegisim = 0, ayrinti = false, bozulacak = null;
let degisim = null; // son plan değişikliği: { duruslar, tasinan }
let anlatim = null; // arızayı iş iş anlatan sahneler: { sahneler, no }
let duraklama = 0; // değişen kutular fark edilsin diye saat kısa süre bekler
let tur = null; // ilk açılış tanıtımı: { no, siparis, makineler, durak }
let satirSayisi = 2;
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
    const cevap = await fetch(`api/${yol}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ oturum, ...govde }),
    });
    const veri = await cevap.json();
    if (!cevap.ok) throw new Error(typeof veri.detail === "string" ? veri.detail : "İstek anlaşılmadı");
    $("uyari").hidden = true;
    return veri;
  } catch (hata) {
    oynuyor = false;
    $("uyari").textContent = hata instanceof TypeError
      ? "Programa ulaşılamıyor. ReFlow penceresinin açık olduğunu kontrol et."
      : `${hata.message}. Sorun sürerse "Baştan al"a bas.`;
    $("uyari").hidden = false;
    kumandayiCiz();
    return null;
  } finally {
    mesgul = false;
    document.body.classList.remove("bekliyor");
  }
}

function yeniDurum(gelen) {
  if (!gelen) return;
  const once = durum?.oneri ? durum.oneri.once : durum?.isler;
  const baskaPlan = durum?.oneri && durum.oneri.makine === gelen.oneri?.makine && durum.zaman === gelen.zaman;
  const onceOneri = Boolean(durum?.oneri);
  durum = gelen;
  zaman = durum.zaman;
  if (durum.bitti) oynuyor = false;
  const duruslar = durum.duruslar.filter((d) => Math.abs(d.bas - zaman) < 0.001);
  if (once && duruslar.length && !durum.oneri) {
    degisim = { duruslar, sorulmadi: !onceOneri, tasinan: tasinanlar(once, durum.isler) };
    duraklama = performance.now() + 1800;
  }
  // Aynı arıza için ikinci plan istendiyse anlatım tekrarlanmaz, doğrudan karara gelinir.
  anlatim = durum.oneri?.tur === "ariza" ? { sahneler: sahneleriKur(durum.oneri), no: 0 } : null;
  if (anlatim && baskaPlan) anlatim.no = anlatim.sahneler.length - 1;
  hepsiniCiz();
}

async function yeniGun() {
  oynuyor = false;
  const gelen = await sor("gun", { fabrika: $("fabrika").value });
  if (!gelen) return;
  fabrika = gelen.fabrika;
  durum = degisim = anlatim = null;
  ayrinti = false;
  turuBitir();
  siparisler = new Map(fabrika.siparisler.map((s) => [s.id, s]));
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
      kap.innerHTML = `<button type="button" class="makine" title="${temiz(m.ad + ek)}: bozmak için tıkla">
          <span class="ad">${temiz(m.ad)}<i class="isik"></i></span>
          <span class="hazne" style="display:block"><span class="dolum"></span></span>
          <span class="soz" style="display:block"></span></button>
        <div class="kuyruk"><span class="fazla"></span></div>`;
      const dugme = kap.querySelector(".makine");
      dugme.addEventListener("click", () => bozmayiSor(m));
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

const KUTU_EN = 108;

function sahayiCiz() {
  const alan = $("saha").getBoundingClientRect();
  const yer = (el) => { const r = el.getBoundingClientRect(); return [r.left - alan.left, r.top - alan.top, r.width, r.height]; };
  // Karar beklerken kutular yerinde durur; önerilen değişiklik oklarla gösterilir.
  const isler = durum.oneri ? durum.oneri.once : durum.isler;
  const sahne = anlatim?.sahneler[anlatim.no];
  const odak = new Set(sahne?.odak);
  const tasinacak = !durum.oneri ? [] : sahne?.oklar ?? tasinanlar(isler, durum.isler);
  document.body.classList.toggle("anlatimda", odak.size > 0);
  const parlayan = new Set(tasinacak.map((t) => t.anahtar));
  const tasinan = new Set(durum.oneri ? [] : degisim?.tasinan.map((t) => t.anahtar));
  const acik = parcalar(isler);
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
    if (tasinacak.some((t) => t.yeni === m.id)) sinif += " hedef";
    const turNo = tur?.no === 2 ? tur.makineler.indexOf(m.id) + 1 : 0;
    if (turNo) m.dugme.dataset.no = turNo;
    else delete m.dugme.dataset.no;
    m.dugme.className = `makine ${sinif}${turNo ? " yol" : ""}`;
    m.dugme.disabled = Boolean(durus || durum.oneri || durum.bitti);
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
    const sutun = Math.max(1, Math.floor((en - 6) / (KUTU_EN + 6)));
    const sigan = sira.length > sutun * satirSayisi ? sutun * satirSayisi - 1 : sutun * satirSayisi;
    sira.sort((a, b) => a[1].bas - b[1].bas).forEach(([anahtar], i) => {
      const j = Math.min(i, sigan - 1);
      hedefler.set(anahtar, [
        sol + 6 + (j % sutun) * (KUTU_EN + 6), ust + 5 + Math.floor(j / sutun) * 30, i >= sigan,
      ]);
    });
    // Anlatılan iş kuyrukta görünmüyorsa öne çıkarılır.
    if (sahne?.is && sira.some(([a]) => a === sahne.is.anahtar)) hedefler.set(sahne.is.anahtar, [sol + 6, ust + 5]);
    m.fazla.textContent = sira.length > sigan ? `+${sira.length - sigan} iş daha` : "";
  }

  const bitenler = fabrika.siparisler.filter((s) => bitisi(s.id) <= zaman + AN).length;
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
  for (const [anahtar, [x, y, gizli]] of hedefler) {
    let el = kutular.get(anahtar);
    if (!el) {
      const s = siparisler.get(anahtar.split("/")[0]);
      el = document.createElement("span");
      el.innerHTML = `${resim(s.urun)}${temiz(siparisAdi(s.id))}`;
      el.style.setProperty("--renk", renk(s.urun));
      kutular.set(anahtar, el);
      $("saha").append(el);
    }
    const kimlik = anahtar.split("/")[0];
    el.className = [
      "kutu",
      gizli && "gizli",
      !durum.oneri && durum.gecikme[kimlik] && "gec",
      siparisler.get(kimlik).oncelik === 3 && "acil",
      parlayan.has(anahtar) && "tasinacak",
      tasinan.has(anahtar) && "tasindi",
      ((tur?.no < 3 && tur.anahtar === anahtar) || odak.has(anahtar)) && "izlenen",
    ].filter(Boolean).join(" ");
    el.style.transform = `translate(${x}px, ${y}px)`;
    el.style.opacity = gizli ? 0 : 1;
  }
  $("raf").querySelector("b").textContent = bitenler;
  $("raf").querySelector("span").textContent = `/ ${fabrika.siparisler.length} sipariş`;

  oklariCiz(tasinacak, yer);

  const gec = Object.keys(durum.gecikme).length;
  if (durum.oneri) {
    $("skor").innerHTML = odak.size ? `<b>${temiz(durum.oneri.makineAdi)} bozuldu.</b> Sağdaki açıklamayı izle.` : tasinacak.length
      ? "<b>Kararın bekleniyor.</b> Sarı oklar önerilen değişikliği gösteriyor."
      : "<b>Kararın bekleniyor.</b> Bu planda hiçbir iş makine değiştirmiyor.";
    return;
  }
  $("skor").innerHTML = gec
    ? `<b class="kotu">${gec} sipariş</b> ${durum.bitti ? "geç kaldı" : "geç kalacak"}, ${fabrika.siparisler.length - gec} tanesi zamanında`
    : `<b class="iyi">${durum.bitti ? "Bütün siparişler zamanında bitti" : "Bütün siparişler yetişecek"}</b>`;
}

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
    return `<path class="ok" d="${yol}" marker-end="url(#uc)"/>
      <rect x="${ox - 22}" y="${oy - 12}" width="44" height="24" rx="5"/><text x="${ox}" y="${oy + 5}">${grup.length} iş</text>`;
  }).join("");
  document.querySelector(".oklar").innerHTML = `<defs><marker id="uc" viewBox="0 0 10 10" refX="6" refY="5"
    markerWidth="16" markerHeight="16" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="#ffc21a"/></marker></defs>${cizim}`;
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
    p.innerHTML = `<h2>Şimdi bir makineyi boz</h2>
      <p>Soldaki makinelerden birine tıkla. Ajanlar yeni bir plan önerecek, son kararı sen vereceksin.</p>`;
    return;
  }
  p.innerHTML = `<h2>Bir makine bozulursa siparişler yetişir mi?</h2>
    <p>Günü başlat, bir makineyi boz ve ajanların nasıl toparladığını gör.</p>
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="basla">Günü başlat</button>
    <button class="baglanti" type="button" data-is="tanit">Nasıl çalışır?</button></div>`;
}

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
  "Bakımsız devam": "Bakım yapmadan devam et",
};

// --- arızanın iş iş anlatımı ---
const EN_COK_ORNEK = 3;

function sahneleriKur(o) {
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
    { tur: "olay", odak: hepsi.map(([anahtar]) => anahtar), oklar: [], isler: hepsi.map(([, x]) => x.siparis) },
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
const secenek = (baslik, satirlar, iyi) => `<div class="secenek${iyi ? " iyi" : ""}"><b>${baslik}</b>${satirlar.map((x) => `<span>${x}</span>`).join("")}</div>`;

function sahneyiCiz(p, o, sahne) {
  const ad = temiz(o.makineAdi);
  let baslik, govde;
  if (sahne.tur === "olay") {
    const yarim = durum.yarim.find((x) => x.makine === o.makine && Math.abs(x.bit - zaman) < 0.001);
    baslik = `${ad} bozuldu`;
    govde = `<p>Tamiri <b>${dakika(o.sure)}</b> sürecek, saat ${saat(o.bitis)} gibi yeniden çalışacak.</p>
      <p>Parlayan <b>${sahne.isler.length} iş</b> bu makinede yapılacaktı, şimdi ortada kaldı: ${adListesi(sahne.isler)}.</p>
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

  const bakim = o.tur === "bakim";
  const ad = temiz(o.makineAdi);
  const hepsi = tasinanlar(o.once, durum.isler);
  const cikan = yolaGore(hepsi.filter((t) => t.eski === o.makine));
  const diger = hepsi.filter((t) => t.eski !== o.makine).length;
  const bekleyen = [...parcalar(o.once).values()].filter((x) => x.makine === o.makine).length - cikan.flat().length;
  const plan = cikan.map((g) => `<b>${g.length} iş</b> ${temiz(makineler.get(g[0].yeni).ad)} makinesine geçer`);
  if (bekleyen) plan.push(`<b>${bekleyen} iş</b> ${bakim ? "bakımın" : "tamirin"} bitmesini bekler`);
  if (diger) plan.push(`Yer açmak için <b>${diger} iş</b> daha makine değiştirir`);
  if (o.yeniSira) plan.push("Bazı siparişlerin sırası değişir");

  const sonPlan = !bakim && o.secenekler.at(-1).ad === o.baslik;
  const ayniPlan = !bakim && o.baslik === "Tamiri bekle";
  const buPlan = gecOzeti(durum.gecikme);
  let kutular;
  if (bakim) {
    kutular = secenek("Bakım yapmazsak", [`<b>%${Math.round(o.risk * 100)}</b> ihtimalle bozulur`, `Bozulursa tamiri ${dakika(makineler.get(o.makine).tamir)} sürer`])
      + secenek(`Şimdi ${dakika(o.sure)} bakım yaparsak`, buPlan, true);
  } else {
    kutular = (ayniPlan ? "" : secenek("Her iş tamiri beklerse", gecOzeti(o.bekleme.gecikme))) + secenek(ayniPlan ? "Her iş tamiri beklerse" : "Ajanların planıyla", buPlan, !ayniPlan);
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
    <h2>${bakim ? `${ad} bozulabilir` : "Bu planı uygulayalım mı?"}</h2>
    <div class="anlati">${kutular}
      ${not ? `<p>${not}</p>` : ""}
      <h3>Bu planda</h3><ul class="plan">${plan.map((x) => `<li>${x}</li>`).join("")}</ul></div>
    <div class="eylem">
      <button class="dugme ana" type="button" data-is="onay">${bakim ? "Bakımı yap" : "Bu planı uygula"}</button>
      <button class="dugme" type="button" data-is="ret">${bakim ? "Bakım yapmadan devam et" : sonPlan ? "İstemiyorum, tamiri bekle" : "Başka plan göster"}</button>
      ${anlatim ? '<button class="baglanti" type="button" data-is="basaDon">Baştan anlat</button>' : ""}
    </div>
    <details class="ayrintilar"><summary>Ayrıntılar</summary>
      ${liste.length > 1 ? cubuklar(liste) + PUAN_NOTU : ""}
      <h3>Bu olay yüzünden gecikecekler</h3><ul class="gecikenler">${o.gecikecek
        .map((g) => `<li><span>${temiz(siparisAdi(g.siparis))}${g.oncelik === 3 ? ", acil" : ""}</span><span>${dakika(g.dakika)}</span></li>`).join("")}</ul></details>`;
}

function degisimiCiz(p) {
  const { duruslar, tasinan, sorulmadi } = degisim;
  const neden = duruslar.map((d) => `${temiz(makineler.get(d.makine).ad)} ${d.bakim ? "bakıma girdi" : "bozuldu"}.`);
  const goster = tasinan.slice(0, 5);
  p.innerHTML = `<h2>Ne değişti?</h2>
    <p>${neden.join(" ")} ${tasinan.length
      ? "Bu yüzden şu işler makine değiştirdi:" : "Hiçbir iş makine değiştirmedi, gerekenler bekliyor."}</p>
    <ul class="degisen">${goster.map((t) => `<li><b>${temiz(siparisAdi(t.siparis))}</b>
      <span>${temiz(makineler.get(t.eski).ad)} → ${temiz(makineler.get(t.yeni).ad)}</span></li>`).join("")}</ul>
    ${tasinan.length > goster.length ? `<p class="not">ve ${tasinan.length - goster.length} iş daha</p>` : ""}
    ${sorulmadi ? "<p>Hiçbir sipariş daha geç kalmadığı için ajanlar planı sana sormadan uyguladı.</p>" : ""}
    ${sorulmadi && !oynuyor && !durum.bitti ? '<div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="basla">Tamam, devam et</button></div>'
      : '<p class="not">İstersen başka bir makineyi de bozabilirsin.</p>'}`;
}

function sonucCiz(p) {
  const gec = Object.keys(durum.gecikme).length, toplam = fabrika.siparisler.length;
  const fark = durum.tepkisiz - durum.puan;
  p.innerHTML = `<h2>${gec ? `${toplam} siparişten ${toplam - gec} tanesi yetişti` : "Bütün siparişler yetişti"}</h2>
    <p>${fark > 0.5
      ? `Ajanlar gecikmeyi <b>%${Math.round((fark / durum.tepkisiz) * 100)}</b> azalttı.`
      : "Bugün ajanlar fark yaratmadı."}</p>
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="bastan">Yeni gün</button></div>
    <details class="ayrintilar"><summary>Ayrıntılar</summary>
      ${cubuklar([{ ad: "Ajanlarla", puan: durum.puan, iyi: true }, { ad: "Aynı gün, ajanlar olmasaydı", puan: durum.tepkisiz }])}${PUAN_NOTU}</details>`;
}

// --- ilk açılış tanıtımı ---
const TUR_ANAHTARI = "reflow-tanitim-goruldu";
let turSayaci = 0;

function turuBaslat() {
  const siparis = fabrika.siparisler[0].id;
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
    1: ["Bu bir sipariş", `Parlayan kutu <b>${ad}</b>. Müşteri onu en geç saat ${saat(s.teslim)} için istiyor. Bugün böyle ${fabrika.siparisler.length} sipariş var.`],
    2: ["Makineden makineye ilerler", `${ad} sırayla <b>${tur.makineler.map((m) => temiz(makineler.get(m).ad)).join(", ")}</b> adımlarından geçer. Bitince Hazır bölümüne girer.`],
    3: ["Peki bir makine bozulursa?", "Bir makineye tıklayıp onu bozacaksın. Ajanlar işleri yeniden dağıtan bir plan önerecek, uygulanıp uygulanmayacağına sen karar vereceksin."],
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
          .replace("ağırlıklı gecikme", "gecikme puanı").replace("Takas:", "Takaslarla en iyi plan:").replace("Teklifler ve öne alma", "Paylaştır ve öne al").replace("Teklifler", "İşleri paylaştır");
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
  $("siparisler").innerHTML = fabrika.siparisler.map((s) => {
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
  sonrakiDegisim = Math.min(...anlar, Infinity);
  $("saat").textContent = saat(zaman);
  kumandayiCiz();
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

function bozmayiSor(m) {
  bozulacak = { makine: m.id, devam: oynuyor || zaman === 0 };
  oynat(false);
  $("boz-ad").textContent = m.ad;
  $("boz-durum").textContent = `${makineler.get(m.id).soz.textContent}. Bozarsan elindeki iş yarım kalır ve ajanlar yeni bir plan arar.`;
  $("boz").showModal();
}
$("boz").addEventListener("close", async () => {
  const { makine, devam } = bozulacak;
  if ($("boz").returnValue === "boz") {
    const sure = +new FormData($("boz").querySelector("form")).get("sure");
    const gelen = await sor("boz", { makine, sure, zaman });
    yeniDurum(gelen);
    // Ajanlar sormadan çözdüyse gün, kullanıcı açıklamayı okuyana kadar durur.
    $("boz").returnValue = "";
    if (gelen && !durum.oneri) return;
  }
  $("boz").returnValue = "";
  if (devam && !durum.bitti) oynat(true);
});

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
    basla: () => oynat(true), onay: () => karar(true), ret: () => karar(false), bastan: yeniGun, tanit: turuBaslat,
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

const liste = await (await fetch("api/fabrikalar")).json();
$("fabrika").innerHTML = liste.map((f) => `<option value="${f.id}" ${f.id === "mobilya" ? "selected" : ""}>${temiz(f.ad)}</option>`).join("");
await yeniGun();
let goruldu = false;
try { goruldu = Boolean(localStorage.getItem(TUR_ANAHTARI)); } catch { /* tanıtım gösterilir */ }
if (durum && !goruldu) turuBaslat();
requestAnimationFrame((an) => { sonKare = an; kare(an); });
