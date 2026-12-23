// Panel durumu, API cagrilari ve sayfalar.
import { el, modul, sayi, yuzde, milyon, saat, SINIF, socEgrisi, uniteEgrisi, gaSeridi, etkinlikAlani, ipucuGizle } from "./grafik.js";
import { haritaKur, govde } from "./harita.js";
import { hesapSayfasi, dogrulukSayfasi, girdiOzeti } from "./hesap.js";
import { dayaniklilikSayfasi } from "./dayaniklilik.js";
import { senaryolarSayfasi } from "./senaryolar.js";
import { verilerSayfasi } from "./veriler.js";

const $ = (id) => document.getElementById(id);
const EPS = 1e-3;                 // metrics.EPS ile ayni
const HIZ = 10;                   // oynatmada saniyede gecen dakika
const SAYFALAR = { harita: "Harita", yerlesim: "Yerleşim", gemiler: "Gemiler", hesap: "Hesap", dayaniklilik: "Dayanıklılık", senaryolar: "Senaryolar", karsilastirma: "Karşılaştırma", dogruluk: "Doğruluk", veriler: "Veriler" };
const secimForm = $("secim");
const D = {
  secim: null, bilgi: null, karar: null, sonuc: null, sonuclar: null,
  referanslar: new Map(), ref: null,   // ref: { karar, sonuc }
  sayfa: "harita", gemi: null, t: 510, oynuyor: false, kutu: null, cozum: null, not: "", unite: "", senaryoSinir: null,
  girdi: undefined,                    // yalnizca varsayilandan farkli model girdileri
  sinif: "buyuk", hesap: null, dayaniklilik: null,   // ayni adli API yaniti + hesaplandigi sonuc
};
let harita, socAn = null, simSira = 0, agSira = 0;

// ---- API -------------------------------------------------------------------------
async function api(yol, govdeVeri) {
  let r;
  try {
    r = await fetch("api/" + yol, govdeVeri && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govdeVeri) });
  } catch {
    throw new Error("Panel sunucusuna ulaşılamıyor. Proje klasöründe “docker compose up -d” komutunu çalıştırıp sayfayı yenileyin.");
  }
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail;
    throw new Error(typeof d === "string" ? d : `Sunucu isteği işleyemedi (${r.status}). Ayrıntı için “docker compose logs panel” çıktısına bakın.`);
  }
  return r.json();
}
const hataYaz = (e) => { $("hata").textContent = e?.message ?? ""; $("hata").hidden = !e; };
const dene = (f) => async (...a) => { try { hataYaz(null); return await f(...a); } catch (e) { console.error(e); hataYaz(e); } };

// ---- Secim ve karar -----------------------------------------------------------------
const anahtar = (s) => JSON.stringify(s);
const formSecimi = () => {
  const f = Object.fromEntries([...secimForm.querySelectorAll("select")].map((x) => [x.name, x.value]));
  return { ...f, hava: +f.hava, ...(D.girdi && { girdi: D.girdi }) };
};
const ayniKarar = (a, b) => a.kural === b.kural
  && ["sarj_kw", "adet"].every((x) => JSON.stringify(Object.entries(a[x]).sort()) === JSON.stringify(Object.entries(b[x]).sort()))
  && JSON.stringify(Object.entries(a.batarya_kwh).sort()) === JSON.stringify(Object.entries(b.batarya_kwh).sort());
const kararYap = (r) => ({ sarj_kw: { ...r.sarj_kw }, adet: { ...r.adet }, batarya_kwh: { ...r.batarya_kwh }, kural: "ihtiyac" });
const simuleEt = (k) => api("simule", { secim: D.secim, ...k });

/** Formdaki secili adlar; agYukle cagrildiginda form ile D.secim aynidir. */
function kosulYaz() {
  const ad = (x) => secimForm.querySelector(`[name=${x}]`).selectedOptions[0].text;
  const kucuk = (x) => ad(x).toLocaleLowerCase("tr");
  $("kosul").textContent = `${ad("ag")}, ${kucuk("gun")}`;
  $("kosul-ek").textContent = `${ad("sevk")} sevk, ${ad("kimya")} batarya, ${ad("hava")} kötü hava payı, ${kucuk("maliyet")} birim maliyet`;
}

