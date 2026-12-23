// DOM yardimcilari, bicimleme ve SVG grafikler.
const SVG = new Set(["svg", "g", "path", "line", "circle", "rect", "text", "title"]);

export function el(ad, oz = {}, ...cocuk) {
  const e = SVG.has(ad) ? document.createElementNS("http://www.w3.org/2000/svg", ad) : document.createElement(ad);
  for (const [k, v] of Object.entries(oz)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...cocuk.flat().filter((c) => c != null && c !== false));
  return e;
}

const bicim = (n) => new Intl.NumberFormat("tr-TR", { minimumFractionDigits: n, maximumFractionDigits: n });
const B = [];
export const sayi = (x, n = 0) => (B[n] ??= bicim(n)).format(x);
export const yuzde = (x, n = 1) => "%" + sayi(x, Number.isInteger(+x.toFixed(n)) ? 0 : n);
export const milyon = (tl) => sayi(tl / 1e6, tl < 1e9 ? 1 : 0);
export const saat = (dk) => {
  const t = ((Math.floor(dk) % 1440) + 1440) % 1440;
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
export const SINIF = { buyuk: "Büyük", orta: "Orta", kucuk: "Küçük" };

export const modul = (baslik, ...c) => el("section", { class: "modul" }, el("h2", {}, baslik), ...c);

const ipucu = document.getElementById("ipucu");
export function ipucuGoster(metin, x, y) {
  ipucu.textContent = metin;
  ipucu.hidden = false;
  const r = ipucu.getBoundingClientRect();
  ipucu.style.left = Math.max(4, Math.min(x + 14, innerWidth - r.width - 8)) + "px";
  ipucu.style.top = (y + 18 + r.height > innerHeight ? y - r.height - 10 : y + 18) + "px";
}
export const ipucuGizle = () => { ipucu.hidden = true; };
export const ipucuOzellik = (metin) => ({
  onpointermove: (e) => ipucuGoster(metin, e.clientX, e.clientY),
  onpointerleave: ipucuGizle,
  onfocus: (e) => { const r = e.currentTarget.getBoundingClientRect(); ipucuGoster(metin, r.x + r.width / 2, r.y + r.height / 2); },
  onblur: ipucuGizle,
});

function tuval(kap, h, etiket) {
  const w = Math.max(240, kap.clientWidth);
  const s = el("svg", { viewBox: `0 0 ${w} ${h}`, height: h, role: "group", "aria-label": etiket });
  kap.replaceChildren(s);
  return [s, w];
}

const saatCizgileri = (a, b, adim) => {
  const out = [];
  for (let t = Math.ceil(a / adim) * adim; t <= b; t += adim) out.push(t);
  return out;
};

/** Bir geminin gun boyu doluluk egrisi (%). Sarj, bekleme suresine esit yayilmis cizilir. */
export function socEgrisi(kap, gemi, yor, Bk, [alt, ust]) {
  const h = 320, [s, w] = tuval(kap, h, `${gemi.id} gün boyu batarya doluluğu`);
  const L = 52, R = 12, T = 10, A = 30, b = gemi.bacaklar;
  const t0 = b[0].t0, t1 = b.at(-1).t1;
  const X = (t) => L + ((t - t0) / Math.max(1, t1 - t0)) * (w - L - R);
  const Y = (p) => T + (1 - p / 100) * (h - T - A);
  const n = [[t0, (yor.E[0] / Bk) * 100]];
  b.forEach((x, i) => {
    n.push([x.t1, ((yor.E[i] - x.kwh + yor.u[i]) / Bk) * 100]);
    if (b[i + 1]) n.push([b[i + 1].t0, (yor.E[i + 1] / Bk) * 100]);
  });
  for (const p of [0, 25, 50, 75, 100])
    s.append(el("line", { class: "izgara", x1: L, x2: w - R, y1: Y(p), y2: Y(p) }), el("text", { class: "eksen", x: L - 6, y: Y(p) + 4, "text-anchor": "end" }, "%" + p));
  for (const t of saatCizgileri(t0, t1, t1 - t0 > 480 ? 180 : 60))
    s.append(el("text", { class: "eksen", x: X(t), y: h - 6, "text-anchor": "middle" }, saat(t)));
  for (const p of [alt, ust])
    s.append(el("line", { class: "esik", x1: L, x2: w - R, y1: Y(p * 100), y2: Y(p * 100) }));
  s.append(el("text", { class: "etiket", x: w - R, y: Y(alt * 100) + 17, "text-anchor": "end" }, `alt sınır ${yuzde(alt * 100)}`),
    el("text", { class: "etiket", x: w - R, y: Y(ust * 100) - 5, "text-anchor": "end" }, `üst sınır ${yuzde(ust * 100)}`));
  s.append(el("path", { class: "cizgi", d: "M" + n.map(([t, p]) => `${X(t).toFixed(1)},${Y(p).toFixed(1)}`).join("L") }));
  b.forEach((x, i) => {
    if (yor.q[i] > 0.01 && b[i + 1])
      s.append(el("path", { class: "cizgi", style: "stroke:var(--macenta);stroke-width:3", d: `M${X(x.t1)},${Y(n[2 * i + 1][1])}L${X(b[i + 1].t0)},${Y(n[2 * i + 2][1])}` }));
  });
  const im = el("line", { class: "izgara", y1: T, y2: h - A, style: "stroke:var(--murekkep)", visibility: "hidden" });
  const an = el("line", { y1: T, y2: h - A, stroke: "var(--murekkep)", "stroke-width": 1.5, "pointer-events": "none" });
  s.append(an, im, el("rect", {
    x: L, y: T, width: w - L - R, height: h - T - A, fill: "transparent",
    onpointermove: (e) => {
      const t = t0 + ((e.clientX - s.getBoundingClientRect().x - L) / (w - L - R)) * (t1 - t0);
      let i = n.findIndex((p) => p[0] >= t); if (i < 1) i = 1;
      const [a, c] = [n[i - 1], n[i]], p = a[1] + (c[1] - a[1]) * (c[0] > a[0] ? (t - a[0]) / (c[0] - a[0]) : 0);
      im.setAttribute("x1", X(t)); im.setAttribute("x2", X(t)); im.setAttribute("visibility", "visible");
      ipucuGoster(`${yuzde(p)} dolu (${sayi((p * Bk) / 100)} kWh)\n${saat(t)}`, e.clientX, e.clientY);
    },
    onpointerleave: () => { im.setAttribute("visibility", "hidden"); ipucuGizle(); },
  }));
  return (t) => {
    const ic = t >= t0 && t <= t1;
    an.setAttribute("visibility", ic ? "visible" : "hidden");
    if (ic) { an.setAttribute("x1", X(t)); an.setAttribute("x2", X(t)); }
  };
}

/** Siniftaki her geminin gereken bataryasi: nokta basina bir gemi; x tam degerdir, cakisan noktalar yukari kayar. */
export function ihtiyacSeridi(kap, gemiler, { sinif, duzeyler, secili, sec }) {
  const w0 = Math.max(240, kap.clientWidth), L = 12, R = 24, r = 7, adim = 2 * r + 2;
  const ust = Math.max(duzeyler.at(-1), ...gemiler.map((g) => g.gereken_kwh)) * 1.02, X = (v) => L + (v / ust) * (w0 - L - R);
  const yer = [];                      // [x, kat]
  for (const g of gemiler) {
    const x = X(g.gereken_kwh); let kat = 1;
    while (yer.some((p) => p[1] === kat && Math.abs(p[0] - x) < adim)) kat++;
    yer.push([x, kat]);
  }
  const T = 46, A = 48, h = T + Math.max(3, ...yer.map((p) => p[1])) * adim + A, taban = h - A;
  const [s] = tuval(kap, h, `Sınıftaki ${gemiler.length} geminin gereken batarya kapasitesi. En yükseği ${gemiler[0].id}, ${sayi(gemiler[0].gereken_kwh)} kWh; seçili ${sayi(secili)} kWh.`);
  let son = -99;
  for (const d of duzeyler) {
    s.append(el("line", { class: "izgara", x1: X(d), x2: X(d), y1: T, y2: taban }));
    if (X(d) - son > 46) { s.append(el("text", { class: "eksen", x: X(d), y: taban + 20, "text-anchor": "middle" }, sayi(d))); son = X(d); }
  }
  s.append(el("line", { class: "izgara", x1: L, x2: w0 - R, y1: taban, y2: taban }),
    el("line", { x1: X(secili), x2: X(secili), y1: 22, y2: taban, stroke: "var(--murekkep)", "stroke-width": 2.5 }),
    el("text", { class: "etiket", x: X(secili), y: 14, "text-anchor": X(secili) > w0 - 90 ? "end" : X(secili) < 90 ? "start" : "middle" }, `seçili ${sayi(secili)} kWh`),
    el("text", { class: "eksen", x: (L + w0 - R) / 2, y: h - 6, "text-anchor": "middle" }, "bütün seferlere yeten en küçük batarya, kWh"));
  gemiler.forEach((g, i) => {
    const [x, n] = yer[i], y = taban - (n - 0.5) * adim, yetmez = g.gereken_kwh > secili + 0.1;
    s.append(el("circle", { class: "gemi-nokta", cx: x, cy: y, r, fill: yetmez ? "#fff" : `var(--${sinif})`, stroke: yetmez ? "var(--kritik)" : i ? "#fff" : "var(--murekkep)", "stroke-width": yetmez || !i ? 2.5 : 1,
      onclick: () => { ipucuGizle(); sec(g.id); }, ...ipucuOzellik(`${sayi(g.gereken_kwh)} kWh gerekiyor\n${g.id}${i ? "" : ", sınıfı belirleyen gemi"}${yetmez ? "\nseçili batarya yetmiyor" : ""}\nTıkla: gün boyu doluluk`) }));
    if (!i && !yer.some((p) => p[1] === n && p[0] < x && p[0] > x - 50)) s.append(el("text", { class: "etiket", x: x - 12, y: y + 5, "text-anchor": "end", "pointer-events": "none" }, g.id));
  });
}

/** Unite sayisina gore tek olcut. log: y ekseni logaritmik. */
export function uniteEgrisi(kap, noktalar, { deger, yaz, eksenYaz = yaz, isaretler, aralik, log, secili, sec, etiket, esik }) {
  const h = 280, [s, w] = tuval(kap, h, etiket);
  const L = 72, R = 18, T = 14, A = 50, f = log ? Math.log10 : (v) => v;
  const xs = noktalar.map((n) => n.en_fazla_unite), xm = Math.max(...xs);
  const X = (n) => L + (n / xm) * (w - L - R);
  const Y = (v) => T + (1 - (f(v) - f(aralik[0])) / (f(aralik[1]) - f(aralik[0]))) * (h - T - A);
  for (const v of isaretler)
    s.append(el("line", { class: "izgara", x1: L, x2: w - R, y1: Y(v), y2: Y(v) }), el("text", { class: "eksen", x: L - 13, y: Y(v) + 4, "text-anchor": "end" }, eksenYaz(v)));
  for (const x of xs) s.append(el("text", { class: "eksen", x: X(x), y: h - 29, "text-anchor": "middle" }, x));
  s.append(el("text", { class: "eksen", x: (L + w - R) / 2, y: h - 6, "text-anchor": "middle" }, "kurulan şarj ünitesi"));
  s.append(el("line", { class: "esik", x1: X(esik), x2: X(esik), y1: T, y2: h - A }));
  s.append(el("path", { class: "cizgi", d: "M" + noktalar.map((n) => `${X(n.en_fazla_unite)},${Y(deger(n))}`).join("L") }));
  for (const n of noktalar) {
    const m = `${yaz(deger(n))}\n${n.en_fazla_unite} ünite, iskele oranı ${yuzde(n.Ri_pct)}`;
    s.append(el("g", {
      role: "button", tabindex: 0, "aria-label": `${m.replaceAll("\n", ", ")}. Haritaya yükle`, ...ipucuOzellik(m + "\nTıkla: haritaya yükle"),
      onclick: () => sec(n), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sec(n); } },
    }, el("circle", { cx: X(n.en_fazla_unite), cy: Y(deger(n)), r: 13, fill: "transparent" }),
      el("circle", { class: "nokta" + (secili === n.en_fazla_unite ? " secili" : ""), cx: X(n.en_fazla_unite), cy: Y(deger(n)), r: 7 })));
  }
}

