// Hesap (batarya neye gore belirleniyor) ve Dogruluk sayfalari.
import { el, modul, sayi, yuzde, milyon, saat, SINIF, ihtiyacSeridi } from "./grafik.js";

/** Girdi formu. oran: carpan arayuzde yuzde olarak girilir. */
export const GIRDILER = [
  { ad: "guc", baslik: "Gemi sevk gücü", birim: "%", oran: true, adim: 1 },
  { ad: "otel", baslik: "Otel yükü", birim: "%", oran: true, adim: 1 },
  { ad: "us", baslik: "Hız üssü n", birim: "", adim: 0.1 },
  { ad: "batarya_maliyet", baslik: "Batarya maliyeti", birim: "%", oran: true, adim: 1 },
  { ad: "sarj_maliyet", baslik: "Şarj ünitesi maliyeti", birim: "%", oran: true, adim: 1 },
  { ad: "elektrik_tl", baslik: "Elektrik fiyatı", birim: "TL/kWh", adim: 0.1 },
  { ad: "ceza_tl", baslik: "Karşılanamayan enerji cezası", birim: "TL/kWh", adim: 1 },
  { ad: "donus_dk", baslik: "Seferler arası en kısa bekleme", birim: "dk", adim: 1 },
  { ad: "bos_seyir_nm", baslik: "En uzun boş seyir", birim: "deniz mili", adim: 0.5 },
];
const goster = (g, v) => +(g.oran ? v * 100 : v).toFixed(2);
const kisa = (x) => x.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
export const girdiOzeti = (girdi) => [...GIRDILER.filter((g) => g.ad in girdi)
  .map((g) => `${g.baslik.toLocaleLowerCase("tr").replace("üssü n", "üssü")} ${g.birim === "%" ? "%" : ""}${kisa(goster(g, girdi[g.ad]))}${g.birim && g.birim !== "%" ? " " + g.birim : ""}`), ...(girdi.gece_sarji ? ["gece şarjı maliyete dahil"] : []), ...(girdi.paylasim ? ["ünite gücü paylaşılıyor"] : [])].join(", ");

function girdiFormu(D, uygula) {
  const kutular = GIRDILER.map((g) => {
    const [varsayilan, alt, ust] = D.sonuclar.girdiler[g.ad], v = goster(g, D.girdi?.[g.ad] ?? varsayilan);
    const kapali = g.ad === "ceza_tl" && D.secim.sevk === "H";
    return [g, varsayilan, el("input", { type: "number", id: "g-" + g.ad, required: true, min: goster(g, alt), max: goster(g, ust), step: g.adim === 1 ? 1 : "any", value: v, disabled: kapali })];
  });
  const gece = el("input", { type: "checkbox", id: "g-gece", checked: !!D.girdi?.gece_sarji });
  const paylasim = el("input", { type: "checkbox", id: "g-paylasim", checked: !!D.girdi?.paylasim });
  const gonder = (e) => {
    e.preventDefault();
    const degisen = {};
    for (const [g, varsayilan, k] of kutular) if (!k.disabled && +k.value !== goster(g, varsayilan)) degisen[g.ad] = g.oran ? +k.value / 100 : +k.value;
    if (gece.checked) degisen.gece_sarji = true;
    if (paylasim.checked) degisen.paylasim = true;
    uygula(Object.keys(degisen).length ? degisen : undefined);
  };
  return modul("Model girdileri",
    el("p", { class: "aciklama" }, "Değişiklik bütün sayfalara uygulanır, yerleşim aynı kalır. %100 kayıtlı sonuçlardaki sentetik değerdir."),
    el("form", { class: "girdiler", onsubmit: gonder },
      kutular.map(([g, , k]) => el("label", {}, el("span", {}, g.baslik, g.birim && el("small", {}, ` ${g.birim}`)), k)),
      el("label", { class: "onay" }, gece, el("span", {}, "Gece şarjının elektriğini maliyete kat")),
      el("label", { class: "onay" }, paylasim, el("span", {}, "Gemiler iskeledeki ünitelerin gücünü paylaşsın")),
      D.secim.sevk === "H" && el("p", { class: "aciklama" }, "Hibritte ceza yerine dizel maliyeti kullanılır."),
      el("div", { class: "dugmeler" }, el("button", { class: "dugme ana", id: "g-hesapla", disabled: !!D.cozum }, "Hesapla"),
        el("button", { type: "button", class: "dugme", id: "g-sifirla", disabled: !D.girdi || !!D.cozum, onclick: () => uygula(undefined) }, "Varsayılana dön"))));
}