/** Ag/senaryo yukler. karar verilmezse kayitli MILP cozumu, o da yoksa onceki yerlesim kullanilir. */
async function agYukle(secim, karar) {
  const sira = ++agSira;
  const bilgi = await api("ag", secim);
  if (sira !== agSira) return;
  const onceki = D.karar;
  bilgi.siniflar.sort((a, b) => Object.keys(SINIF).indexOf(a.id) - Object.keys(SINIF).indexOf(b.id));
  D.secim = secim; D.bilgi = bilgi; D.gemi = null; kutuKapat(); kosulYaz();
  D.ad = Object.fromEntries(bilgi.iskeleler.map((i) => [i.id, i.ad]));
  const kayit = D.referanslar.get(anahtar(secim)) ?? bilgi.referans;
  const refKarar = kayit && kararYap(kayit);
  if (!karar) {
    karar = refKarar;
    D.not = refKarar ? "" : "Bu koşullar için kayıtlı MILP çözümü yok; önceki yerleşim korunuyor.";
  }
  if (!karar) {
    const e = onceki ?? { sarj_kw: {}, adet: {}, batarya_kwh: {}, kural: "ihtiyac" };
    karar = {
      kural: e.kural,
      sarj_kw: Object.fromEntries(Object.entries(e.sarj_kw).filter(([i]) => D.ad[i])),
      adet: Object.fromEntries(Object.entries(e.adet).filter(([i, n]) => D.ad[i] && n <= bilgi.en_fazla_adet)),
      batarya_kwh: Object.fromEntries(bilgi.siniflar.map((k) => [k.id, k.duzeyler.includes(e.batarya_kwh[k.id]) ? e.batarya_kwh[k.id] : k.duzeyler.at(-1)])),
    };
  }
  lejantYaz();
  harita.agYukle(bilgi);
  D.ref = refKarar ? { karar: refKarar, sonuc: await simuleEt(refKarar) } : null;
  if (sira !== agSira) return;
  const b = bilgi.gemiler.flatMap((g) => g.bacaklar);
  D.t0 = Math.min(...b.map((x) => x.t0)); D.t1 = Math.max(...b.map((x) => x.t1));
  $("an").min = D.t0; $("an").max = D.t1;
  D.t = Math.min(D.t1, Math.max(D.t0, D.t));
  D.sonuc = null;
  await kararUygula(karar);
}

async function kararUygula(karar) {
  D.karar = karar;
  harita.kararYaz(karar.sarj_kw);
  $("gosterge").classList.add("bekliyor");
  const sira = ++simSira;
  const sonuc = await simuleEt(karar);
  if (sira !== simSira) return;
  D.sonuc = sonuc;
  $("gosterge").classList.remove("bekliyor");
  sayimlariHesapla();
  gostergeCiz(); durumCiz(); sayfaCiz(); anCiz();
  if (D.kutu) kutuAc(D.kutu);
}
const kararDegis = dene((parca) => { D.not = ""; return kararUygula({ ...D.karar, ...parca }); });
const uniteDegis = (id, kw) => {
  const s = { ...D.karar.sarj_kw }, adet = { ...D.karar.adet };
  if (kw) s[id] = kw; else { delete s[id]; delete adet[id]; }
  return kararDegis({ sarj_kw: s, adet });
};
const adetDegis = (id, n) => {
  const adet = { ...D.karar.adet };
  if (n > 1) adet[id] = n; else delete adet[id];
  return kararDegis({ adet });
};
/** Model girdilerini degistirir (undefined: varsayilan); yerlesim korunur, varsayilana donuste kayitli cozum gelir. */
const girdiUygula = dene((girdi) => { D.girdi = girdi; return agYukle(formSecimi()); });
/** Kayitli cozumu yukler ve haritada gosterir. */
const cozumYukle = dene(async (secim, r, not) => {
  if (D.cozum) throw new Error("MILP çözülüyor. Bitince yeniden deneyin.");
  for (const x of secimForm.querySelectorAll("select")) x.value = secim[x.name];
  D.not = not; D.girdi = undefined;
  await agYukle(secim, kararYap(r));
  sayfayaGit("harita");
});

// ---- Gostergeler --------------------------------------------------------------------
function gostergeCiz() {
  const s = D.sonuc, r = D.ref?.sonuc;
  const fark = (a, b, yaz, azIyi, esik) => {
    if (!r) return el("p", { class: "fark" });
    const d = a - b;
    if (Math.abs(d) < esik) return el("p", { class: "fark" });
    const renk = azIyi == null ? "" : (d < 0) === azIyi ? " iyi" : " kotu";
    return el("p", { class: "fark" + renk }, `${d > 0 ? "+" : "−"}${yaz(Math.abs(d))}`);
  };
  const kutu = (ad, deger, birim, f, baslik, sinif) => el("div", { title: baslik, class: sinif }, el("h2", {}, ad), el("p", { class: "deger" }, deger, " ", el("small", {}, birim)), f);
  $("gosterge").replaceChildren(
    kutu("Toplam yıllık maliyet", milyon(s.Z_tl), "milyon TL", fark(s.Z_tl, r?.Z_tl, (d) => `${milyon(d)} milyon (${yuzde((100 * d) / r.Z_tl)})`, true, 5e4)),
    kutu("Elektrikli sefer", yuzde(s.Re_pct), "", fark(s.Re_pct, r?.Re_pct, (d) => sayi(d, 1) + " puan", false, .05), "Re: bataryası yeten bacakların oranı"),
    kutu("Karşılanamayan", sayi(s.karsilanamayan_kwh_gun), "kWh/gün", fark(s.karsilanamayan_kwh_gun, r?.karsilanamayan_kwh_gun, sayi, true, .5), "Bataryanın yetmediği enerji", "ikincil"),
    kutu("CO₂ azaltımı", sayi(s.co2.reduction_t), "t/yıl", fark(s.co2.reduction_t, r?.co2.reduction_t, sayi, false, .5), "Dizel işletmeye göre"),
    kutu("Üniteli iskele", sayi(Object.keys(s.sarj_kw).length), `/ ${D.bilgi.iskeleler.length}`, fark(s.Ri_pct, r?.Ri_pct, (d) => sayi(d, 1) + " puan", null, .05), `Ri: ${yuzde(s.Ri_pct)}`, "ikincil"),
  );
}