/** Her satir bir (ag, kural); her nokta bir GA calistirmasinin MILP'e farki. */
export function gaSeridi(kap, satirlar) {
  const sat = 32, T = 26, A = 44, h = T + satirlar.length * sat + A, [s, w] = tuval(kap, h, "GA çalıştırmalarının MILP optimumuna farkı");
  const L = 136, R = 72, ust = Math.ceil(Math.max(...satirlar.flatMap((r) => r.fark)) / 5) * 5;
  const X = (v) => L + (Math.max(0, v) / ust) * (w - L - R);
  for (let v = 0; v <= ust; v += w < 420 ? 10 : 5)
    s.append(el("line", { class: "izgara", x1: X(v), x2: X(v), y1: T, y2: h - A }), el("text", { class: "eksen", x: X(v), y: h - A + 18, "text-anchor": "middle" }, "%" + v));
  s.append(el("line", { class: "esik", x1: X(5), x2: X(5), y1: T - 6, y2: h - A }), el("text", { class: "etiket", x: X(5) + 5, y: T - 6 }, "hedef: %5'in altı"),
    el("text", { class: "eksen", x: (L + w - R) / 2, y: h - 4, "text-anchor": "middle" }, "MILP optimumuna fark"),
    el("text", { class: "eksen", x: w, y: T - 6, "text-anchor": "end" }, "ortalama"));
  satirlar.forEach((r, i) => {
    const y = T + (i + .5) * sat, ort = r.fark.reduce((a, b) => a + b, 0) / r.fark.length;
    const m = `ortalama ${yuzde(ort, 2)}\nen kötü ${yuzde(Math.max(...r.fark), 2)}\n${r.ad}, ${r.fark.length} çalıştırma`;
    s.append(el("text", { class: "etiket", x: 0, y: y + 4 }, r.ad),
      ...r.fark.map((v) => el("circle", { class: "ince-nokta", cx: X(v), cy: y, r: 5 })),
      el("line", { x1: X(ort), x2: X(ort), y1: y - 11, y2: y + 11, stroke: "var(--macenta)", "stroke-width": 2.5 }),
      el("text", { class: "etiket", x: w, y: y + 4, "text-anchor": "end" }, yuzde(ort, 2)),
      el("rect", { x: 0, y: y - sat / 2, width: w, height: sat, fill: "transparent", ...ipucuOzellik(m) }));
  });
}