const adim = (baslik, formul, aciklama) => el("li", {}, el("h3", {}, baslik), el("p", { class: "formul" }, formul), el("p", { class: "aciklama" }, aciklama));

function adimlar(D, k, h) {
  const b = h.ornek_bacak, [alt, ust] = D.hesap.soc, net = h.harcanan_kwh - h.sarj_kwh, us = kisa(b.us);
  const yol = (x) => `${D.ad[x.kalkis]}–${D.ad[x.varis]} (${saat(x.t0)}–${saat(x.t1)})`;
  return el("ol", { class: "adimlar" },
    adim("Seyir hızı", `${sayi(b.mesafe_nm, 2)} deniz mili, ${b.sure_dk} dk → ${sayi(b.seyir_kn, 1)} knot`,
      `${h.gemi} gemisinin en çok enerji harcayan bacağı: ${yol(b)}. Hız, manevra ve hızlanma payı düşülünce tarifeye yetişecek kadar seçilir.${b.hiz_siniri ? " Bu bacakta sınıfın hız sınırına ulaşıldı." : ""}`),
    adim("Sevk gücü", [`${sayi(b.p_ref_kw)} × (${sayi(b.seyir_kn, 1)} / ${sayi(b.v_ref_kn)})`, el("sup", {}, us), ` = ${sayi(b.seyir_kw)} kW`],
      `Güç, hızın n = ${us} kuvvetiyle artar. ${sayi(b.p_ref_kw)} kW, ${SINIF[k].toLocaleLowerCase("tr")} sınıfın ${sayi(b.v_ref_kn)} knottaki sentetik gücüdür.`),
    adim("Bacağın enerjisi", `(${sayi(b.mekanik_kwh, 1)} / ${sayi(b.verim, 2)} + ${sayi(b.otel_kwh, 1)}) × ${sayi(1 + b.hava_payi, 2)} = ${sayi(b.enerji_kwh, 1)} kWh`,
      `${sayi(b.mekanik_kwh, 1)} kWh, gücün hız profili boyunca toplamıdır. Sevk verimine bölünür, otel yükü ve ${yuzde(100 * b.hava_payi)} kötü hava payı eklenir.`),
    adim("Gün boyu denge", `${sayi(h.harcanan_kwh)} − ${sayi(h.sarj_kwh)} = ${sayi(net)} kWh`,
      `Batarya en düşük düzeye ${D.ad[h.kritik.varis]} varışında iner (saat ${saat(h.kritik.t1)}). O ana kadar ${h.kritik.sira + 1} bacakta ${sayi(h.harcanan_kwh)} kWh harcanır, beklemelerde ${sayi(h.sarj_kwh)} kWh şarj edilir.`),
    adim("Gereken kapasite", `${sayi(net)} / (${sayi(ust, 2)} − ${sayi(alt, 2)}) = ${sayi(h.gereken_kwh)} kWh`,
      `Bataryanın yalnızca ${yuzde(100 * alt)}–${sayi(100 * ust)} arası kullanılır. Şarj hızı kapasiteye de bağlı olduğundan bu değer yinelemeli aranır.`),
    adim("Kapasite düzeyi", h.yeten_duzey ? `${sayi(h.gereken_kwh)} → ${sayi(h.yeten_duzey)} kWh` : `${sayi(h.gereken_kwh)} > ${sayi(h.ust_sinir_kwh)} kWh`,
      h.yeten_duzey ? `Sınıftaki bütün gemilere aynı batarya takılır, bu yüzden bir üst düzeye çıkılır.${h.yeten_duzey === h.ust_sinir_kwh ? " Bu, sınıfın fiziksel üst sınırıdır." : ""}`
        : "Sınıfın fiziksel üst sınırı bu yerleşimde yetmiyor. Daha çok ya da daha güçlü şarj ünitesi gerekir."));
}