function durumCiz() {
  const c = [];
  if (D.girdi) c.push(el("span", { class: "girdi-uyari" }, `Değiştirilmiş girdiler: ${girdiOzeti(D.girdi)}.`), el("button", { type: "button", class: "baglanti", disabled: !!D.cozum, onclick: () => girdiUygula(undefined) }, "Varsayılana dön"));
  if (D.cozum) c.push(el("span", {}, `MILP çözülüyor, ${Math.floor((Date.now() - D.cozum) / 1000)} sn.`));
  else if (D.not) c.push(el("span", {}, D.not));
  if (D.ref) {
    if (ayniKarar(D.karar, D.ref.karar)) { if (!c.length) c.push(el("span", {}, "MILP çözümü gösteriliyor. Ünite gücünü haritada iskeleye tıklayarak veya Yerleşim sayfasında değiştirin.")); }
    else c.push(!D.not && el("span", {}, "Kendi denemeniz gösteriliyor."), el("span", {}, "Farklar kısıtsız MILP çözümüne göre."), el("button", { type: "button", class: "baglanti", onclick: () => kararDegis(kararYap(D.ref.karar)) }, "MILP çözümüne dön"));
  }
  if (!D.ref && !D.not) c.push(el("span", {}, "Kendi denemeniz gösteriliyor. Bu koşullar için kayıtlı MILP çözümü yok."));
  const yetmeyen = D.sonuc.karsilanamayan_kwh_gun;
  if (yetmeyen > .5) c.push(el("span", { class: D.secim.sevk === "E" && "eksik" }, `Batarya günde ${sayi(yetmeyen)} kWh yetmiyor${D.secim.sevk === "H" ? ", dizel tamamlıyor" : ""}.`));
  if (!D.sonuc.dogrulama.ok) c.push(el("span", { class: "eksik" }, "Kısıt denetimi başarısız: " + D.sonuc.dogrulama.hatalar.join("; ")));
  $("durum").replaceChildren(...c.filter(Boolean));
}

// ---- Sayfalar -------------------------------------------------------------------------
function gucSecici(ad, id, kw, sinif = "") {
  return el("div", { class: "guc " + sinif, role: "radiogroup", "aria-label": `${D.ad[id]} şarj ünitesi` },
    [0, ...D.bilgi.guc_kw].map((p) => el("label", {},
      el("input", { type: "radio", name: `${ad}-${id}`, value: p, checked: p === kw, onchange: () => uniteDegis(id, p), "aria-label": p ? sayi(p) + " kW" : "Ünite yok" }),
      el("span", {}, p ? sayi(p) : "Yok"))));
}

/** Iskeledeki unite sayisi; yalnizca unite paylasimi acikken secilebilir. */
const adetSecici = (id) => D.bilgi.en_fazla_adet > 1 && el("select", { class: "adet", "aria-label": `${D.ad[id]} ünite sayısı`, disabled: !D.karar.sarj_kw[id], onchange: (e) => adetDegis(id, +e.target.value) },
  Array.from({ length: D.bilgi.en_fazla_adet }, (_, i) => el("option", { value: i + 1, selected: (D.karar.adet[id] ?? 1) === i + 1 }, `${i + 1} adet`)));

/** Iskele basina gunluk yanasma ve verilen sarj enerjisi. */
function iskeleOzeti() {
  const o = Object.fromEntries(D.bilgi.iskeleler.map((i) => [i.id, { yanasma: 0, kwh: 0 }]));
  for (const g of D.bilgi.gemiler) g.bacaklar.forEach((b, i) => { o[b.varis].yanasma++; o[b.varis].kwh += D.sonuc.yorunge[g.id].q[i]; });
  return o;
}

