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
let sonrakiDegisim = 0, ayrinti = false, bozmaVar = false, bozulacak = null;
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
  durum = gelen;
  zaman = durum.zaman;
  if (durum.bitti) oynuyor = false;
  hepsiniCiz();
}

async function yeniGun() {
  oynuyor = false;
  const gelen = await sor("gun", { fabrika: $("fabrika").value });
  if (!gelen) return;
  fabrika = gelen.fabrika;
  bozmaVar = ayrinti = false;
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
  const asamalar = [...new Set(fabrika.makineler.map((m) => m.asama))].sort((a, b) => a - b);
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
  $("urunler").innerHTML = fabrika.urunler
    .map((u) => `<li><i style="--renk:${renk(u)}"></i>${temiz(u)}</li>`).join("");
}

// Şu an bir makinede olan veya makine bekleyen parçalar
function parcalar() {
  const acik = new Map();
  for (const x of durum.isler) {
    if (x.bit <= zaman + AN) continue;
    const anahtar = `${x.siparis}/${siparisler.get(x.siparis).kollar[x.adim]}`;
    if (!acik.has(anahtar) || x.bas < acik.get(anahtar).bas) acik.set(anahtar, x);
  }
  // Sürekli akışta aynı sipariş birden çok makinede olabilir: her birinde bir kutu görünür.
  const cizilen = new Set(acik.values());
  for (const x of durum.isler) {
    if (icindeMi(x) && !cizilen.has(x)) acik.set(`${x.siparis}/akis${x.adim}`, x);
  }
  return acik;
}