export function hesapSayfasi(kap, D, { sinifSec, kararDegis, gemiSec, uygula }) {
  const siniflar = D.bilgi.siniflar.map((k) => k.id), k = siniflar.includes(D.sinif) ? D.sinif : siniflar[0];
  const h = D.hesap.siniflar[k], secili = D.karar.batarya_kwh[k], enAz = Math.min(...h.duzeyler.map((d) => d.Z_tl));
  const yetmeyen = h.gemiler.filter((g) => g.gereken_kwh > secili + 0.1).length;
  const grafik = el("div", { class: "grafik" });
  const secici = el("div", { class: "guc sade", role: "radiogroup", "aria-label": "Gemi sınıfı" }, siniflar.map((s) =>
    el("label", {}, el("input", { type: "radio", name: "hesap-sinif", value: s, checked: s === k, onchange: () => sinifSec(s) }), el("span", {}, SINIF[s]))));
  const ozet = modul("Bataryayı en çok enerji isteyen gemi belirler", secici,
    el("p", { class: "sonuc-cumle" }, `${SINIF[k]} sınıfta ${h.gemi} gemisi en az `, el("b", {}, `${sayi(h.gereken_kwh)} kWh`), " istiyor. Seçili batarya ", el("b", {}, `${sayi(secili)} kWh`),
      yetmeyen ? el("span", { class: "eksik" }, `, ${yetmeyen} gemiye yetmiyor.`) : ", bütün gemilere yetiyor."),
    grafik);
  const tablo = modul("Diğer kapasiteler ne olurdu?",
    el("p", { class: "aciklama" }, "Şarj üniteleri ve diğer sınıfların bataryası aynı kalırsa. Satıra tıklayınca o kapasite seçilir."),
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Batarya, kWh"), ...["Yetmeyen gemi", "Yetmeyen, kWh/gün", "Batarya, milyon TL/yıl", "Toplam, milyon TL/yıl"].map((x) => el("th", { class: "sayi" }, x)))),
      el("tbody", {}, h.duzeyler.map((d) => {
        const sec = () => kararDegis({ batarya_kwh: { ...D.karar.batarya_kwh, [k]: d.kwh } });
        return el("tr", { class: "tikla" + (d.kwh === secili ? " secili" : ""), onclick: sec },
          el("td", {}, el("button", { type: "button", class: "baglanti", id: "d-" + d.kwh, "aria-pressed": String(d.kwh === secili) }, sayi(d.kwh)), d.Z_tl === enAz && el("small", { class: "ek" }, "en düşük maliyet")),
          el("td", { class: "sayi" + (d.yetmeyen_gemi ? " eksik" : "") }, d.yetmeyen_gemi || "–"), el("td", { class: "sayi" }, d.yetmeyen_gemi ? sayi(d.eksik_kwh_gun) : "–"),
          el("td", { class: "sayi" }, milyon(d.batarya_tl)), el("td", { class: "sayi" }, milyon(d.Z_tl)));
      }))),
    el("p", { class: "aciklama alt" }, D.secim.sevk === "E" ? "Küçük bataryada toplam maliyet, yetmeyen enerjiye uygulanan ceza yüzünden büyür. Büyük bataryada ise yatırım artar. MILP bu dengeyi bütün sınıflar ve iskeleler için birlikte kurar."
      : "Hibritte yetmeyen enerjiyi dizel tamamlar. Bu yüzden en ucuz batarya, bütün gemilere yeten batarya olmayabilir."));
  if (D.girdi?.paylasim) ozet.append(el("p", { class: "aciklama alt" }, "Gereken kapasite, gemi üniteyi tek başına kullanıyormuş gibi bulunur. Paylaşımın etkisi “Diğer kapasiteler” tablosundadır."));
  kap.append(ozet, el("div", { class: "yerlesim" }, el("div", { class: "yerlesim-yan tek" }, modul("Adım adım hesap", adimlar(D, k, h)), tablo), girdiFormu(D, uygula)));
  ihtiyacSeridi(grafik, h.gemiler, { sinif: k, duzeyler: h.duzeyler.map((d) => d.kwh), secili, sec: gemiSec });
}