function yerlesimSayfasi(kap) {
  const o = iskeleOzeti();
  const satirlar = [...D.bilgi.iskeleler].sort((a, b) => a.ad.localeCompare(b.ad, "tr"));
  const tablo = el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "İskele"), el("th", {}, "Şarj ünitesi (kW)"), el("th", { class: "sayi" }, "Yanaşma/gün"), el("th", { class: "sayi" }, "Şarj, kWh/gün"))),
    el("tbody", {}, satirlar.map((i) => el("tr", {}, el("td", {}, i.ad), el("td", {}, gucSecici("tablo", i.id, D.karar.sarj_kw[i.id] ?? 0), adetSecici(i.id)),
      el("td", { class: "sayi" }, sayi(o[i.id].yanasma)), el("td", { class: "sayi" }, o[i.id].kwh ? sayi(o[i.id].kwh) : "–")))));

  const batarya = modul("Gemi başına batarya", D.bilgi.siniflar.map((k) => {
    const deger = el("b", {}, sayi(D.karar.batarya_kwh[k.id]) + " kWh");
    return el("div", { class: "batarya" },
      el("label", { for: "b-" + k.id }, el("span", {}, el("i", { class: "sinif", style: `background:var(--${k.id})` }), SINIF[k.id], " ", el("small", {}, `${k.gemi} gemi`)), deger),
      el("input", {
        type: "range", id: "b-" + k.id, min: 0, max: k.duzeyler.length - 1, value: k.duzeyler.indexOf(D.karar.batarya_kwh[k.id]),
        "aria-valuetext": sayi(D.karar.batarya_kwh[k.id]) + " kWh",
        oninput: (e) => { deger.textContent = sayi(k.duzeyler[e.target.value]) + " kWh"; },
        onchange: (e) => kararDegis({ batarya_kwh: { ...D.karar.batarya_kwh, [k.id]: k.duzeyler[e.target.value] } }),
      }));
  }), ...(D.girdi?.paylasim ? [el("p", { class: "aciklama alt" }, "Şarj, ünitelerin gücü en ucuz biçimde paylaştırılarak hesaplanır; şarj kuralı kullanılmaz.")] : [el("h2", {}, "Şarj kuralı"),
    el("div", { class: "guc genis sade", role: "radiogroup", "aria-label": "Şarj kuralı" }, [["ihtiyac", "İhtiyaç kadar"], ["maks", "En fazla"]].map(([v, ad]) =>
      el("label", {}, el("input", { type: "radio", name: "kural", value: v, checked: D.karar.kural === v, onchange: () => kararDegis({ kural: v }) }), el("span", {}, ad))))]));

  const kalem = D.sonuc.kalemler_tl, enb = Math.max(...Object.values(kalem));
  const maliyet = modul("Yıllık maliyet, milyon TL",
    [["batarya", "Batarya"], ["sarj", "Şarj üniteleri"], ["elektrik", "Gün içi elektrik"], ...("gece" in kalem ? [["gece", "Gece elektriği"]] : []), ["karsilanamayan", D.secim.sevk === "E" ? "Karşılanamayan enerji cezası" : "Dizel yardımcı güç"]].map(([k, ad]) =>
      el("div", { class: "kalem" }, el("div", {}, el("span", {}, ad), el("span", {}, milyon(kalem[k]))), el("div", { class: "cubuk" }, el("i", { style: `width:${(100 * kalem[k]) / enb}%` })))));

  const sinir = el("input", { type: "number", id: "sinir", min: 0, max: D.bilgi.iskeleler.length, placeholder: "yok", value: D.unite, oninput: (e) => { D.unite = e.target.value; } });
  const coz = modul("En iyi çözümü bul",
    el("p", { class: "aciklama" }, D.secim.ag === "TUM_AG" ? D.girdi?.paylasim ? "Ünite paylaşımıyla tüm ağ 4,5 dakikaya kadar sürer. Süre dolarsa o ana kadarki en iyi çözüm gelir." : "Tüm ağ bir iki dakika sürer. Bu sırada denemeye devam edebilirsiniz." : "Alt ağlar birkaç saniyede çözülür."),
    el("div", { class: "coz" }, el("label", {}, "En fazla ünite", sinir), el("button", { type: "button", class: "dugme ana", id: "coz", disabled: !!D.cozum, onclick: () => milpCoz(sinir) }, D.cozum ? "Çözülüyor…" : "MILP ile çöz")));

  kap.append(el("div", { class: "yerlesim" }, modul("Şarj üniteleri", tablo), el("div", { class: "yerlesim-yan" }, coz, batarya, maliyet)));
}

const milpCoz = dene(async (sinir) => {
  if (!sinir.reportValidity()) return;
  const n = sinir.value === "" ? null : +sinir.value;
  D.cozum = Date.now(); secimForm.disabled = true; D.not = "";
  durumCiz(); sayfaCiz();
  const sayac = setInterval(durumCiz, 1000);
  let r;
  try { r = await api("coz", { secim: D.secim, en_fazla_unite: n }); }
  finally { clearInterval(sayac); D.cozum = null; secimForm.disabled = false; durumCiz(); sayfaCiz(); }
  const karar = kararYap(r);
  if (n === null && r.durum === "Optimal") {
    D.referanslar.set(anahtar(D.secim), karar);
    D.ref = { karar, sonuc: await simuleEt(karar) };
  }
  D.not = `MILP ${sayi(r.sure_s, 1)} saniyede çözüldü: ${milyon(r.Z_tl)} milyon TL${n === null ? "" : `, en fazla ${n} ünite`}${r.durum === "Optimal" ? "" : `. Süre sınırına ulaşıldı; en iyi çözümden en çok ${yuzde((100 * (r.Z_tl - r.alt_sinir_tl)) / r.Z_tl, 2)} pahalı`}.`;
  await kararUygula(karar);
});

function gemiOzeti(g) {
  const y = D.sonuc.yorunge[g.id], Bk = D.karar.batarya_kwh[g.sinif];
  return { enDusuk: Math.min(...g.bacaklar.map((b, i) => ((y.E[i] - b.kwh + y.u[i]) / Bk) * 100)), eksik: y.u.reduce((a, b) => a + b, 0), sarj: y.q.reduce((a, b) => a + b, 0) };
}

