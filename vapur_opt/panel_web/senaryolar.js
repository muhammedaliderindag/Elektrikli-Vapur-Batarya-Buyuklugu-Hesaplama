// Senaryolar sayfasi: 16 senaryonun uc gun tipine gore birlikte secilen kararlari (senaryolar_yillik.csv).
import { el, modul, sayi, yuzde, milyon, SINIF } from "./grafik.js";
import { bas, hucre, aciklama } from "./dayaniklilik.js";

const GUN = { hafta_ici: "Hafta içi", cumartesi: "Cumartesi", pazar: "Pazar" };
const KALEM = { batarya: "Batarya", sarj: "Şarj üniteleri", elektrik: "Elektrik", karsilanamayan: "Karşılanamayan enerji" };
const ort = (d) => d.reduce((a, b) => a + b, 0) / d.length;
const isaretli = (x, n) => (Math.abs(x) < 0.5 * 10 ** -n ? "0" : (x > 0 ? "+" : "−") + sayi(Math.abs(x), n));
const aralik = (g) => `%${sayi(100 * g.soc_min)}–${sayi(100 * g.soc_max)}`;

/** Oneri Ek 3'teki dort etken; girdi() degisen model girdilerini iki duzeyde yazar. */
const ETKENLER = [
  { ad: "Tam elektrikli yerine hibrit", yeni: ["sevk", "H"], eski: "E", girdi: (a, b) => `Yetmeyen enerjinin maliyeti: ${sayi(a.karsilanamayan_tl_kwh)} yerine ${sayi(b.karsilanamayan_tl_kwh)} TL/kWh (dizel)` },
  { ad: "LFP yerine NMC batarya", yeni: ["kimya", "NMC"], eski: "LFP", girdi: (a, b) => `Batarya: ${sayi(a.batarya_tl_kwh)} yerine ${sayi(b.batarya_tl_kwh)} TL/kWh-yıl. Kullanılabilir aralık: ${aralik(a) === aralik(b) ? "aynı" : `${aralik(a)} yerine ${aralik(b)}`}. En yüksek şarj oranı: ${sayi(a.c_max, 1)}C yerine ${sayi(b.c_max, 1)}C` },
  { ad: "Kötü hava payı %10 yerine %20", yeni: ["hava", 20], eski: 10, girdi: (a, b) => `Sefer enerjisine eklenen pay: ${yuzde(100 * a.hava_payi)} yerine ${yuzde(100 * b.hava_payi)}` },
  { ad: "Birim maliyet %20 yüksek", yeni: ["maliyet", "M+"], eski: "M0", girdi: (a, b) => `Batarya: ${sayi(a.batarya_tl_kwh)} yerine ${sayi(b.batarya_tl_kwh)} TL/kWh-yıl. En güçlü ünite: ${sayi(a.unite_tl.at(-1) / 1e6, 1)} yerine ${sayi(b.unite_tl.at(-1) / 1e6, 1)} milyon TL/yıl` },
];

function etkenTablosu(satirlar, temel) {
  const bul = (x) => satirlar.find((s) => Object.keys(x).every((a) => s.secim[a] === x[a]));
  const olcut = [[(a, b) => 100 * (b.Z_tl / a.Z_tl - 1), 1, "%"], [(a, b) => b.Re_pct - a.Re_pct, 1, ""], [(a, b) => b.unite - a.unite, 1, ""], [(a, b) => b.co2_t - a.co2_t, 0, ""]];
  return el("table", { class: "etkenler" }, bas(["Değişen etken"], ["Maliyet, %", 1], ["Elektrikli sefer, puan", 1], ["Ünite, adet", 1], ["CO₂ azaltımı, t/yıl", 1], ["Modelde değişen girdi"]),
    el("tbody", {}, ETKENLER.map((e) => {
      const [ad, deger] = e.yeni;
      const ciftler = satirlar.filter((s) => s.secim[ad] === e.eski).map((a) => [a, bul({ ...a.secim, [ad]: deger })]);
      return el("tr", {}, el("td", {}, e.ad), olcut.map(([f, n]) => {
        const d = ciftler.map(([a, b]) => f(a, b));
        return el("td", { class: "sayi etki" }, el("b", {}, isaretli(ort(d), n)), el("small", {}, `${isaretli(Math.min(...d), n)} … ${isaretli(Math.max(...d), n)}`));
      }), el("td", {}, e.girdi(temel.girdi, bul({ ...temel.secim, [ad]: deger }).girdi)));
    })));
}

