// Veriler sayfasi: projedeki butun veri setleri, gercek/sentetik etiketiyle.
import { el, modul, sayi } from "./grafik.js";

const ETIKET = { gercek: "Gerçek veri", sentetik: "Sentetik veri", karma: "Karma: gerçek ve sentetik", hesap: "Model sonucu" };
const KISA = { gercek: "gerçek", sentetik: "sentetik", karma: "karma", hesap: "sonuç" };
const durum = { id: "gemiler", ara: "", sirala: "", azalan: false, sayfa: 0 };
let liste = null, sira = 0;

const etiket = (d, metin) => el("span", { class: "veri-etiket " + d }, metin);
const hucre = (v, s) => (v == null || v === "" ? "–" : s.basamak == null ? String(v) : sayi(v, s.basamak));

/** satirSec: { veri seti: satir -> tiklama islevi ya da null } */
export async function verilerSayfasi(kap, api, dene, satirSec) {
  const menu = el("section", { class: "modul veri-menu", "aria-label": "Veri setleri" }), detay = el("section", { class: "modul veri-detay" }, el("p", { class: "aciklama" }, "Yükleniyor…"));
  kap.append(el("div", { class: "veriler" }, menu, detay));
  liste ??= await api("veriler");
  if (!detay.isConnected) return;

  const menuCiz = () => menu.replaceChildren(...liste.map((v) => el("button", { type: "button", "aria-current": v.id === durum.id && "true", onclick: () => { Object.assign(durum, { id: v.id, ara: "", sirala: "", azalan: false, sayfa: 0 }); menuCiz(); kur(); menu.querySelector("[aria-current]").focus(); } },
    el("span", {}, v.ad), el("small", {}, `${sayi(v.satir)} satır, `, el("b", { class: v.durum }, KISA[v.durum])))));

  const getir = async () => {
    const no = ++sira;
    const r = await api(`veri/${durum.id}?${new URLSearchParams({ ara: durum.ara, sirala: durum.sirala, azalan: durum.azalan, sayfa: durum.sayfa })}`);
    return no === sira && detay.isConnected ? r : null;
  };

  const kur = dene(async () => {
    const r = await getir();
    if (!r) return;
    const govde = el("div", { class: "kaydir", tabindex: 0, role: "region", "aria-label": `${r.ad} tablosu` }), alt = el("div", { class: "sayfalama", "aria-live": "polite" });
    let bekle;
    const ara = el("input", { type: "search", id: "veri-ara", value: durum.ara, placeholder: "Tabloda ara", "aria-label": "Tabloda ara", oninput: (e) => { clearTimeout(bekle); durum.ara = e.target.value; durum.sayfa = 0; bekle = setTimeout(yenile, 200); } });
    const yenile = dene(async () => { const y = await getir(); if (y) tablo(y); });
    const tablo = (y) => {
      govde.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, y.sutunlar.map((s) => {
        const secili = durum.sirala === s.ad;
        return el("th", { class: s.basamak != null && "sayi", "aria-sort": secili && (durum.azalan ? "descending" : "ascending") },
          el("button", { type: "button", onclick: async () => { durum.azalan = secili && !durum.azalan; durum.sirala = s.ad; durum.sayfa = 0; await yenile(); govde.querySelector("[aria-sort] button")?.focus(); } },
            s.baslik, secili && (durum.azalan ? " ↓" : " ↑")), s.kaynak && el("small", { class: s.kaynak }, KISA[s.kaynak]));
      }))), el("tbody", {}, y.satirlar.map((satir) => {
        const git = satirSec[y.id]?.(satir);
        return el("tr", { class: git && "tikla", onclick: git }, satir.map((v, i) => el("td", { class: y.sutunlar[i].basamak != null && "sayi" }, git && !i ? el("button", { type: "button", class: "baglanti" }, hucre(v, y.sutunlar[i])) : hucre(v, y.sutunlar[i]))));
      }))));
      govde.scrollTop = 0;
      const bas = y.sayfa * y.sayfa_satir, son = Math.min(y.toplam, bas + y.sayfa_satir);
      const git = (n) => async () => { durum.sayfa = n; await yenile(); };
      alt.replaceChildren(el("span", {}, y.toplam ? `${sayi(y.toplam)} satırdan ${sayi(bas + 1)}–${sayi(son)} arası` : `“${durum.ara}” için sonuç yok.`),
        ...(y.toplam > y.sayfa_satir ? [el("button", { type: "button", class: "dugme", disabled: !y.sayfa, onclick: git(y.sayfa - 1) }, "Önceki"), el("button", { type: "button", class: "dugme", disabled: son >= y.toplam, onclick: git(y.sayfa + 1) }, "Sonraki")] : []));
    };
    detay.replaceChildren(el("h2", {}, r.ad), etiket(r.durum, ETIKET[r.durum]), el("p", { class: "aciklama" }, r.aciklama), el("p", { class: "aciklama kaynak" }, "Kaynak: " + r.kaynak),
      el("div", { class: "veri-arac" }, ara, el("a", { class: "dugme", href: `api/veri/${r.id}/csv`, download: "" }, "Tümünü indir (CSV)")), govde, alt);
    tablo(r);
  });
  menuCiz();
  await kur();
}