function gemilerSayfasi(kap) {
  const oz = D.bilgi.gemiler.map((g) => ({ g, ...gemiOzeti(g) })).sort((a, b) => b.eksik - a.eksik || a.enDusuk - b.enDusuk || a.g.id.localeCompare(b.g.id));
  D.gemi ??= oz[0].g.id;
  const { g, eksik, sarj } = oz.find((x) => x.g.id === D.gemi), y = D.sonuc.yorunge[g.id], Bk = D.karar.batarya_kwh[g.sinif];
  const liste = el("section", { class: "modul liste" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Gemi"), el("th", { class: "sayi" }, "Bacak"), el("th", { class: "sayi" }, "En düşük doluluk"), el("th", { class: "sayi" }, "Karşılanamayan, kWh"))),
    el("tbody", {}, oz.map((x) => el("tr", { class: "tikla" + (x.g.id === D.gemi ? " secili" : ""), onclick: () => gemiSec(x.g.id) },
      el("td", {}, el("i", { class: "sinif", style: `background:var(--${x.g.sinif})`, title: SINIF[x.g.sinif] }), el("button", { type: "button", class: "baglanti", "aria-pressed": String(x.g.id === D.gemi), "data-gemi": x.g.id }, x.g.id)),
      el("td", { class: "sayi" }, x.g.bacaklar.length), el("td", { class: "sayi" }, yuzde(x.enDusuk)), el("td", { class: "sayi" + (x.eksik > EPS ? " eksik" : "") }, x.eksik > EPS ? sayi(x.eksik) : "–"))))));
  const grafik = el("div", { class: "grafik" });
  const detay = modul(`${g.id}, ${SINIF[g.sinif].toLocaleLowerCase("tr")} vapur, ${sayi(Bk)} kWh`,
    el("p", { class: "aciklama" }, `${saat(g.bacaklar[0].t0)}–${saat(g.bacaklar.at(-1).t1)}, ${g.bacaklar.length} bacak. Gün içinde ${sayi(sarj)} kWh şarj (macenta).`, eksik > EPS ? ` Batarya ${sayi(eksik)} kWh yetmiyor.` : ""),
    grafik,
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Kalkış"), el("th", {}, "Varış"), el("th", { class: "sayi" }, "Enerji, kWh"), el("th", { class: "sayi" }, "Varışta doluluk"), el("th", { class: "sayi" }, "Bekleme, dk"), el("th", { class: "sayi" }, "Şarj, kWh"))),
      el("tbody", {}, g.bacaklar.map((b, i) => el("tr", {}, el("td", {}, `${saat(b.t0)} ${D.ad[b.kalkis]}`), el("td", {}, `${saat(b.t1)} ${D.ad[b.varis]}`, b.hat === "BOS" ? " (boş seyir)" : ""),
        el("td", { class: "sayi" }, sayi(b.kwh)), el("td", { class: "sayi" + (y.u[i] > EPS ? " eksik" : "") }, yuzde(((y.E[i] - b.kwh + y.u[i]) / Bk) * 100)),
        el("td", { class: "sayi" }, g.bacaklar[i + 1] ? g.bacaklar[i + 1].t0 - b.t1 : "–"), el("td", { class: "sayi" }, y.q[i] > .5 ? sayi(y.q[i]) : "–"))))));
  kap.append(el("div", { class: "gemiler" }, liste, detay));
  socAn = socEgrisi(grafik, g, y, Bk, D.bilgi.soc);
  socAn(D.t);
}
function gemiSec(id) {
  const kaydir = document.querySelector(".liste")?.scrollTop ?? 0;
  D.gemi = id;
  if (D.sayfa === "gemiler") sayfaCiz(); else sayfayaGit("gemiler");
  const l = document.querySelector(".liste");
  l.scrollTop = kaydir;
  l.querySelector(`[data-gemi="${id}"]`).scrollIntoView({ block: "nearest" });
  anCiz();
}

const TEMEL = { ag: "TUM_AG", gun: "hafta_ici", sevk: "E", kimya: "LFP", hava: 10, maliyet: "M0" };
const AG_AD = { TUM_AG: "Tüm ağ", MERKEZ: "Merkez", ADALAR: "Adalar", HALIC: "Haliç" };
const senaryoSecimi = (kod) => { const m = kod.match(/^(\w)-(\w+)-H(\d+)-(.+)$/); return { ag: "TUM_AG", gun: "hafta_ici", sevk: m[1], kimya: m[2], hava: +m[3], maliyet: m[4] }; };
const senaryoAdi = (x) => `${x.sevk === "E" ? "Elektrikli" : "Hibrit"}, ${x.kimya}, hava payı %${x.hava}, ${x.maliyet === "M0" ? "temel" : "%20 yüksek"} maliyet`;
const SENARYO_SAYFASI = {
  ad: (s) => senaryoAdi(s.secim),
  secili: (s) => anahtar(D.secim) === anahtar({ ...s.secim, gun: D.secim.gun }) && ayniKarar(kararYap(s), D.karar),
  yukle: (s) => cozumYukle({ ...s.secim, gun: D.secim.gun }, s, `Üç gün tipine göre birlikte seçilen karar gösteriliyor (${s.unite} ünite). Göstergeler yalnızca seçili güne göredir.`),
  sinirSec: (n) => { D.senaryoSinir = n; sayfaCiz(); },
};