function sonucTablosu(satirlar, temel, ad, secili, yukle) {
  const h = (s, a, yaz) => hucre(yaz(a(s)), yaz(a(s)) !== yaz(a(temel)) ? "degisti" : "");
  return el("table", { class: "duyarlilik" },
    el("thead", {}, el("tr", {}, el("th", {}, "Senaryo"), ...["Maliyet, milyon TL", "Elektrikli sefer", ...Object.values(GUN), "Ünite", ...Object.values(SINIF).map((x) => `${x}, kWh`), "CO₂ azaltımı, t/yıl", "En iyiden fark"].map((x) => el("th", { class: "sayi" }, x)))),
    el("tbody", {}, satirlar.map((s) => el("tr", { class: "tikla" + (secili(s) ? " secili" : ""), onclick: () => yukle(s) },
      el("td", {}, el("button", { type: "button", class: "baglanti", title: s.kod }, ad(s))),
      h(s, (x) => x.Z_tl, milyon), h(s, (x) => x.Re_pct, (v) => yuzde(v, 2)), Object.keys(GUN).map((g) => h(s, (x) => x.Re_gun_pct[g], (v) => yuzde(v, 1))),
      h(s, (x) => x.unite, sayi), Object.keys(SINIF).map((k) => h(s, (x) => x.batarya_kwh[k], sayi)), h(s, (x) => x.co2_t, sayi),
      hucre(s.durum === "Optimal" ? "en iyi" : `en çok ${yuzde(s.kanit_farki_pct)}`)))));
}

function maliyetTablosu(satirlar, ad) {
  const enb = Math.max(...satirlar.flatMap((s) => Object.values(s.kalemler_tl)));
  return el("table", { class: "duyarlilik kalemler" }, bas(["Senaryo"], ...Object.values(KALEM).map((x) => [x, 0, 2]), ["Toplam", 1]),
    el("tbody", {}, satirlar.map((s) => el("tr", {}, el("td", {}, ad(s)),
      Object.keys(KALEM).flatMap((k) => [hucre(milyon(s.kalemler_tl[k])), el("td", {}, el("div", { class: "pay" }, el("i", { style: `width:${(100 * s.kalemler_tl[k]) / enb}%` })))]), hucre(milyon(s.Z_tl))))));
}