// ---- Dogruluk --------------------------------------------------------------------------
const isaret = (v, enb) => el("div", { class: "sapma" }, el("i", { class: Math.abs(v) > enb && "tasan", style: `${v < 0 ? "right" : "left"}:50%;width:${50 * Math.min(1, Math.abs(v) / enb)}%` }));
const isaretli = (v, n = 1) => (Math.abs(v) < 0.05 ? "aynı" : (v > 0 ? "+" : "−") + yuzde(Math.abs(v), n));

function geceSinamasi({ kayitli: a, gece_dahil: b }) {
  const toplam = (x) => x.yatirim_ve_ceza_tl + x.gun_ici_tl + x.gece_tl;
  const degisen = [a.unite !== b.unite && `ünite sayısı ${a.unite} yerine ${b.unite}`,
    ...Object.keys(SINIF).map((k) => a.batarya_kwh[k] !== b.batarya_kwh[k] && `${SINIF[k].toLocaleLowerCase("tr")} sınıf bataryası ${sayi(a.batarya_kwh[k])} yerine ${sayi(b.batarya_kwh[k])} kWh`)].filter(Boolean);
  return [false, "Gece şarjı", `Maliyet, önerideki (Ek 2) gibi yalnızca gün içi şarjın elektriğini sayar. Gece şarjının ${milyon(a.gece_tl)} milyon TL/yıl elektriği toplamda yoktur. `
    + (degisen.length ? `Sayılsaydı ${degisen.join(", ")} olur, toplam ${milyon(toplam(a) - toplam(b))} milyon TL/yıl düşerdi.` : "Sayılsaydı yerleşim ve bataryalar değişmezdi.") + " Hesap sayfasındaki girdilerden açılabilir."];
}