function karsilastirmaSayfasi(kap) {
  const { odunlesim: od, hipotez: hp, senaryolar, ga } = D.sonuclar;
  const temelde = anahtar(D.secim) === anahtar(TEMEL);
  const seciliNokta = temelde ? od.find((n) => ayniKarar(kararYap({ sarj_kw: n.sarj, batarya_kwh: n.batarya_kwh }), D.karar))?.en_fazla_unite : null;
  const sec = (n) => { ipucuGizle(); cozumYukle(TEMEL, { sarj_kw: n.sarj, batarya_kwh: n.batarya_kwh }, `En fazla ${n.en_fazla_unite} ünite için kayıtlı MILP çözümü gösteriliyor.`); };
  const g1 = el("div", { class: "grafik" }), g2 = el("div", { class: "grafik" }), g3 = el("div", { class: "grafik" });
  const kat = hp.Z_tl_bu_sinirda / hp.Z_tl_kisitsiz;
  const tablo = el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Senaryo"), ...["Maliyet, milyon TL", "Elektrikli sefer", "Üniteli iskele", "CO₂ azaltımı, t/yıl"].map((x) => el("th", { class: "sayi" }, x)))),
    el("tbody", {}, senaryolar.map((s) => {
      const x = senaryoSecimi(s.kod), yukle = () => cozumYukle(x, s, "");
      return el("tr", { class: "tikla" + (anahtar(x) === anahtar(D.secim) ? " secili" : ""), onclick: yukle },
        el("td", {}, el("button", { type: "button", class: "baglanti", title: s.kod }, senaryoAdi(x))),
        el("td", { class: "sayi" }, milyon(s.Z_tl)), el("td", { class: "sayi" }, yuzde(s.Re_pct, 2)), el("td", { class: "sayi" }, yuzde(s.Ri_pct)), el("td", { class: "sayi" }, sayi(s.co2_t)));
    })));
  kap.append(
    modul("Kaç ünite yeter?", el("p", { class: "aciklama" }, `${hp.yuzde20_unite} üniteyle (iskelelerin beşte biri) seferlerin ${yuzde(hp.Re_pct_bu_sinirda)} kadarı tam elektrikli; hedef ${yuzde(hp.hedef_Re_pct)}. Maliyet ise sınırsız çözümün ${sayi(kat, 1)} katı. Bir noktaya tıklayınca o yerleşim haritada açılır.`),
    el("div", { class: "iki" }, el("div", {}, el("h3", {}, "Elektrikli sefer oranı"), g1), el("div", {}, el("h3", {}, "Yıllık maliyet, milyon TL (logaritmik)"), g2))),
    modul("16 senaryo, yalnızca hafta içi", el("p", { class: "aciklama" }, "Yalnızca hafta içi gününe göre çözülmüş kayıtlı MILP kararları. Üç gün tipini birlikte kapsayanlar ", el("a", { href: "#/senaryolar" }, "Senaryolar"), " sayfasında. Satıra tıklayınca senaryo haritada açılır."), tablo),
    modul("Genetik algoritma ne kadar yaklaşıyor?", el("p", { class: "aciklama" }, "Her nokta bir çalıştırma, macenta çizgi ortalama."), g3));
  const ortak = { secili: seciliNokta, sec, esik: hp.yuzde20_unite };
  uniteEgrisi(g1, od, { ...ortak, deger: (n) => n.Re_pct, yaz: (v) => yuzde(v), isaretler: [50, 60, 70, 80, 90, 100], aralik: [50, 100], etiket: "Ünite sayısına göre elektrikli sefer oranı" });
  uniteEgrisi(g2, od, { ...ortak, deger: (n) => n.Z_tl, yaz: (v) => milyon(v) + " milyon TL", eksenYaz: (v) => sayi(v / 1e6), isaretler: [3e8, 1e9, 3e9, 1e10, 3e10], aralik: [3e8, 4e10], log: true, etiket: "Ünite sayısına göre yıllık maliyet" });
  gaSeridi(g3, ["TUM_AG", "MERKEZ", "ADALAR", "HALIC"].flatMap((a) => [["GA-ihtiyac", "ihtiyaç"], ["GA-maks", "en fazla"]].map(([m, ad]) => ({ ad: `${AG_AD[a]}, ${ad}`, fark: ga.filter((x) => x.ag === a && x.yontem === m).map((x) => x.fark_pct) }))));
}

/** Hesap ve Dayaniklilik sayfalarinin verisi; karar ya da girdi degisince yeniden istenir. */
const CANLI = new Set(["hesap", "dayaniklilik"]);
const canliYukle = dene(async (ad) => {
  const sonuc = D.sonuc;
  const r = await api(ad, { secim: D.secim, ...D.karar });
  if (sonuc !== D.sonuc) return;       // arada karar degisti; yeni cizim yeni istek yapar
  D[ad] = { sonuc, ...r };
  if (D.sayfa === ad) sayfaCiz();
});
/** Veriler sayfasindaki gemiler temel kosullarin filosudur; gerekirse once o kosullara donulur. */
const veridenGemi = dene(async (id) => {
  if (anahtar(D.secim) !== anahtar(TEMEL)) {
    if (D.cozum) throw new Error("MILP çözülüyor. Bitince yeniden deneyin.");
    for (const x of secimForm.querySelectorAll("select")) x.value = TEMEL[x.name];
    D.girdi = undefined;
    await agYukle(TEMEL);
  }
  gemiSec(id);
});
const SATIR_SEC = {
  gemiler: ([id]) => () => veridenGemi(id),
  iskeleler: ([ad]) => { const i = D.bilgi.iskeleler.find((x) => x.ad === ad); return i && (() => { sayfayaGit("harita"); kutuAc(i.id); }); },
};

