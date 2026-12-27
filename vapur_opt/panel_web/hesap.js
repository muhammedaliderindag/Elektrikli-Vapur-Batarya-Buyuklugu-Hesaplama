// Hesap (batarya neye gore belirleniyor) ve Dogruluk sayfalari.
import { el, modul, sayi, yuzde, milyon, saat, SINIF, ihtiyacSeridi } from "./grafik.js";
import { bas, hucre, aciklama } from "./dayaniklilik.js";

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
  { ad: "baglanti_dk", baslik: "Şarja bağlanma ve ayrılma", birim: "dk", adim: 1 },
  { ad: "bos_seyir_nm", baslik: "En uzun boş seyir", birim: "deniz mili", adim: 0.5 },
  { ad: "gece_saat", baslik: "İskelede gece şarj süresi", birim: "saat", adim: 0.5 },
];
const goster = (g, v) => +(g.oran ? v * 100 : v).toFixed(2);
const kisa = (x) => x.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
export const girdiOzeti = (girdi) => [...GIRDILER.filter((g) => g.ad in girdi)
  .map((g) => `${g.baslik.toLocaleLowerCase("tr").replace("üssü n", "üssü")} ${g.birim === "%" ? "%" : ""}${kisa(goster(g, girdi[g.ad]))}${g.birim && g.birim !== "%" ? " " + g.birim : ""}`), ...(girdi.gece_sarji === false ? ["gece şarjı maliyete katılmıyor"] : []), ...(girdi.gece_yeri === false ? ["gemi her iskelede geceleyip doluyor"] : []), ...(girdi.gece_devir === false ? ["gemi sabah kendi seferine dönüyor"] : []), ...(girdi.batarya_omru === false ? ["batarya ömrü hep 10 yıl"] : []), ...(girdi.bekleme_oteli === false ? ["iskelede otel yükü yok"] : []), ...(girdi.paylasim ? ["ünite gücü paylaşılıyor"] : [])].join(", ");