function sinamalar({ dogrulama: d, ga, dayaniklilik: dy }) {
  const gercek = d.en_iyilik.filter((e) => e.ag[0] !== "T"), test = d.en_iyilik.filter((e) => e.ag[0] === "T");
  const AD = { MERKEZ: "Merkez", HALIC: "Haliç" }, m = d.enerji;
  const ort = (a) => { const f = ga.filter((x) => x.ag === a && x.yontem === "GA-ihtiyac").map((x) => x.fark_pct); return f.reduce((x, y) => x + y, 0) / f.length; };
  const ayni = (e) => Math.abs(e.fark_pct) < 1e-3;
  return [
    ...gercek.map((e) => [ayni(e), `En iyi çözüm, ${AD[e.ag]} ağı`, `${sayi(e.secenek)} seçeneğin ${e.en_fazla_unite == null ? "tamamı" : `(en çok ${e.en_fazla_unite} ünite) tamamı`} denendi. En ucuzu ${milyon(e.Z_deneme)} milyon TL, MILP ${ayni(e) ? "aynı sonucu" : milyon(e.Z_milp) + " milyon TL"} buldu.`]),
    [test.every(ayni), "En iyi çözüm, test ağları", `${test.length} ağın her birinde ${sayi(test[0].secenek)} seçenek denendi, MILP ${test.filter(ayni).length} ağda aynı sonucu buldu.`],
    [d.kisit_denetimi.gecen === d.kisit_denetimi.cozum, "Kısıt denetimi", `Kayıtlı ${sayi(d.kisit_denetimi.cozum)} çözümün ${sayi(d.kisit_denetimi.gecen)} tanesi yedi kısıtı ayrı bir kodla yeniden sağladı.`],
    [ort("TUM_AG") < 5, "Genetik algoritma", `Tüm ağda MILP'e ortalama fark ${yuzde(ort("TUM_AG"), 2)}. Hedef %5'in altı.`],
    [m.ek5.every((x) => Math.abs(x.hesaplanan - x.beklenen) / x.beklenen < 0.005), "Enerji hesabı, elle örnek", `Önerideki 400 kW, 20 dakika örneğinin ${m.ek5.length} değeri de tutuyor (${m.ek5.map((x) => `${kisa(x.beklenen)} ${x.birim}`).join(", ")}).`],
    [Math.abs(m.adim_fark_pct) < 1, "Hız profili adımı", `10 saniye yerine 1 saniyelik adım, günlük enerjiyi ${yuzde(Math.abs(m.adim_fark_pct), 2)} değiştiriyor.`],
    [false, "Tarifedeki hız", `${sayi(m.bacak)} bacağın ${sayi(m.hiz_sinirinda)} tanesinde (${yuzde((100 * m.hiz_sinirinda) / m.bacak)}) gemi sınıfın en yüksek hızıyla bile tarifeye yetişmiyor. Bu bacaklarda enerji olduğundan düşük hesaplanır.`],
    geceSinamasi(d.gece_sarji),
    ...(dy ? [[false, "Paylaşılan ünite", `Model şarj gücünü gemi başına sınırlar, aynı iskeledeki gemilerin üniteyi paylaştığını hesaba katmaz. Kayıtlı çözümde tek ünite paylaşılırsa elektrikli sefer en çok ${yuzde(dy.paylasim.tek_unite.Re_pct)} olur. Paylaşım, Hesap sayfasındaki girdilerden modele katılabilir.`]] : []),
    ...d.makulluk.map((g) => [Math.abs(g.fark_pct) <= 20, `Sentetik güç, ${SINIF[g.sinif].toLocaleLowerCase("tr")} sınıf`,
      `${sayi(g.hiz_kn)} knotta ${sayi(g.model_kw)} kW. Şehir Hatları'nın ${g.yolcu[0] === g.yolcu[1] ? sayi(g.yolcu[0]) : `${sayi(g.yolcu[0])}–${sayi(g.yolcu[1])}`} yolculuk ${g.gemi} gemisi için yayımladığı toplam makine gücü ${sayi(g.yayin_kw)} kW. Sentetik değer ${yuzde(Math.abs(g.fark_pct), 0)} ${g.fark_pct > 0 ? "yüksek" : "düşük"}.`]),
  ];
}