function sayfaCiz() {
  if (!D.sonuc) return;
  if (CANLI.has(D.sayfa) && D[D.sayfa]?.sonuc !== D.sonuc) {
    const kap = $("icerik");
    if (kap.dataset.sayfa !== D.sayfa) kap.replaceChildren(el("p", { class: "aciklama" }, D.girdi?.paylasim ? "Hesaplanıyor. Ünite paylaşımıyla 20 saniye kadar sürer." : "Hesaplanıyor…"));
    kap.dataset.sayfa = D.sayfa; kap.classList.add("bekliyor");
    canliYukle(D.sayfa);
    return;
  }
  const kap = $("icerik"), kaydir = kap.scrollTop, o = document.activeElement;
  const odak = kap.contains(o) && (o.id ? "#" + o.id : o.name ? `input[name="${o.name}"]:checked` : o.dataset.gemi && `[data-gemi="${o.dataset.gemi}"]`);
  socAn = null;
  kap.replaceChildren(); kap.dataset.sayfa = D.sayfa; kap.classList.remove("bekliyor");
  if (D.sayfa === "harita") { etkinlikAlani($("etkinlik"), D.sayimlar); return; }
  ({
    yerlesim: yerlesimSayfasi, gemiler: gemilerSayfasi, karsilastirma: karsilastirmaSayfasi, senaryolar: (k) => senaryolarSayfasi(k, D, SENARYO_SAYFASI), dogruluk: (k) => dogrulukSayfasi(k, D), dayaniklilik: (k) => dayaniklilikSayfasi(k, D),
    hesap: (k) => hesapSayfasi(k, D, { sinifSec: (s) => { D.sinif = s; sayfaCiz(); }, kararDegis, gemiSec, uygula: girdiUygula }),
    veriler: dene((k) => verilerSayfasi(k, api, dene, SATIR_SEC)),
  })[D.sayfa](kap);
  kap.scrollTop = kaydir;
  if (odak) kap.querySelector(odak)?.focus({ preventScroll: true });
}
/** Adresteki sayfayi (#/gemiler) gosterir; bilinmeyen adres haritayi acar. */
function sayfaGoster() {
  const ad = location.hash.slice(2), haritada = !Object.hasOwn(SAYFALAR, ad) || ad === "harita";
  D.sayfa = haritada ? "harita" : ad;
  document.body.dataset.sayfa = D.sayfa;
  document.title = `${SAYFALAR[D.sayfa]} – vapur-opt paneli`;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === "#/" + D.sayfa) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  const nav = document.querySelector("nav"), secili = nav.querySelector("[aria-current]");
  nav.scrollLeft = secili.offsetLeft - (nav.clientWidth - secili.offsetWidth) / 2;      // dar ekranda sekmeler kayar
  $("sayfa-harita").hidden = !haritada; $("icerik").hidden = haritada;
  if (haritada) $("harita-yan").prepend($("gosterge")); else $("icerik").before($("gosterge"));
  if (!haritada) { oynat(false); kutuKapat(); }
  ipucuGizle();
  $("icerik").scrollTop = 0; scrollTo(0, 0);
  sayfaCiz();
}
/** Baglanti disi gecis: pushState hashchange tetiklemez, bu yuzden sayfa hemen cizilir. */
function sayfayaGit(ad) {
  history.pushState(null, "", "#/" + ad);
  sayfaGoster();
  $(ad === "harita" ? "sayfa-harita" : "icerik").focus({ preventScroll: true });
}

// ---- Iskele kutusu ---------------------------------------------------------------------
function kutuAc(id) {
  D.kutu = id; ipucuGizle();
  const o = iskeleOzeti()[id], kutu = $("iskele-kutu"), [x, y] = harita.iskeleEkranda(id), kap = $("harita");
  kutu.replaceChildren(el("h2", {}, D.ad[id]),
    el("p", {}, `Günde ${sayi(o.yanasma)} yanaşma, ${o.kwh ? sayi(o.kwh) + " kWh şarj" : "şarj yok"}`),
    gucSecici("kutu", id, D.karar.sarj_kw[id] ?? 0, "genis"), adetSecici(id) || "",
    el("button", { type: "button", class: "kapat", "aria-label": "Kapat", onclick: () => kutuKapat(true) }, "×"));
  kutu.hidden = false;
  kutu.style.left = Math.max(8, Math.min(x + 16, kap.clientWidth - kutu.offsetWidth - 8)) + "px";
  kutu.style.top = Math.max(8, Math.min(y + 16, kap.clientHeight - kutu.offsetHeight - 8)) + "px";
  kutu.querySelector("input:checked").focus();
}
function kutuKapat(odakla) {
  const id = D.kutu;
  D.kutu = null; $("iskele-kutu").hidden = true;
  if (odakla) document.querySelector(`[data-iskele="${id}"]`)?.focus();
}