/** Iskele x senaryo: kurulan guc. Basliklar etkenlerin ic ice duzeyleridir. */
function iskeleTablosu(satirlar, iskeleAd) {
  const say = (i) => satirlar.filter((s) => s.sarj_kw[i]).length;
  const iskeleler = [...new Set(satirlar.flatMap((s) => Object.keys(s.sarj_kw)))].sort((a, b) => say(b) - say(a) || iskeleAd[a].localeCompare(iskeleAd[b], "tr"));
  const enb = Math.max(...satirlar.flatMap((s) => Object.values(s.sarj_kw)));
  const renk = (kw) => kw && `background:color-mix(in srgb, var(--macenta) ${Math.round((100 * kw) / enb)}%, #fff);color:${kw / enb > .6 ? "#fff" : "var(--murekkep)"}`;
  const baslik = (ad, a, yaz) => {
    const grup = [];
    for (const s of satirlar) { const v = yaz(s.secim[a]); if (grup.at(-1)?.[0] === v && grup.at(-1)[1] < ad[1]) grup.at(-1)[1]++; else grup.push([v, 1]); }
    return el("tr", {}, el("th", { scope: "row" }, ad[0]), grup.map(([v, n]) => el("th", { class: "sayi isi-h", colspan: n }, v)), el("th", { class: "sayi" }, ad[1] === 1 ? "Kaç senaryoda" : ""));
  };
  return el("table", { class: "isi iskele-isi" },
    el("thead", {}, baslik(["Sevk", 8], "sevk", (v) => (v === "E" ? "Tam elektrikli" : "Hibrit")), baslik(["Batarya", 4], "kimya", (v) => v), baslik(["Kötü hava payı", 2], "hava", (v) => "%" + v), baslik(["Birim maliyet", 1], "maliyet", (v) => (v === "M0" ? "temel" : "+%20"))),
    el("tbody", {}, iskeleler.map((i) => el("tr", {}, el("td", {}, iskeleAd[i]), satirlar.map((s) => el("td", { class: "sayi isi-h", style: renk(s.sarj_kw[i]) || null }, s.sarj_kw[i] ? sayi(s.sarj_kw[i]) : "")), hucre(`${say(i)} / ${satirlar.length}`)))),
    el("tfoot", {}, el("tr", {}, el("td", {}, "Toplam ünite"), satirlar.map((s) => hucre(s.unite, "isi-h")), hucre(""))));
}

/** ad: senaryonun okunur adi; secili: ekrandaki karar mi; yukle: karari haritada acar. */
export function senaryolarSayfasi(kap, D, { ad, secili, yukle, sinirSec }) {
  const { yillik, temel_senaryo: temelKod, iskele_ad: iskeleAd } = D.sonuclar;
  if (!yillik) return kap.append(modul("Senaryolar", aciklama("Kayıtlı sonuç yok. Üretmek için: python scripts/hafta_sonu.py --senaryolar")));
  const sinirlar = [...new Set(yillik.map((s) => s.en_fazla_unite))], sinir = D.senaryoSinir;
  const satirlar = yillik.filter((s) => s.en_fazla_unite === sinir), temel = satirlar.find((s) => s.kod === temelKod);
  const sinirAd = (n) => (n === null ? "Sınır yok" : `En fazla ${n} ünite`);
  kap.append(
    modul("Senaryo değişince ne değişiyor?",
      aciklama("Hafta içi, cumartesi ve pazar için birlikte seçilen kararlar, tüm ağ. Kalın sayı, öteki üç etken aynı kalırken görülen ortalama değişimdir; altında 8 karşılaştırmanın en küçüğü ve en büyüğü yazar."),
      el("div", { class: "guc sade", role: "radiogroup", "aria-label": "Ünite sınırı" }, sinirlar.map((n) => el("label", {}, el("input", { type: "radio", name: "senaryo-sinir", value: n ?? "yok", checked: n === sinir, onchange: () => sinirSec(n) }), el("span", {}, sinirAd(n))))),
      el("div", { class: "kaydir" }, etkenTablosu(satirlar, temel))),
    modul("16 senaryonun sonuçları", aciklama(`Kalın değerler temel senaryodan farklıdır (${ad(temel)}). Satıra tıklayınca o karar haritada açılır.${satirlar.some((s) => s.durum !== "Optimal") ? " “En çok” yazan çözümler süre sınırında durdu; maliyetleri en iyiden en çok bu kadar yüksek." : ""}`), el("div", { class: "kaydir" }, sonucTablosu(satirlar, temel, ad, secili, yukle))),
    modul("Maliyet nereden geliyor? (milyon TL/yıl)", aciklama("Karşılanamayan enerji, tam elektrikli senaryolarda modelin cezası, hibritte dizel gideridir."), el("div", { class: "kaydir" }, maliyetTablosu(satirlar, ad))),
    modul("Hangi iskeleye hangi güç kuruluyor? (kW)", aciklama("Boş hücrede ünite yok. Hiçbir senaryoda seçilmeyen iskeleler yazılmaz."), el("div", { class: "kaydir" }, iskeleTablosu(satirlar, iskeleAd))));
}