function sahayiCiz() {
  const alan = $("saha").getBoundingClientRect();
  const yer = (el) => { const r = el.getBoundingClientRect(); return [r.left - alan.left, r.top - alan.top, r.width, r.height]; };
  const acik = parcalar();
  const kuyruklar = new Map([...makineler.keys()].map((k) => [k, []]));
  const hedefler = new Map();

  for (const m of makineler.values()) {
    const durus = durum.duruslar.find((d) => d.makine === m.id && icindeMi(d));
    const is = durum.isler.find((x) => x.makine === m.id && icindeMi(x));
    const sirada = durum.isler.filter((x) => x.makine === m.id && x.bit > zaman + AN)
      .reduce((a, b) => (!a || b.bas < a.bas ? b : a), null);
    const risk = sirada?.risk ?? 0;
    const onerilen = durum.oneri?.tur === "bakim" && durum.oneri.makine === m.id;
    let sinif = "", isik = "", soz = "Sırada iş yok";
    if (durus?.bakim) {
      [sinif, isik] = ["bakim", "sari"];
      soz = onerilen ? "Bakım öneriliyor, kararını bekliyor" : `Bakımda, ${saat(durus.bit)} gibi hazır`;
    } else if (durus) {
      [sinif, isik, soz] = ["bozuk", "kirmizi", `Bozuk, ${saat(durus.bit)} gibi düzelir`];
    } else if (is) {
      isik = "yesil";
      const s = siparisler.get(is.siparis);
      soz = `${s.id} ${s.urun}, bitiş ${saat(is.bit)}`;
    } else if (sirada) {
      soz = "Sıradaki işi bekliyor";
    }
    if (!durus && risk >= 0.05) {
      isik = "sari";
      soz = `Bozulabilir: risk %${Math.round(risk * 100)}`;
    }
    m.is = durus ? null : is;
    m.dugme.className = `makine ${sinif}`;
    m.dugme.disabled = Boolean(durus || durum.oneri || durum.bitti);
    m.isik.className = `isik ${isik}`;
    m.soz.textContent = soz;
    m.dolum.style.transform = "scaleX(0)";
  }

  for (const [anahtar, x] of acik) {
    const m = makineler.get(x.makine);
    if (m.is === x) {
      const [sol, ust, en, boy] = yer(m.hazne);
      hedefler.set(anahtar, [sol + en / 2 - 18, ust + boy / 2 - 14]);
    } else kuyruklar.get(x.makine).push([anahtar, x]);
  }
  for (const [kimlik, sira] of kuyruklar) {
    const m = makineler.get(kimlik);
    const [sol, ust, en] = yer(m.kuyruk);
    const sutun = Math.max(2, Math.floor((en - 6) / 42));
    const sigan = sira.length > sutun * 2 ? sutun * 2 - 1 : sutun * 2;
    sira.sort((a, b) => a[1].bas - b[1].bas).forEach(([anahtar], i) => {
      const j = Math.min(i, sigan - 1);
      hedefler.set(anahtar, [sol + 6 + (j % sutun) * 42, ust + 5 + Math.floor(j / sutun) * 28, i >= sigan]);
    });
    m.fazla.textContent = sira.length > sigan ? `+${sira.length - sigan}` : "";
  }

  const bitenler = fabrika.siparisler.filter((s) => bitisi(s.id) <= zaman + AN).length;
  const [rs, ru, re, rb] = yer($("raf"));
  for (const [anahtar, el] of kutular) {
    if (hedefler.has(anahtar)) continue;
    // Birleşen parça ana kutunun yanına, biten sipariş rafa gider.
    const ana = hedefler.get(`${anahtar.split("/")[0]}/0`);
    hedefler.set(anahtar, ana ? [ana[0], ana[1], true] : [rs + re / 2 - 18, ru + rb / 2 - 12, true]);
  }
  for (const [anahtar, [x, y, gizli]] of hedefler) {
    let el = kutular.get(anahtar);
    if (!el) {
      const s = siparisler.get(anahtar.split("/")[0]);
      el = document.createElement("span");
      el.textContent = s.id;
      el.style.setProperty("--renk", renk(s.urun));
      kutular.set(anahtar, el);
      $("saha").append(el);
    }
    const kimlik = anahtar.split("/")[0];
    el.className = `kutu${durum.gecikme[kimlik] ? " gec" : ""}${siparisler.get(kimlik).oncelik === 3 ? " acil" : ""}`;
    el.style.transform = `translate(${x}px, ${y}px)`;
    el.style.opacity = gizli ? 0 : 1;
  }
  $("raf").querySelector("b").textContent = bitenler;
  $("raf").querySelector("span").textContent = `/ ${fabrika.siparisler.length} sipariş`;

  const gec = Object.keys(durum.gecikme).length;
  $("skor").innerHTML = gec
    ? `<b class="kotu">${gec} sipariş</b> ${durum.bitti ? "geç kaldı" : durum.oneri ? "bu planla gecikecek" : "gecikecek"}, ${fabrika.siparisler.length - gec} tanesi zamanında`
    : `<b class="iyi">${durum.bitti ? "Bütün siparişler zamanında bitti" : "Bütün siparişler yetişecek"}</b>`;
}

const bitisi = (id) => durum.isler.reduce((a, x) => (x.siparis === id ? Math.max(a, x.bit) : a), 0);

// --- yan panel ---
function paneliCiz() {
  const p = $("panel");
  p.className = "panel";
  if (durum.oneri) return kararCiz(p, durum.oneri);
  if (durum.bitti) return sonucCiz(p);
  const basladi = zaman > 0 || oynuyor;
  if (bozmaVar) {
    const durus = durum.duruslar.filter(icindeMi);
    p.innerHTML = `<h2>Yeni plan uygulanıyor</h2>
      <p>${durus.length ? "Diğer makineler işleri sürdürüyor." : "Bütün makineler yeniden çalışıyor."} İstersen başka bir makineyi de boz.</p>
      <p class="not">Gün bitince, ajanlar olmasaydı ne olacağını da göreceksin.</p>`;
    return;
  }
  p.innerHTML = `<h2>${basladi ? "Fabrika çalışıyor" : "Bir makine bozulursa siparişler yetişir mi?"}</h2>
    ${basladi ? "" : "<p>Bu sanal bir fabrika. Renkli kutular siparişler; makineden makineye geçip soldan sağa ilerliyorlar.</p>"}
    <ol class="adimlar">
      <li class="${basladi ? "oldu" : ""}">Günü başlat</li>
      <li>Sahada bir makineye tıkla ve onu boz</li>
      <li>Yapay zekâ ajanlarının yeni planına sen karar ver</li>
    </ol>
    ${basladi ? "" : '<div class="eylem"><button class="dugme ana" type="button" data-is="basla">Günü başlat</button></div>'}`;
}

