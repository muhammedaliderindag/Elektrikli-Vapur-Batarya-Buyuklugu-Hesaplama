// Dayaniklilik sayfasi: secili karar sabitken yaslanma, unite arizasi, birlikte degisen girdiler, iskele yuku.
import { el, modul, sayi, yuzde, milyon, saat, SINIF, dagilim } from "./grafik.js";

export const bas = (...x) => el("thead", {}, el("tr", {}, x.map(([ad, sag, en]) => el("th", { class: sag && "sayi", colspan: en }, ad))));
export const hucre = (x, sinif = "") => el("td", { class: "sayi " + sinif }, x);
const pay = (v, enb) => el("td", {}, el("div", { class: "pay" }, el("i", { style: `width:${enb ? (100 * v) / enb : 0}%` })));
export const aciklama = (...x) => el("p", { class: "aciklama" }, ...x);
const siniflar = (o) => Object.keys(SINIF).filter((k) => k in o);

function yaslanma({ yaslanma: y }, kayit) {
  const s = y.siniflar, dar = siniflar(s).filter((k) => s[k].pay_pct < 5 && s[k].pay_pct >= 0), enb = Math.max(...y.kapasite.map((r) => r.eksik_kwh_gun));
  return modul("Bataryalar yaşlanınca ne olur?",
    aciklama("Bataryalar kullanıldıkça kapasite kaybeder. Burada üniteler ve bataryalar aynı kalır, yalnızca kapasite düşer.",
      dar.length ? ` Pay ${dar.map((k) => `${SINIF[k].toLocaleLowerCase("tr")} sınıfta ${yuzde(s[k].pay_pct)}`).join(", ")}; bu kadar kayıpta ilk gemi yetersiz kalır.` : ""),
    el("div", { class: "kaydir" }, el("table", {}, bas(["Sınıf"], ["Gereken, kWh", 1], ["Seçili, kWh", 1], ["Pay", 1], ["Günlük tam çevrim, en çok", 1], ["%80'e inme süresi*", 1], ["Maliyetteki ömür**", 1], ["%80'de de yeten düzey, kWh", 1]),
      el("tbody", {}, siniflar(s).map((k) => el("tr", {}, el("td", {}, SINIF[k]), hucre(sayi(s[k].gereken_kwh)), hucre(sayi(s[k].secili_kwh)),
        hucre((s[k].pay_pct < 0 ? "−" : "") + yuzde(Math.abs(s[k].pay_pct)), s[k].pay_pct < 0 && "eksik"), hucre(sayi(s[k].cevrim_gun, 1)), hucre(`${sayi(s[k].yil_80, 1)} yıl`), hucre(`${sayi(s[k].model_omru, 1)} yıl`), hucre(s[k].omur_sonu_duzey ? sayi(s[k].omur_sonu_duzey) : "yok")))))),
    el("p", { class: "aciklama alt" }, "* Ölçüm değil, varsayım: 6.000 tam çevrimde %20, takvimle yılın karekökü başına %1,2 kayıp (Baditz, 2026, Aalborg Üniversitesi yüksek lisans tezi). “Yok”: bu yerleşimde sınıfın üst sınırı bile yetmez."),
    aciklama("** Soldaki iki sütun en çok çalışan gemi içindir. Maliyet, gemilerin dönüşümlü çalıştığını varsayar ve sınıfın ortalama kullanımını alır; ömür 10 yılı geçmez. Tabloda yalnızca seçili gün, yıl boyunca her gün yaşanıyormuş gibi sayılır."),
    el("table", { class: "alt-tablo" }, bas(["Kalan kapasite"], ["Yetmeyen enerji, kWh/gün", 0, 2], ["Yetmeyen gemi", 1], ["Elektrikli sefer", 1]),
      el("tbody", {}, y.kapasite.map((r) => el("tr", {}, el("td", {}, yuzde(r.kapasite_pct)), pay(r.eksik_kwh_gun, enb), hucre(sayi(r.eksik_kwh_gun)), hucre(r.yetmeyen_gemi || "–"), hucre(yuzde(r.Re_pct, 2)))))),
    kayit && [el("h2", {}, "Yaşlanma baştan hesaba katılsaydı"),
      aciklama("Kayıtlı temel koşullar, tüm ağ, üç gün tipi birlikte. MILP, kapasite bu orana inmişken en ucuz olan kararı seçti. Bataryalar yeni alındıkları kapasiteyle yazılı."),
      el("div", { class: "kaydir" }, el("table", {}, bas(["Tasarım kapasitesi"], ...siniflar(kayit.tasarim[0].batarya_kwh).map((k) => [`${SINIF[k]}, kWh`, 1]), ["Üniteli iskele", 1], ["Maliyet, milyon TL/yıl", 1], ["Elektrikli sefer", 1]),
        el("tbody", {}, kayit.tasarim.map((t) => el("tr", {}, el("td", {}, yuzde(t.kapasite_pct), t.cozum !== "en iyi" && el("small", { class: "ek" }, "en iyi olduğu kanıtlanmadı")),
          siniflar(t.batarya_kwh).map((k) => hucre(sayi(t.batarya_kwh[k]))), hucre(t.unite), hucre(milyon(t.Z_tl)), hucre(yuzde(t.Re_pct, 2)))))))]);
}