export function dogrulukSayfasi(kap, D) {
  const s = D.sonuclar, du = s.duyarlilik;
  if (s.dogrulama) kap.append(modul("Algoritma ne kadar doğru?",
    el("p", { class: "aciklama" }, "Eniyileme doğru çalışıyor: verilen girdiler için en ucuz çözümü buluyor. Girdilerin kendisi ise sentetik; enerji modelinin gerçek hatası ancak AIS kaydı ya da gemi yakıt verisiyle ölçülebilir."),
    el("table", { class: "sinama" }, el("thead", {}, el("tr", {}, ["Sınama", "Sonuç", "Ayrıntı"].map((x) => el("th", {}, x)))),
      el("tbody", {}, sinamalar(s).map(([ok, ad, metin]) => el("tr", {}, el("td", {}, ad), el("td", { class: ok ? "gecti" : "fark-var" }, ok ? "✓ Geçti" : "! Fark var"), el("td", {}, metin)))))));
  if (!du.length) return;
  const temel = du[0], fark = (r) => (100 * (r.Z_tl - temel.Z_tl)) / temel.Z_tl, enb = Math.max(...du.map((r) => Math.abs(fark(r))).filter((x) => x < 100));   // tek uc deger digerlerini ezmesin
  const siniflar = Object.keys(SINIF);
  kap.append(modul("Girdiler değişince sonuç ne kadar değişiyor?",
    el("p", { class: "aciklama" }, `Her satırda tek girdi değiştirilip tüm ağ MILP ile yeniden çözüldü. Temel maliyet ${milyon(temel.Z_tl)} milyon TL/yıl. Son sütun, temel çözümün ünite ve bataryaları değiştirilmezse elektrikli yapılabilen seferleri gösterir.`),
    du.some((r) => fark(r) > enb) && el("p", { class: "aciklama" }, "Beklemeler kısalınca daha az gemi daha çok sefer yapar. 1 dk durumunda en büyük batarya bile üç gemiye yetmez, artışın çoğu bu yüzden ödenen cezadır. Çubuğu ölçeğe sığmaz, ok ucuyla kesildi."),
    el("div", { class: "kaydir" }, el("table", { class: "duyarlilik" }, el("thead", {}, el("tr", {}, el("th", {}, "Girdi"), el("th", {}, "Değer"), el("th", { colspan: 2 }, "Maliyet farkı"),
      ...siniflar.map((k) => el("th", { class: "sayi" }, `${SINIF[k]}, kWh`)), ...["Ünite", "Gemi", "Elektrikli sefer", "Temel kararla"].map((x) => el("th", { class: "sayi" }, x)))),
      el("tbody", {}, du.map((r, i) => el("tr", {}, el("td", {}, du[i - 1]?.grup === r.grup ? "" : r.grup), el("td", {}, i ? r.durum : "", r.cozum !== "en iyi" && el("small", { class: "ek" }, "en iyi olduğu kanıtlanmadı")),
        el("td", {}, isaret(fark(r), enb)), el("td", { class: "sayi" }, i ? isaretli(fark(r)) : "–"),
        ...siniflar.map((k) => el("td", { class: "sayi" + (r.batarya_kwh[k] !== temel.batarya_kwh[k] ? " degisti" : "") }, sayi(r.batarya_kwh[k]))),
        el("td", { class: "sayi" + (r.unite !== temel.unite ? " degisti" : "") }, r.unite), el("td", { class: "sayi" + (r.gemi !== temel.gemi ? " degisti" : "") }, r.gemi),
        el("td", { class: "sayi" }, yuzde(r.Re_pct, 2)), el("td", { class: "sayi" }, yuzde(r.Re_temel_karar_pct, 2)))))))));

  const say = {};
  for (const r of du) for (const [i, kw] of Object.entries(r.sarj_kw)) (say[i] ??= []).push(kw);
  const sirali = Object.entries(say).sort((a, b) => b[1].length - a[1].length || s.iskele_ad[a[0]].localeCompare(s.iskele_ad[b[0]], "tr"));
  kap.append(modul("Şarj iskelesi öncelik listesi",
    el("p", { class: "aciklama" }, `Yukarıdaki ${du.length} çözümün kaçında iskeleye ünite kuruldu. Sık seçilen iskele, girdilerdeki belirsizlikten az etkilenir; sayı bir olasılık değildir. Eş maliyetli birden çok çözüm vardır: Kınalıada ile Maltepe birbirinin yerine geçebilir.`),
    el("table", { class: "oncelik" }, el("thead", {}, el("tr", {}, el("th", {}, "İskele"), el("th", { colspan: 2 }, "Seçildiği çözüm"), el("th", {}, "Seçilen güçler, kW"))),
      el("tbody", {}, sirali.map(([i, kw]) => el("tr", {}, el("td", {}, s.iskele_ad[i]), el("td", {}, el("div", { class: "pay" }, el("i", { style: `width:${(100 * kw.length) / du.length}%` }))),
        el("td", { class: "sayi" }, `${kw.length} / ${du.length}`), el("td", {}, [...new Set(kw)].sort((a, b) => a - b).map((x) => `${sayi(x)} (${kw.filter((y) => y === x).length})`).join(", "))))))));
}