function girdiFormu(D, uygula) {
  const kutular = GIRDILER.map((g) => {
    const [varsayilan, alt, ust] = D.sonuclar.girdiler[g.ad], v = goster(g, D.girdi?.[g.ad] ?? varsayilan);
    const kapali = g.ad === "ceza_tl" && D.secim.sevk === "H";
    return [g, varsayilan, el("input", { type: "number", id: "g-" + g.ad, required: true, min: goster(g, alt), max: goster(g, ust), step: g.adim === 1 ? 1 : "any", value: v, disabled: kapali })];
  });
  const gece = el("input", { type: "checkbox", id: "g-gece", checked: D.girdi?.gece_sarji ?? true });
  const geceYeri = el("input", { type: "checkbox", id: "g-gece-yeri", checked: D.girdi?.gece_yeri ?? true });
  const devir = el("input", { type: "checkbox", id: "g-gece-devir", checked: D.girdi?.gece_devir ?? true });
  const omur = el("input", { type: "checkbox", id: "g-omur", checked: D.girdi?.batarya_omru ?? true });
  const otel = el("input", { type: "checkbox", id: "g-bekleme-oteli", checked: D.girdi?.bekleme_oteli ?? true });
  const paylasim = el("input", { type: "checkbox", id: "g-paylasim", checked: !!D.girdi?.paylasim });
  const gonder = (e) => {
    e.preventDefault();
    const degisen = {};
    for (const [g, varsayilan, k] of kutular) if (!k.disabled && +k.value !== goster(g, varsayilan)) degisen[g.ad] = g.oran ? +k.value / 100 : +k.value;
    if (!gece.checked) degisen.gece_sarji = false;
    if (!geceYeri.checked) degisen.gece_yeri = false;
    if (!devir.checked) degisen.gece_devir = false;
    if (!omur.checked) degisen.batarya_omru = false;
    if (!otel.checked) degisen.bekleme_oteli = false;
    if (paylasim.checked) degisen.paylasim = true;
    uygula(Object.keys(degisen).length ? degisen : undefined);
  };
  return modul("Model girdileri",
    el("p", { class: "aciklama" }, "Değişiklik bütün sayfalara uygulanır, yerleşim aynı kalır. %100 kayıtlı sonuçlardaki değerdir."),
    el("form", { class: "girdiler", onsubmit: gonder },
      kutular.map(([g, , k]) => el("label", {}, el("span", {}, g.baslik, g.birim && el("small", {}, ` ${g.birim}`)), k)),
      el("label", { class: "onay" }, gece, el("span", {}, "Gece şarjının elektriğini maliyete kat")),
      el("label", { class: "onay" }, geceYeri, el("span", {}, "Gemi yalnızca üniteli iskelede gecelesin ", el("small", {}, "(gece elektriği maliyete katılıyorsa)"))),
      el("label", { class: "onay" }, devir, el("span", {}, "Gemiler sabah birbirinin seferini devralabilsin")),
      el("label", { class: "onay" }, omur, el("span", {}, "Batarya ömrü kullanıma göre kısalsın")),
      el("label", { class: "onay" }, otel, el("span", {}, "İskelede beklerken de otel yükü çekilsin")),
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
      `${h.gemi} gemisinin en çok enerji harcayan bacağı: ${yol(b)}. Hız, manevra ve hızlanma payı düşülünce tarifeye yetişecek kadar seçilir.${b.hiz_siniri ? " Bu bacakta sınıfın hız sınırına ulaşıldı; gemi tarifeden biraz geç varır." : ""}`),
    adim("Sevk gücü", [`${sayi(b.p_ref_kw)} × (${sayi(b.seyir_kn, 1)} / ${sayi(b.v_ref_kn)})`, el("sup", {}, us), ` = ${sayi(b.seyir_kw)} kW`],
      `Güç, hızın n = ${us} kuvvetiyle artar. ${sayi(b.p_ref_kw)} kW, ${SINIF[k].toLocaleLowerCase("tr")} sınıfın ${sayi(b.v_ref_kn)} knottaki sentetik gücüdür.`),
    adim("Bacağın enerjisi", `(${sayi(b.mekanik_kwh, 1)} / ${sayi(b.verim, 2)} + ${sayi(b.otel_kwh, 1)}) × ${sayi(1 + b.hava_payi, 2)} = ${sayi(b.enerji_kwh, 1)} kWh`,
      `${sayi(b.mekanik_kwh, 1)} kWh, gücün hız profili boyunca toplamıdır. Sevk verimine bölünür, otel yükü ve ${yuzde(100 * b.hava_payi)} kötü hava payı eklenir.${b.iskele_kwh ? ` Varıştan sonra iskelede beklerken çekilen ${sayi(b.iskele_kwh, 1)} kWh ayrıca sayılır; o iskelede ünite varsa şarj sırasında karşılanır.` : ""}`),
    adim("Gün boyu denge", `${sayi(h.harcanan_kwh)} − ${sayi(h.sarj_kwh)} = ${sayi(net)} kWh`,
      `Batarya en düşük düzeye ${h.aksam ? "akşam geceleyeceği iskeleye varınca iner" : `${D.ad[h.kritik.varis]} varışında iner (saat ${saat(h.kritik.t1)})`}. O ana kadar ${h.kritik.sira + 1} bacakta${h.gece_yolu_kwh ? ", gece iskelesinin yolunda" : ""} ve aradaki beklemelerde ${sayi(h.harcanan_kwh)} kWh harcanır, ${sayi(h.sarj_kwh)} kWh şarj edilir.`),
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
  const y = [...D.sonuc.yapilamayan].sort((a, b) => a.t0 - b.t0);
  const seferler = modul("Bataryayla yapılamayan seferler", !y.length ? aciklama("Seçili günde bütün yolculu seferler bataryayla yapılabiliyor.") : [
    aciklama(`${sayi(y.length)} bacakta batarya ${D.secim.sevk === "H" ? "yetmiyor, eksik enerjiyi dizel tamamlıyor" : "yetmiyor"}. Neden sütunu, tek başına değişse o bacağı elektrikli yapacak şeyleri yazar: sınıfın en büyük bataryası, her iskelede en güçlü ünite ya da üniteli iskelelerde bataryayı dolduracak kadar uzun bekleme.`),
    el("div", { class: "kaydir uzun" }, el("table", {}, bas(["Saat"], ["Hat"], ["Kalkış"], ["Varış"], ["Gemi"], ["Eksik, kWh", 1], ["Neden"]),
      el("tbody", {}, y.map((r) => el("tr", {}, el("td", {}, saat(r.t0)), el("td", {}, r.hat), el("td", {}, D.ad[r.kalkis]), el("td", {}, D.ad[r.varis]), el("td", {}, r.gemi), hucre(sayi(r.eksik_kwh, r.eksik_kwh < 10 ? 1 : 0)), el("td", {}, r.nedenler.join(", ") || "Birden çok neden birlikte"))))))]);
  kap.append(ozet, el("div", { class: "yerlesim" }, el("div", { class: "yerlesim-yan tek" }, modul("Adım adım hesap", adimlar(D, k, h)), tablo), girdiFormu(D, uygula)), seferler);
  ihtiyacSeridi(grafik, h.gemiler, { sinif: k, duzeyler: h.duzeyler.map((d) => d.kwh), secili, sec: gemiSec });
}

// ---- Dogruluk --------------------------------------------------------------------------
const isaret = (v, enb) => el("div", { class: "sapma" }, el("i", { class: Math.abs(v) > enb && "tasan", style: `${v < 0 ? "right" : "left"}:50%;width:${50 * Math.min(1, Math.abs(v) / enb)}%` }));
const isaretli = (v, n = 1) => (Math.abs(v) < 0.05 ? "aynı" : (v > 0 ? "+" : "−") + yuzde(Math.abs(v), n));

/** Oneri Ek 2 modelinden temel modele: her satir bir oncekine tek bir duzeltme ekler. */
function modelFarki(adimlar) {
  return modul("Önerideki modelden farkı ne?",
    aciklama("Temel model, önerideki (Ek 2) modele beş düzeltme ekler: gece şarjının elektriği, iskelede çekilen otel yükü, şarja bağlanma süresi, gece şarjının yeri ile gücü ve kullanıma bağlı batarya ömrü. Her satır bir öncekine tek düzeltme ekleyip tüm ağı yeniden çözer; veriler ve fiyatlar aynıdır."),
    el("div", { class: "kaydir" }, el("table", {}, bas(["Model"], ["Maliyet, milyon TL/yıl", 1], ...Object.values(SINIF).map((x) => [`${x}, kWh`, 1]), ["Ünite", 1], ["Elektrikli sefer", 1]),
      el("tbody", {}, adimlar.map((a) => el("tr", {}, el("td", {}, a.ad, a.durum !== "Optimal" && el("small", { class: "ek" }, `en iyiden en çok ${yuzde(a.kanit_farki_pct, 2)} pahalı`)), hucre(milyon(a.Z_tl)),
        ...Object.keys(SINIF).map((k) => hucre(sayi(a.batarya_kwh[k]))), hucre(a.unite), hucre(yuzde(a.Re_pct, 2))))))));
}

function sinamalar({ dogrulama: d, ga, dayaniklilik: dy }) {
  const gercek = d.en_iyilik.filter((e) => e.ag[0] !== "T"), test = d.en_iyilik.filter((e) => e.ag[0] === "T");
  const AD = { MERKEZ: "Merkez", HALIC: "Haliç", ADALAR: "Adalar" }, m = d.enerji;
  const ort = (a) => { const f = ga.filter((x) => x.ag === a && x.yontem === "GA-ihtiyac").map((x) => x.fark_pct); return f.reduce((x, y) => x + y, 0) / f.length; };
  const altAg = Math.max(...Object.keys(AD).map(ort)), enKotu = Math.max(...ga.filter((x) => x.ag === "TUM_AG").map((x) => x.fark_pct));
  const paylasimsiz = d.gun_tipleri.gunler.find((g) => g.gun === "hafta_ici").Re_pct;
  const ayni = (e) => Math.abs(e.fark_pct) < 1e-3 && Math.abs(e.fark_cbc_pct) < 1e-3;
  return [
    ...gercek.map((e) => [ayni(e), `En iyi çözüm, ${AD[e.ag]} ağı`, `${sayi(e.secenek)} seçeneğin ${e.en_fazla_unite == null ? "tamamı" : `(en çok ${e.en_fazla_unite} ünite) tamamı`} denendi. En ucuzu ${milyon(e.Z_deneme)} milyon TL, MILP ${ayni(e) ? "iki ayrı çözücüyle (HiGHS, CBC) aynı sonucu" : `HiGHS ile ${milyon(e.Z_milp)}, CBC ile ${milyon(e.Z_cbc)} milyon TL`} buldu.`]),
    [test.every(ayni), "En iyi çözüm, test ağları", `${test.length} ağın her birinde ${sayi(test[0].secenek)} seçenek denendi, MILP ${test.filter(ayni).length} ağda aynı sonucu buldu.`],
    [d.kisit_denetimi.gecen === d.kisit_denetimi.cozum, "Kısıt denetimi", `Kayıtlı ${sayi(d.kisit_denetimi.cozum)} çözüm, kararlarından yeniden hesaplandı. ${sayi(d.kisit_denetimi.gecen)} tanesinde maliyet ve elektrikli sefer aynı çıktı, bütün kısıtlar sağlandı.`],
    [altAg < 5, "Genetik algoritma", `MILP'e ortalama fark alt ağlarda en çok ${yuzde(altAg, 2)}, tüm ağda ${yuzde(ort("TUM_AG"), 2)}. Önerideki hedef, alt ağlarda ortalamanın %5'in altında kalması. Tek bir çalıştırma tüm ağda ${yuzde(enKotu, 1)} farka kadar çıkabiliyor.`],
    [m.ek5.every((x) => Math.abs(x.hesaplanan - x.beklenen) / x.beklenen < 0.005), "Enerji hesabı, elle örnek", `Önerideki 400 kW, 20 dakika örneğinin ${m.ek5.length} değeri de tutuyor (${m.ek5.map((x) => `${kisa(x.beklenen)} ${x.birim}`).join(", ")}).`],
    [Math.abs(m.adim_fark_pct) < 1, "Hız profili adımı", `10 saniye yerine 1 saniyelik adım, günlük enerjiyi ${yuzde(Math.abs(m.adim_fark_pct), 2)} değiştiriyor.`],
    [m.hiz_sinirinda === 0, "Tarifedeki hız", `${sayi(m.bacak)} bacağın ${sayi(m.hiz_sinirinda)} tanesinde (${yuzde((100 * m.hiz_sinirinda) / m.bacak)}) gemi sınıfın en yüksek hızıyla bile tarifeye yetişmiyor. Bu bacaklarda yol en yüksek hızla tamamlanır; gecikme ortanca ${sayi(m.gecikme_medyan_dk, 1)}, en çok ${sayi(m.gecikme_en_cok_dk, 1)} dakika. Gecikme sonraki sefere aktarılmaz.`],
    ...(dy ? [[Math.abs(dy.paylasim.tek_unite.Re_pct - paylasimsiz) < 0.05, "Paylaşılan ünite", `Model şarj gücünü gemi başına sınırlar, aynı iskeledeki gemilerin üniteyi paylaştığını hesaba katmaz. Kayıtlı kararda gemiler tek ünitenin gücünü en iyi biçimde paylaşırsa hafta içi elektrikli sefer oranı ${yuzde(dy.paylasim.tek_unite.Re_pct)} olur; paylaşımsız modelde ${yuzde(paylasimsiz)}. Paylaşım, Hesap sayfasındaki girdilerden modele katılabilir.`]] : []),
    ...d.makulluk.map((g) => [Math.abs(g.fark_pct) <= 20, `Gemi gücü, ${SINIF[g.sinif].toLocaleLowerCase("tr")} sınıf`,
      `${sayi(g.hiz_kn)} knotta ${sayi(g.model_kw)} kW. Şehir Hatları'nın ${g.yolcu[0] === g.yolcu[1] ? sayi(g.yolcu[0]) : `${sayi(g.yolcu[0])}–${sayi(g.yolcu[1])}`} yolculuk ${g.gemi} gemisi için yayımladığı toplam makine gücü ${sayi(g.yayin_kw)} kW. Modeldeki güç bunun ${yuzde(100 + g.fark_pct, 0)} kadarına ayarlandı, yani bu satır bağımsız bir sınama değildir.`]),
    [Math.abs(d.ellen.model_kwh_nm / d.ellen.ellen_kwh_nm - 1) < 0.25, "Tüketim, elektrikli Ellen feribotuyla", `Büyük sınıf 12 knotta deniz mili başına ${sayi(d.ellen.model_kwh_nm)} kWh çeker. Danimarka'daki elektrikli Ellen feribotunda ölçülen değer ${sayi(d.ellen.ellen_kwh_nm)} kWh. İki gemi aynı değildir; karşılaştırma yalnızca büyüklük mertebesi içindir.`],
  ];
}

export function dogrulukSayfasi(kap, D) {
  const s = D.sonuclar, du = s.duyarlilik;
  if (s.dogrulama) kap.append(modul("Algoritma ne kadar doğru?",
    el("p", { class: "aciklama" }, "Eniyileme doğru çalışıyor: verilen girdiler için en ucuz çözümü buluyor. Girdilerin kendisi ise kestirim; enerji modelinin gerçek hatası ancak AIS kaydı ya da gemi yakıt verisiyle ölçülebilir."),
    el("table", { class: "sinama" }, el("thead", {}, el("tr", {}, ["Sınama", "Sonuç", "Ayrıntı"].map((x) => el("th", {}, x)))),
      el("tbody", {}, sinamalar(s).map(([ok, ad, metin]) => el("tr", {}, el("td", {}, ad), el("td", { class: ok ? "gecti" : "fark-var" }, ok ? "✓ Geçti" : "! Fark var"), el("td", {}, metin)))))));
  if (s.dogrulama) kap.append(modelFarki(s.dogrulama.model_farki));
  if (!du.length) return;
  const temel = du[0], fark = (r) => (100 * (r.Z_tl - temel.Z_tl)) / temel.Z_tl, enb = Math.max(...du.map((r) => Math.abs(fark(r))).filter((x) => x < 100));   // tek uc deger digerlerini ezmesin
  const siniflar = Object.keys(SINIF);
  kap.append(modul("Girdiler değişince sonuç ne kadar değişiyor?",
    el("p", { class: "aciklama" }, `Her satırda tek girdi değiştirilip tüm ağ MILP ile yeniden çözüldü. Temel maliyet ${milyon(temel.Z_tl)} milyon TL/yıl. Son sütun, temel çözümün ünite ve bataryaları değiştirilmezse elektrikli yapılabilen seferleri gösterir.`),
    du.some((r) => fark(r) > enb) && el("p", { class: "aciklama" }, `Ölçeğe sığmayan çubuklar ok ucuyla kesildi (${du.filter((r) => fark(r) > enb).map((r) => `${r.grup.toLocaleLowerCase("tr")}: ${r.durum}`).join("; ")}). Bu durumlarda artışın çoğu, bataryanın yetmediği enerjiye ödenen cezadır.`),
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
    el("p", { class: "aciklama" }, `Yukarıdaki ${du.length} çözümün kaçında iskeleye ünite kuruldu. Sık seçilen iskele, girdilerdeki belirsizlikten az etkilenir; sayı bir olasılık değildir. Eş maliyetli birden çok çözüm olabilir.`),
    el("table", { class: "oncelik" }, el("thead", {}, el("tr", {}, el("th", {}, "İskele"), el("th", { colspan: 2 }, "Seçildiği çözüm"), el("th", {}, "Seçilen güçler, kW"))),
      el("tbody", {}, sirali.map(([i, kw]) => el("tr", {}, el("td", {}, s.iskele_ad[i]), el("td", {}, el("div", { class: "pay" }, el("i", { style: `width:${(100 * kw.length) / du.length}%` }))),
        el("td", { class: "sayi" }, `${kw.length} / ${du.length}`), el("td", {}, [...new Set(kw)].sort((a, b) => a - b).map((x) => `${sayi(x)} (${kw.filter((y) => y === x).length})`).join(", "))))))));
}