function ariza({ ariza: a }, ad) {
  if (!a.length) return modul("Bir şarj ünitesi bozulursa", aciklama("Bu yerleşimde şarj ünitesi yok."));
  const enb = a[0].eksik_kwh_gun;
  return modul("Bir şarj ünitesi bozulursa",
    aciklama("Her satırda o iskeledeki ünite (birden çoksa hepsi) bütün gün çalışmaz, tarife ve diğer üniteler aynı kalır. En ağır sonuç başta."),
    el("table", {}, bas(["Bozulan ünite"], ["Güç, kW", 1], ["Yetmeyen enerji, kWh/gün", 0, 2], ["Yetmeyen gemi", 1], ["Elektrikli sefer", 1]),
      el("tbody", {}, a.map((r) => el("tr", {}, el("td", {}, ad[r.iskele]), hucre(sayi(r.kw)), pay(r.eksik_kwh_gun, enb), hucre(sayi(r.eksik_kwh_gun)), hucre(r.yetmeyen_gemi || "–"), hucre(yuzde(r.Re_pct, 2)))))));
}

function birlikte(d, grafik) {
  const s = d.siniflar;
  return modul("Girdiler birlikte değişirse",
    aciklama(`Kayıtlı temel karar, tüm ağ, hafta içi. ${sayi(d.sayi)} denemede gemi gücü ±%20, otel yükü ±%30, hız üssü 2,5–3,5 aralığında birlikte ve rastgele seçildi. `
      + `Denemelerin ${yuzde((100 * d.tam_elektrikli) / d.sayi)} kadarında bütün seferler elektrikli. Denemelerin %90'ında oran ${yuzde(d.Re.p5)} ile ${yuzde(d.Re.p95)} arasında, en kötüsünde ${yuzde(d.Re.en_dusuk, 2)}.`),
    grafik,
    el("div", { class: "kaydir" }, el("table", {}, bas(["Sınıf"], ["Seçili, kWh", 1], ["Gereken, %5", 1], ["Gereken, orta", 1], ["Gereken, %95", 1], ["Seçili batarya yetti", 1], ["Sınıfın üst sınırı yetti", 1]),
      el("tbody", {}, siniflar(s).map((k) => el("tr", {}, el("td", {}, SINIF[k]), hucre(sayi(s[k].secili_kwh)), hucre(sayi(s[k].p5)), hucre(sayi(s[k].p50)), hucre(sayi(s[k].p95)),
        hucre(`denemelerin ${yuzde(s[k].yeten_pct)}`), hucre(`${yuzde(s[k].sinirda_yeten_pct)} (${sayi(s[k].ust_sinir_kwh)} kWh)`)))))),
    el("p", { class: "aciklama alt" }, "Girdilerin gerçek dağılımı bilinmediği için aralıktaki her değer eşit olası sayıldı. Oranlar bu varsayıma bağlıdır, gerçek bir olasılık değildir."));
}

