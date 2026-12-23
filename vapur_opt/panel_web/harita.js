// Seyir haritasi: kara, rotalar, iskeleler ve hareket eden gemiler. Kendi kaydirma/yakinlastirmasi var.
import { el, ipucuOzellik, sayi, yuzde, SINIF } from "./grafik.js";

const KX = Math.cos((41.03 * Math.PI) / 180) * 111320, KY = 111320;
const proj = ([lon, lat]) => [(lon - 29) * KX, (41 - lat) * KY];   // metre, y asagi
const BOY = { buyuk: 1.6, orta: 1.3, kucuk: 1.05 };
export const govde = "M0,-9C4,-5 4,3 3,8L-3,8C-4,3 -4,-5 0,-9Z";
const SU_ADLARI = [["Marmara Denizi", 28.93, 40.93], ["Karadeniz", 29.13, 41.232]];

export function haritaKur(kap, veri, engeller, { iskeleSec, gemiSec, hareket }) {
  let g = { k: 1, x: 0, y: 0 }, w = 1, h = 1, bilgi, karar = {}, sarjda = new Set(), seferde = [], secili = null, enAz = 0.01, oto = true;
  const rotalar = new Map();
  for (const [ad, p] of Object.entries(veri.rotalar)) {
    const pts = p.map(proj), boy = [0];
    for (let i = 1; i < pts.length; i++) boy.push(boy[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    rotalar.set(ad, { pts, boy });
  }
  const yol = (p) => "M" + p.map(([x, y]) => `${x.toFixed(0)},${y.toFixed(0)}`).join("L");
  const rotaG = el("g"), cografya = el("g", {}, el("rect", { class: "su", x: proj(veri.kutu)[0], y: proj([0, veri.kutu[3]])[1], width: (veri.kutu[2] - veri.kutu[0]) * KX, height: (veri.kutu[3] - veri.kutu[1]) * KY }), el("path", { class: "kara", d: veri.kara.map((c) => yol(c.map(proj)) + "Z").join("") }), rotaG);
  const suG = el("g"), iskG = el("g"), gemiG = el("g"), adG = el("g"), cerG = el("g", { "pointer-events": "none" });
  const svg = el("svg", { role: "group", "aria-label": "İskeleler, rotalar ve gemiler" }, cografya, suG, gemiG, iskG, adG, cerG);
  kap.replaceChildren(svg);

  const ekran = ([x, y]) => [x * g.k + g.x, y * g.k + g.y];
  const [x0, y0] = proj([veri.kutu[0], veri.kutu[3]]), [x1, y1] = proj([veri.kutu[2], veri.kutu[1]]);

  /** Paftanin ekranda gorunen kismi [sol, ust, sag, alt]; harita verisi bu kutunun disinda yok. */
  const pafta = () => { const [a, b] = ekran([x0, y0]), [c, d] = ekran([x1, y1]); return [Math.max(0, a), Math.max(0, b), Math.min(w, c), Math.min(h, d)]; };
  const enAzOlcek = () => Math.min(w / (x1 - x0), h / (y1 - y0));

  /** Rota uzerinde f (0-1) oranindaki konum ve bas acisi. */
  function konum(a, b, f) {
    const ters = !rotalar.has(`${a}|${b}`), r = rotalar.get(ters ? `${b}|${a}` : `${a}|${b}`);
    const hedef = (ters ? 1 - f : f) * r.boy.at(-1);
    let i = 1; while (i < r.boy.length - 1 && r.boy[i] < hedef) i++;
    const p = r.pts[i - 1], q = r.pts[i], u = (hedef - r.boy[i - 1]) / (r.boy[i] - r.boy[i - 1] || 1);
    const dx = (q[0] - p[0]) * (ters ? -1 : 1), dy = (q[1] - p[1]) * (ters ? -1 : 1);
    return [[p[0] + u * (q[0] - p[0]), p[1] + u * (q[1] - p[1])], (Math.atan2(dx, -dy) * 180) / Math.PI];
  }

  function sinirla() {
    g.k = Math.min(0.2, Math.max(enAz, g.k));
    const orta = (v, a, b, boyut) => (b - a) * g.k <= boyut ? (boyut - (a + b) * g.k) / 2 : Math.min(-a * g.k, Math.max(boyut - b * g.k, v));
    g.x = orta(g.x, x0, x1, w); g.y = orta(g.y, y0, y1, h);
  }

  function iskeleleriCiz() {
    const odak = document.activeElement?.dataset?.iskele;
    iskG.replaceChildren(...bilgi.iskeleler.map((i) => {
      const [x, y] = ekran(i.p), kw = karar[i.id], r = kw ? { 500: 6.5, 1000: 8.5, 2000: 11 }[kw] : 5;
      const ac = () => iskeleSec(i.id);
      return el("g", {
        class: "iskele", transform: `translate(${x.toFixed(1)},${y.toFixed(1)})`, tabindex: 0, role: "button", "data-iskele": i.id,
        "aria-label": `${i.ad}, ${kw ? sayi(kw) + " kW ünite" : "ünite yok"}`, ...ipucuOzellik(`${i.ad}\n${kw ? sayi(kw) + " kW şarj ünitesi" : "Şarj ünitesi yok"}`),
        onclick: ac, onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ac(); } },
      }, el("circle", { class: "hedef", r: 16, fill: "transparent" }),
        sarjda.has(i.id) && el("rect", { class: "sarjda", x: -r - 4, y: -r - 4, width: 2 * r + 8, height: 2 * r + 8, rx: 2 }),
        kw ? el("rect", { class: "unite", x: -r, y: -r, width: 2 * r, height: 2 * r }) : el("circle", { class: "bos", r }));
    }));
    if (odak) iskG.querySelector(`[data-iskele="${odak}"]`)?.focus();
  }

  /** Etiketler oncelik sirasiyla (unite gucu, sonra yogunluk) bos yere konur; sigmayan atlanir. */
  function adlariCiz() {
    const dolu = bilgi.iskeleler.map((i) => { const [x, y] = ekran(i.p); return [x - 9, y - 9, x + 9, y + 9, i.id]; });
    const kk = kap.getBoundingClientRect(), [sl, us, sg, al] = pafta();
    for (const e of engeller) { const r = e.getBoundingClientRect(); dolu.push([r.x - kk.x, r.y - kk.y, r.right - kk.x, r.bottom - kk.y]); }
    dolu.push([sg - 190, al - 66, sg, al]);   // olcek cubugu
    const sira = [...bilgi.iskeleler].sort((a, b) => (karar[b.id] ?? 0) - (karar[a.id] ?? 0) || b.yogunluk - a.yogunluk);
    adG.replaceChildren();
    for (const i of sira) {
      const [x, y] = ekran(i.p), en = i.ad.length * 7.7 + 4;
      if (x < sl || y < us || x > sg || y > al) continue;
      for (const [ax, ay, hiza] of [[15, 5, "start"], [-15, 5, "end"], [0, -15, "middle"], [0, 26, "middle"]]) {
        const sol = x + ax - (hiza === "end" ? en : hiza === "middle" ? en / 2 : 0), k = [sol, y + ay - 13, sol + en, y + ay + 4];
        if (k[0] < sl + 20 || k[2] > sg - 20 || k[1] < us + 20 || k[3] > al - 20) continue;
        if (dolu.some((d) => d[4] !== i.id && k[0] < d[2] && k[2] > d[0] && k[1] < d[3] && k[3] > d[1])) continue;
        dolu.push(k);
        adG.append(el("text", { class: "iskele-ad" + (karar[i.id] ? " unite" : ""), x: x + ax, y: y + ay, "text-anchor": hiza }, i.ad));
        break;
      }
    }
  }

  function gemileriCiz() {
    const p = [];
    for (const s of seferde) {
      const [m, aci] = konum(s.a, s.b, s.f), [x, y] = ekran(m), o = BOY[s.sinif];
      if (s.id === secili) p.push(el("circle", { class: "secili-halka", cx: x, cy: y, r: 19 }));
      p.push(el("path", {
        class: "gemi" + (s.yetersiz ? " yetersiz" : ""), d: govde, fill: `var(--${s.sinif})`,
        transform: `translate(${x.toFixed(1)},${y.toFixed(1)}) rotate(${aci.toFixed(0)}) scale(${o})`, onclick: () => gemiSec(s.id),
        ...ipucuOzellik(`${s.id}, ${SINIF[s.sinif].toLowerCase()} vapur\n${s.aAd} – ${s.bAd}\nDoluluk ${yuzde(s.soc)}${s.yetersiz ? "\nBatarya bu bacağa yetmiyor" : ""}`),
      }));
    }
    gemiG.replaceChildren(...p);
  }

  /** Kenar cercevesi: boylam/enlem dakikalari ve deniz mili olcegi. */
  function cerceveCiz() {
    const [sl, us, sg, al] = pafta(), en0 = sg - sl, boy0 = al - us;
    const c = [el("rect", { class: "cerceve-zemin", x: sl + 9, y: us + 9, width: Math.max(0, en0 - 18), height: Math.max(0, boy0 - 18) }), el("rect", { class: "cerceve", x: sl + 18, y: us + 18, width: Math.max(0, en0 - 36), height: Math.max(0, boy0 - 36) })];
    const adim = [1, 2, 5, 10].find((d) => (d / 60) * KX * g.k > 70) ?? 10;
    const yaz = (dk) => `${Math.floor(dk / 60)}°${String(dk % 60).padStart(2, "0")}′`;
    for (let dk = Math.ceil((28.5 * 60) / adim) * adim; dk < 29.6 * 60; dk += adim) {
      const x = ekran(proj([dk / 60, 41]))[0];
      if (x < sl + 45 || x > sg - 45) continue;
      for (const [a, b] of [[us + 12, us + 18], [al - 18, al - 12]]) c.push(el("line", { class: "cerceve", x1: x, x2: x, y1: a, y2: b }));
      c.push(el("text", { class: "cerceve-yazi", x: x + 3, y: us + 14 }, yaz(dk)));
    }
    for (let dk = Math.ceil((40.6 * 60) / adim) * adim; dk < 41.5 * 60; dk += adim) {
      const y = ekran(proj([29, dk / 60]))[1];
      if (y < us + 45 || y > al - 45) continue;
      for (const [a, b] of [[sl + 12, sl + 18], [sg - 18, sg - 12]]) c.push(el("line", { class: "cerceve", x1: a, x2: b, y1: y, y2: y }));
      c.push(el("text", { class: "cerceve-yazi", transform: `translate(${sl + 14},${y - 3}) rotate(-90)` }, yaz(dk)));
    }
    const mil = [0.25, 0.5, 1, 2, 5].find((m) => m * 1852 * g.k > 60) ?? 5, en = mil * 1852 * g.k, sx = sg - 32 - en, sy = al - 34;
    c.push(el("path", { d: `M${sx},${sy - 5}V${sy}H${sx + en}V${sy - 5}`, fill: "none", stroke: "var(--murekkep)", "stroke-width": 1.5 }),
      el("text", { class: "iskele-ad", x: sx + en / 2, y: sy - 5, "text-anchor": "middle" }, `${mil.toLocaleString("tr-TR")} deniz mili`));
    cerG.replaceChildren(...c);
  }

  function ciz() {
    if (!bilgi) return;
    cografya.setAttribute("transform", `translate(${g.x},${g.y}) scale(${g.k})`);
    suG.replaceChildren(...SU_ADLARI.map(([ad, lon, lat]) => { const [x, y] = ekran(proj([lon, lat])); return el("text", { class: "su-adi", x, y }, ad); }));
    iskeleleriCiz(); adlariCiz(); gemileriCiz(); cerceveCiz();
  }

  function sigdir() {
    const xs = bilgi.iskeleler.map((i) => i.p[0]), ys = bilgi.iskeleler.map((i) => i.p[1]);
    const [a, b, c, d] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    enAz = enAzOlcek();
    g.k = Math.min((w - 170) / (b - a), (h - 80) / (d - c));
    sinirla();
    g.x = w / 2 - ((a + b) / 2) * g.k; g.y = h / 2 - ((c + d) / 2) * g.k;
    sinirla(); oto = true; ciz();
  }
  function yakinlas(o, px = w / 2, py = h / 2) {
    const k = g.k;
    g.k = Math.min(0.2, Math.max(enAz, k * o));
    g.x = px - ((px - g.x) * g.k) / k; g.y = py - ((py - g.y) * g.k) / k;
    sinirla(); oto = false; hareket(); ciz();
  }

  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    yakinlas(Math.exp(-e.deltaY * 0.0015), e.clientX - r.x, e.clientY - r.y);
  }, { passive: false });
  svg.addEventListener("pointerdown", (e) => {
    if (e.button || e.target.closest(".iskele, .gemi")) return;
    const b = { x: e.clientX - g.x, y: e.clientY - g.y };
    svg.setPointerCapture(e.pointerId); svg.classList.add("surukle"); hareket();
    const tasi = (m) => { g.x = m.clientX - b.x; g.y = m.clientY - b.y; sinirla(); oto = false; ciz(); };
    svg.addEventListener("pointermove", tasi);
    const birak = () => { svg.removeEventListener("pointermove", tasi); svg.classList.remove("surukle"); };
    svg.addEventListener("pointerup", birak, { once: true });
    svg.addEventListener("pointercancel", birak, { once: true });
  });
  new ResizeObserver(() => {
    if (!kap.clientWidth) return;   // baska sayfadayken gizli; konum ve yakinlik korunur
    w = kap.clientWidth; h = kap.clientHeight;
    if (!bilgi) return;
    if (oto) sigdir(); else { enAz = enAzOlcek(); sinirla(); ciz(); }
  }).observe(kap);

  return {
    sigdir, yakinlas,
    agYukle(b) {
      const say = {}, cift = new Set();
      for (const v of b.gemiler) for (const s of v.bacaklar) {
        say[s.kalkis] = (say[s.kalkis] ?? 0) + 1;
        cift.add(rotalar.has(`${s.kalkis}|${s.varis}`) ? `${s.kalkis}|${s.varis}` : `${s.varis}|${s.kalkis}`);
      }
      bilgi = { iskeleler: b.iskeleler.map((i) => ({ ...i, p: proj([i.lon, i.lat]), yogunluk: say[i.id] ?? 0 })) };
      rotaG.replaceChildren(el("path", { class: "rota", d: [...cift].map((c) => yol(rotalar.get(c).pts)).join("") }));
      w = kap.clientWidth; h = kap.clientHeight; sigdir();
    },
    kararYaz(k) { karar = k; iskeleleriCiz(); adlariCiz(); },
    anYaz(gemiler, yeniSarjda, seciliGemi) {
      seferde = gemiler; secili = seciliGemi;
      if (yeniSarjda.size !== sarjda.size || [...yeniSarjda].some((i) => !sarjda.has(i))) { sarjda = yeniSarjda; iskeleleriCiz(); }
      gemileriCiz();
    },
    iskeleEkranda(id) { return ekran(bilgi.iskeleler.find((i) => i.id === id).p); },
  };
}