const cubuklar = (liste) => {
  const enCok = Math.max(1, ...liste.map((x) => x.puan));
  return `<div class="kiyas">${liste.map((x) => `<div class="${x.iyi ? "iyi" : ""}"><span>${temiz(x.ad)}</span>
    <b>${Math.round(x.puan)}</b><span class="cubuk" style="--en:${(x.puan / enCok) * 100}%"></span></div>`).join("")}</div>`;
};
const PUAN_NOTU = '<p class="not">Gecikme puanı: geciken dakikalar toplanır, acil siparişler 3 kat sayılır. Düşük olan iyi.</p>';

function kararCiz(p, o) {
  p.classList.add("karar");
  const bakim = o.tur === "bakim";
  const ad = temiz(o.makineAdi);
  const maddeler = o.tasinan.map((t) => `<b>${t.adet} iş</b> ${temiz(t.makine)} makinesine geçer`);
  if (o.bekleyen) maddeler.push(`<b>${o.bekleyen} iş</b> ${ad} makinesinin ${bakim ? "bakımını" : "tamirini"} bekler`);
  if (o.yeniSira) maddeler.push("Siparişlerin sırası yeniden düzenlenir");
  const enCok = o.gecikecek[0];
  const adlar = { "Takas": "Takaslarla en iyi plan", "Teklifler": "İşleri paylaştır", "Teklifler ve öne alma": "İşleri paylaştır, bazılarını öne al", "Tamiri bekle": "Hiçbir şey yapma, tamiri bekle", "Bakımı bekle": "Bakımı bekle", "Bakımsız devam": "Bakım yapmadan devam et" };
  const liste = o.secenekler.map((x) => ({ ad: adlar[x.ad] ?? x.ad, puan: x.puan, iyi: x.ad === o.baslik }));
  const yalnizBu = !bakim && o.secenekler.at(-1).ad === o.baslik;
  p.innerHTML = `<h2>${bakim ? `${ad} bozulmak üzere olabilir` : `${ad} bozuldu`}</h2>
    <p>${bakim
      ? `Bakım ajanı sıradaki işte <b>%${Math.round(o.risk * 100)}</b> arıza riski görüyor ve şimdi ${dakika(o.sure)} bakım öneriyor.`
      : `${dakika(o.sure)} çalışmayacak. Ajanlar konuştu ve şunu öneriyor:`}</p>
    <ul class="maddeler">${maddeler.map((m) => `<li>${m}</li>`).join("")}</ul>
    <p>Bu planla <b>${o.gecikecek.length} sipariş</b> daha geç biter, en çok ${dakika(enCok.dakika)}.</p>
    ${liste.length > 1 ? cubuklar(liste) + PUAN_NOTU : ""}
    <details class="gecikenler"><summary>Hangi siparişler gecikir?</summary><ul>${o.gecikecek
      .map((g) => `<li><span>${g.siparis} ${temiz(g.urun)}${g.oncelik === 3 ? ", acil" : ""}</span><span>${dakika(g.dakika)}</span></li>`).join("")}</ul></details>
    <div class="eylem">
      <button class="dugme ana" type="button" data-is="onay">${bakim ? "Bakımı yap" : "Bu planı uygula"}</button>
      <button class="dugme" type="button" data-is="ret">${bakim ? "Bakım yapmadan devam et" : yalnizBu ? "İstemiyorum, tamiri bekle" : "Başka plan göster"}</button>
    </div>`;
}