function paylasimTasarimi(t, temel, ad) {
  const cok = Object.entries(t.adet), degisen = [...new Set([...Object.keys(t.sarj_kw), ...Object.keys(temel.sarj_kw)])].filter((i) => t.sarj_kw[i] !== temel.sarj_kw[i]).sort((a, b) => ad[a].localeCompare(ad[b], "tr"));
  const kw = (o, i) => (o[i] ? sayi(o[i]) : "–");
  return el("div", {}, el("h2", { class: "ara-baslik" }, "MILP paylaşımı baştan bilseydi"),
    aciklama(`Tüm ağ, yalnızca hafta içi gününe göre. ${t.unite} ünite, ${milyon(t.Z_tl)} milyon TL/yıl; paylaşımsız çözümden ${milyon(t.Z_tl - temel.Z_tl)} milyon TL pahalı. Elektrikli sefer ${yuzde(t.Re_pct, 2)}, bataryalar ${siniflar(t.batarya_kwh).map((k) => sayi(t.batarya_kwh[k])).join(" / ")} kWh. `
      + (cok.length ? `Birden çok ünite: ${cok.map(([i, n]) => `${ad[i]} ${n}`).join(", ")}. ` : "Hiçbir iskelede birden çok ünite gerekmiyor, güçler yeniden dağıtılıyor. ")
      + (t.cozum === "en iyi" ? "En iyi olduğu kanıtlandı." : `En iyi olduğu kanıtlanmadı; en iyi çözümden en çok ${yuzde((100 * (t.Z_tl - t.alt_sinir_tl)) / t.Z_tl, 2)} pahalı.`)),
    el("table", { class: "oncelik" }, bas(["Gücü değişen iskele"], ["Paylaşımsız, kW", 1], ["Paylaşımla, kW", 1]),
      el("tbody", {}, degisen.map((i) => el("tr", {}, el("td", {}, ad[i]), hucre(kw(temel.sarj_kw, i)), hucre(kw(t.sarj_kw, i)))))));
}