/** Degerlerin dagilimi: adim genisliginde sutunlar, yukseklik deneme sayisi. */
export function dagilim(kap, degerler, { adim, baslik, yaz }) {
  const h = 230, [s, w] = tuval(kap, h, `${degerler.length} denemede ${baslik} dağılımı`), L = 48, R = 12, T = 10, A = 50;
  const ust = Math.max(...degerler), n = Math.ceil((ust - Math.min(...degerler)) / adim) || 1, alt = ust - n * adim;
  const say = Array(n).fill(0);
  for (const v of degerler) say[Math.min(n - 1, Math.max(0, Math.ceil((v - alt) / adim - 1e-9) - 1))]++;      // sutun (a, b]: tam %100 son sutunda
  const enb = Math.max(...say), kat = [500, 200, 100, 50, 20, 10, 5, 2, 1].find((k) => enb / k >= 2) ?? 1, gen = (w - L - R) / n, Y = (v) => T + (1 - v / enb) * (h - T - A);
  for (let v = 0; v <= enb; v += kat) s.append(el("line", { class: "izgara", x1: L, x2: w - R, y1: Y(v), y2: Y(v) }), el("text", { class: "eksen", x: L - 8, y: Y(v) + 4, "text-anchor": "end" }, sayi(v)));
  say.forEach((m, i) => {
    const a = alt + i * adim, x = L + i * gen, metin = `${sayi(m)} deneme (${yuzde((100 * m) / degerler.length)})\n${yaz(a)} – ${yaz(a + adim)}`;
    s.append(el("rect", { x: x + 1, y: Y(m), width: Math.max(1, gen - 2), height: Y(0) - Y(m), fill: "var(--murekkep)" }), el("rect", { x, y: T, width: gen, height: Y(0) - T, fill: "transparent", ...ipucuOzellik(metin) }));
  });
  for (let i = n, son = Infinity; i >= 0; i--) {
    const x = L + i * gen;
    if (son - x > 56) { s.append(el("text", { class: "eksen", x, y: h - A + 18, "text-anchor": i === n ? "end" : "middle" }, yaz(alt + i * adim))); son = x; }
  }
  s.append(el("text", { class: "eksen", x: (L + w - R) / 2, y: h - 6, "text-anchor": "middle" }, `${baslik} (yükseklik: deneme)`));
}