function sonucCiz(p) {
  const gec = Object.keys(durum.gecikme).length, toplam = fabrika.siparisler.length;
  const fark = durum.tepkisiz - durum.puan;
  p.innerHTML = `<h2>${gec ? `${toplam - gec} sipariş yetişti, ${gec} sipariş gecikti` : "Bütün siparişler yetişti"}</h2>
    <p>${fark > 0.5 ? `Ajanlar gecikmeyi <b>%${Math.round((fark / durum.tepkisiz) * 100)}</b> azalttı.` : "Bugün ajanlar fark yaratmadı."} Aynı günü iki şekilde karşılaştırınca:</p>
    ${cubuklar([{ ad: "Ajanlarla", puan: durum.puan, iyi: true }, { ad: "Ajanlar olmasaydı", puan: durum.tepkisiz }])}
    ${PUAN_NOTU}
    <div class="eylem" style="margin-top:16px"><button class="dugme ana" type="button" data-is="bastan">Yeni gün başlat</button></div>`;
}

// --- ajan konuşmaları ---
function kim(ad) {
  if (makineler.has(ad)) return [makineler.get(ad).ad, "makine", "#d8e6e8"];
  if (siparisler.has(ad)) return [`${ad} ${siparisler.get(ad).urun}`, "siparis", renk(siparisler.get(ad).urun)];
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
        let metin = m.metin.replace(/\b[A-Z]\d{1,2}\b/g, (k) => makineler.get(k)?.ad ?? k)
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
      <div class="bas"><i></i>${s.id} ${temiz(s.urun)}${s.oncelik === 3 ? '<span class="acil">Acil</span>' : ""}</div>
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
      ...benim(durum.isler).map((x) => blok(x, x.bas > zaman ? "plan" : "", x.siparis, `${x.siparis} ${siparisler.get(x.siparis).urun}, ${x.islem}`, `--renk:${renk(siparisler.get(x.siparis).urun)}`)),
      ...benim(durum.yarim).map((x) => blok(x, "yarim", x.siparis, `${x.siparis} yarım kaldı`)),
      ...benim(durum.duruslar).map((x) => blok(x, x.bakim ? "bakimda" : "tamir", x.bakim ? "Bakım" : "Tamir", x.bakim ? "Bakım" : "Tamir")),
    ].join("")}</div>`;
  }).join("");
  const adim = son > 420 ? 60 : 30;
  const saatler = Array.from({ length: Math.floor(son / adim) + 1 }, (_, i) => `<span style="left:${yuzde(i * adim)}%">${saat(i * adim)}</span>`).join("");
  $("takvim").innerHTML = `<p class="not" style="margin-bottom:12px">Koyu kutular yapılan, soluk kutular planlanan işler. Dikey çizgi şu an.</p>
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
  if (oynuyor && !mesgul && !durum.oneri) {
    zaman = Math.min(zaman + gecen * hiz, durum.durak);
    $("saat").textContent = saat(zaman);
    if (zaman >= durum.durak - AN) yeniDurum(await sor("ilerle", { zaman: durum.durak }));
    else if (zaman >= sonrakiDegisim - AN) hepsiniCiz();
    else doluluguCiz();
  }
  requestAnimationFrame(kare);
}

function oynat(deger) {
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
    if (gelen) { bozmaVar = true; yeniDurum(gelen); }
  }
  $("boz").returnValue = "";
  if (devam && zaman >= 0 && !durum.bitti) oynat(true);
});

async function karar(onay) {
  yeniDurum(await sor("karar", { onay }));
  bozmaVar = true;
  if (!durum.oneri && !durum.bitti) oynat(true);
}

$("panel").addEventListener("click", (e) => {
  const is = e.target.closest("[data-is]")?.dataset.is;
  if (!is || mesgul) return;
  ({ basla: () => oynat(true), onay: () => karar(true), ret: () => karar(false), bastan: yeniGun })[is]();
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
requestAnimationFrame((an) => { sonKare = an; kare(an); });