function yuk({ yuk: y }, ad, kayit, temel) {
  const baslik = "İskeleler saat saat ne kadar elektrik çeker?";
  if (!y.toplam) return modul(baslik, aciklama("Bu yerleşimde gün içinde şarj yok."));
  const enb = y.iskeleler[0].tepe_kw, asan = y.iskeleler.filter((i) => i.asim_dk), p = y.paylasimli;
  const mw = (kw) => (kw ? (kw < 50 ? "<0,1" : sayi(kw / 1000, 1)) : "");
  const renk = (kw) => kw && `background:color-mix(in srgb, var(--macenta) ${Math.round(8 + (92 * kw) / enb)}%, #fff);color:${kw / enb > .45 ? "#fff" : "var(--murekkep)"}`;
  return modul(baslik,
    aciklama(`Hücreler o saatteki en yüksek güçtür (MW). Bütün iskelelerin toplamı en çok ${sayi(y.toplam.tepe_kw / 1000, 1)} MW (saat ${saat(y.toplam.tepe_dk)}). ${p ? "Şarjın bekleme süresine eşit yayıldığı varsayılır, gerçek tepe daha yüksek olabilir." : "Gemiler ünitelerin toplam gücünü paylaşır."} `
      + (y.gece.saat_sinir ? "Gece şarjı aşağıdaki tablodadır." : `Gece şarjı tabloda yok: ${sayi(y.gece.toplam_kwh / 1000)} MWh, ${y.gece.iskele} iskelede${y.gece.unitesiz_iskele ? `. Bunların ${y.gece.unitesiz_iskele} tanesinde ünite yok; bu girdilerle model gece şarjını orada da mümkün sayar` : ""}.`)),
    el("div", { class: "kaydir" }, el("table", { class: "isi" }, bas(["İskele"], ["Kurulu güç, kW", 1], ["Tepe, kW", 1], ["Aynı anda gemi", 1], ...y.saatler.map((s) => [saat(60 * s).slice(0, 2), 1])),
      el("tbody", {}, y.iskeleler.map((i) => el("tr", {}, el("td", {}, ad[i.iskele]), hucre(sayi(i.kw)), hucre(sayi(i.tepe_kw), i.asim_dk && "eksik"), hucre(i.ayni_anda || "–"),
        i.saatlik_kw.map((k) => el("td", { class: "sayi isi-h" + (k > i.kw + 1 ? " asim" : ""), style: renk(k) || null }, mw(k)))))),
      el("tfoot", {}, el("tr", {}, el("td", {}, "Toplam"), hucre(""), hucre(sayi(y.toplam.tepe_kw)), hucre(""), y.toplam.saatlik_kw.map((k) => hucre(mw(k))))))),
    asan.length ? el("p", { class: "aciklama alt" }, "Koyu çerçeveli saatlerde tepe, kurulu üniteyi aşar.") : null,
    y.gece.saat_sinir && [el("h2", {}, "Gece hangi ünite kaç saat çalışır?"),
      aciklama(`Gemi, yolunu en az uzatan üniteli iskelede geceler. Bir ünite gecede en çok ${sayi(y.gece.saat_sinir, 1)} saat şarj eder; gemilerin üniteye sırayla bağlanması modelde yok. Toplam ${sayi(y.gece.toplam_kwh / 1000, 1)} MWh.`),
      el("table", {}, bas(["İskele"], ["Enerji, kWh", 1], ["Süre, saat", 0, 2]),
        el("tbody", {}, y.gece.iskeleler.filter((i) => i.kwh > 0.5).map((i) => el("tr", {}, el("td", {}, ad[i.iskele]), hucre(sayi(i.kwh)), pay(i.saat, y.gece.saat_sinir), hucre(sayi(i.saat, 1))))))],
    p && el("h2", {}, "Tek ünite bütün gemilere yeter mi?"),
    p && aciklama("Model (öneri Ek 2, kısıt 4) şarj gücünü gemi başına sınırlar: aynı iskelede bekleyen her gemi ünitenin tam gücünü alır. Gerçekte gemiler üniteyi paylaşır. Burada güç, eksik enerjiyi en aza indirecek biçimde paylaştırılır."),
    p && el("p", { class: "sonuc-cumle" }, "Her iskelede tek ünite paylaşılırsa elektrikli sefer ", el("b", {}, yuzde(p.Re_pct)), p.yetmeyen_gemi ? [", ", el("span", { class: "eksik" }, `${p.yetmeyen_gemi} gemiye batarya yetmiyor`), "."] : ", bütün gemilere batarya yetiyor."),
    kayit && paylasimTasarimi(kayit.tasarim, temel, ad));
}

export function dayaniklilikSayfasi(kap, D) {
  const k = D.sonuclar.dayaniklilik, ad = D.sonuclar.iskele_ad, grafik = el("div", { class: "grafik" });
  kap.append(yaslanma(D.dayaniklilik, k), ariza(D.dayaniklilik, ad), ...(k ? [birlikte(k.deneme, grafik)] : []), yuk(D.dayaniklilik, ad, k?.paylasim, k?.paylasim.paylasimsiz));
  if (k) dagilim(grafik, k.deneme.Re_pct, { adim: 0.5, baslik: "elektrikli sefer oranı", yaz: (v) => yuzde(v) });
}