/** Gun boyu seferde / sarjda / bekleyen gemi sayisi (yigilmis alan). sayimlar: [t, sefer, sarj, bekle] */
export function etkinlikAlani(kap, sayimlar) {
  const h = 56, [s, w] = tuval(kap, h, "Gün boyu gemi durumu");
  s.setAttribute("preserveAspectRatio", "none");
  const a = sayimlar[0][0], b = sayimlar.at(-1)[0], ust = Math.max(1, ...sayimlar.map((r) => r[1] + r[2] + r[3]));
  const X = (t) => 8 + ((t - a) / (b - a)) * (w - 16), Y = (v) => h - (v / ust) * (h - 2);
  let taban = sayimlar.map(() => 0);
  for (const [k, sinif] of [[1, "a-sefer"], [2, "a-sarj"], [3, "a-bekle"]]) {
    const tepe = sayimlar.map((r, i) => taban[i] + r[k]);
    s.append(el("path", { class: sinif, d: "M" + sayimlar.map((r, i) => `${X(r[0]).toFixed(1)},${Y(tepe[i]).toFixed(1)}`).join("L") + "L" + sayimlar.map((r, i) => `${X(r[0]).toFixed(1)},${Y(taban[i]).toFixed(1)}`).reverse().join("L") + "Z" }));
    taban = tepe;
  }
}