// ---- Gunun ani -------------------------------------------------------------------------
/** t anindaki gemi durumlari. */
function anDurumu(t) {
  const d = { seferde: [], sarjda: new Set(), nSarj: 0, bekle: 0 };
  for (const g of D.bilgi.gemiler) {
    const b = g.bacaklar, y = D.sonuc.yorunge[g.id];
    let i = b.length - 1; while (i >= 0 && b[i].t0 > t) i--;
    if (i >= 0 && t < b[i].t1) {
      const f = (t - b[i].t0) / (b[i].t1 - b[i].t0), Bk = D.karar.batarya_kwh[g.sinif];
      d.seferde.push({ id: g.id, sinif: g.sinif, a: b[i].kalkis, b: b[i].varis, aAd: D.ad[b[i].kalkis], bAd: D.ad[b[i].varis], f, soc: ((y.E[i] - f * (b[i].kwh - y.u[i])) / Bk) * 100, yetersiz: y.u[i] > EPS });
    } else if (i >= 0 && i < b.length - 1 && y.q[i] > 0.01) { d.nSarj++; d.sarjda.add(b[i].varis); }
    else d.bekle++;
  }
  return d;
}
function sayimlariHesapla() {
  D.sayimlar = [];
  for (let t = D.t0; t <= D.t1; t += 5) { const d = anDurumu(t); D.sayimlar.push([t, d.seferde.length, d.nSarj, d.bekle]); }
}
function anCiz() {
  if (!D.sonuc) return;
  const d = anDurumu(D.t);
  harita.anYaz(d.seferde, d.sarjda, D.gemi);
  $("saat").textContent = saat(D.t); $("an").value = D.t; $("an").setAttribute("aria-valuetext", saat(D.t));
  $("sayim").replaceChildren(...[["a-sefer", "seferde", d.seferde.length], ["a-sarj", "şarjda", d.nSarj], ["a-bekle", "bekleyen", d.bekle]].flatMap(([s, ad, n]) => [el("dt", {}, el("i", { class: s }), ad), el("dd", {}, n)]));
  socAn?.(D.t);
}
function oynat(ac) {
  D.oynuyor = ac; $("oynat").textContent = ac ? "Durdur" : "Oynat";
  if (!ac) return;
  if (D.t >= D.t1) D.t = D.t0;
  const adim = matchMedia("(prefers-reduced-motion: reduce)").matches ? 1000 : 0;
  let son = performance.now();
  const kare = (simdi) => {
    if (!D.oynuyor) return;
    if (simdi - son >= adim) { D.t = Math.min(D.t1, D.t + ((Math.min(simdi - son, 1000)) / 1000) * HIZ); son = simdi; anCiz(); }
    if (D.t >= D.t1) oynat(false); else requestAnimationFrame(kare);
  };
  requestAnimationFrame(kare);
}

// ---- Baslangic ------------------------------------------------------------------------
function lejantYaz() {
  const s = (...c) => el("svg", { viewBox: "-10 -10 20 20", "aria-hidden": "true" }, ...c);
  $("lejant").replaceChildren(
    el("div", {}, s(el("rect", { class: "iskele", x: -6.5, y: -6.5, width: 13, height: 13, fill: "var(--macenta)" })), "şarj ünitesi, boyutu güce göre"),
    ...D.bilgi.siniflar.map(({ id: k }) => el("div", {}, s(el("path", { d: govde, fill: `var(--${k})` })), `${SINIF[k].toLocaleLowerCase("tr")} vapur`)),
    el("div", {}, s(el("path", { d: govde, fill: "#fff", stroke: "var(--kritik)", "stroke-width": 2.4 })), "bataryası yetmeyen vapur"),
    el("small", {}, "Rotalar şematik. ", el("a", { href: "https://www.openstreetmap.org/copyright", target: "_blank", rel: "noreferrer" }, D.kaynak)));
}

const basla = dene(async () => {
  sayfaGoster();
  const [veri, sonuclar] = await Promise.all([api("harita"), api("sonuclar")]);
  D.sonuclar = sonuclar;
  D.kaynak = veri.kaynak;
  harita = haritaKur($("harita"), veri, [document.querySelector(".harita-dugme")], { iskeleSec: kutuAc, gemiSec, hareket: () => kutuKapat() });
  secimForm.addEventListener("change", dene(() => agYukle(formSecimi())));
  $("yakin").onclick = () => harita.yakinlas(1.5); $("uzak").onclick = () => harita.yakinlas(1 / 1.5);
  $("sigdir").onclick = () => { kutuKapat(); harita.sigdir(); };
  $("oynat").onclick = () => oynat(!D.oynuyor);
  $("an").oninput = (e) => { D.t = +e.target.value; anCiz(); };
  addEventListener("hashchange", sayfaGoster);
  addEventListener("keydown", (e) => { if (e.key === "Escape" && D.kutu) kutuKapat(true); });
  let bekle; addEventListener("resize", () => { clearTimeout(bekle); bekle = setTimeout(() => { if (D.sonuc) { kutuKapat(); sayfaCiz(); } }, 150); });
  await agYukle(formSecimi());
});
basla();
