"""Panel haritasi icin kara cokgenleri ve sematik vapur rotalari -> data/islenmis/harita.json.

Kullanim (kiyi cizgisi degismedikce yeniden calistirmak gerekmez):
  python scripts/harita_hazirla.py [--osm kiyi.json]

Kaynak: OpenStreetMap natural=coastline (Overpass API), (c) OpenStreetMap katkicilari, ODbL.
--osm verilmezse indirilir. Rotalar iki iskele arasinda karadan gecmeyen en kisa yoldur ve
YALNIZCA CIZIM icindir; mesafe ve enerji vapur_opt/iskele.py ile sentetik.py'den gelir.
"""
from __future__ import annotations

import argparse
import csv
import heapq
import json
import math
import sys
import urllib.parse
import urllib.request
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from matplotlib.path import Path as Cokgen

ROOT = Path(__file__).resolve().parents[1]
G, B, K, D = 40.80, 28.78, 41.26, 29.32      # cizilen kutu: guney, bati, kuzey, dogu
RG, RB, RK, RD = 40.83, 28.90, 41.24, 29.20  # rota izgarasinin kutusu
SORGU = f'[out:json][timeout:45];way["natural"="coastline"]({G},{B},{K},{D});out geom;'
KX = math.cos(math.radians((G + K) / 2)) * 111_320   # derece boylam -> m
KY = 111_320                                         # derece enlem -> m
HUCRE_M = 50.0
NX, NY = int((RD - RB) * KX / HUCRE_M), int((RK - RG) * KY / HUCRE_M)


def indir() -> dict:
    veri = urllib.parse.urlencode({"data": SORGU}).encode()
    istek = urllib.request.Request("https://overpass-api.de/api/interpreter", veri, {"User-Agent": "coastline-fetch/1.0"})
    with urllib.request.urlopen(istek, timeout=60) as r:
        return json.load(r)


def birlestir(yollar: list[dict]) -> list[list[tuple]]:
    """Uc uca gelen kiyi yollarini zincirler (yon korunur: OSM'de kara solda kalir)."""
    kalan = {w["id"]: (w["nodes"][0], w["nodes"][-1], [(p["lon"], p["lat"]) for p in w["geometry"]]) for w in yollar}
    zincirler = []
    while kalan:
        _, (bas, son, pts) = kalan.popitem()
        degisti = True
        while degisti and bas != son:
            degisti = False
            for i, (b, s, p) in kalan.items():
                if b == son:
                    pts, son = pts + p[1:], s
                elif s == bas:
                    pts, bas = p + pts[1:], b
                else:
                    continue
                del kalan[i]
                degisti = True
                break
        zincirler.append(pts)
    return zincirler


def kirp(a, b):
    """Dogru parcasini kutuya kirpar (Liang-Barsky); disaridaysa None."""
    t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - B), (dx, D - a[0]), (-dy, a[1] - G), (dy, K - a[1])):
        if p == 0:
            if q < 0:
                return None
        elif p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    if t0 >= t1:
        return None
    return (a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy), t0 > 0, t1 < 1


def cevre(p) -> float:
    """Kutu kenari uzerindeki noktanin saat yonunun tersine konumu, [0, 4)."""
    x, y = (p[0] - B) / (D - B), (p[1] - G) / (K - G)
    return min((abs(y), x), (abs(1 - x), 1 + y), (abs(1 - y), 3 - x), (abs(x), 4 - y))[1] % 4


def kara_cokgenleri(zincirler) -> list[list[tuple]]:
    kapali, acik = [], []
    for z in zincirler:
        parca: list = []
        for a, b in zip(z, z[1:]):
            k = kirp(a, b)
            if k is None:
                continue
            p, q, girdi, cikti = k
            if girdi or not parca:
                parca = [p]
            parca.append(q)
            if cikti:
                acik.append(parca)
                parca = []
        if parca:
            # Kutu icinde baslayan kapali zincir kenari kestiyse son parca ilkinin basina eklenir.
            if z[0] == z[-1] and parca[0] != z[0]:
                ilk = next(a for a in acik if a[0] == z[0])
                ilk[:0] = parca[:-1]
            else:
                kapali.append(parca)
    for p in kapali:
        if p[0] != p[-1]:
            sys.exit(f"Kutu icinde kopuk kiyi zinciri: {p[0]} - {p[-1]}")
    # Kara solda: her zincirin cikisindan saat yonunun tersine ilk girise kenar boyunca baglanir.
    koseler = [(0.0, (B, G)), (1.0, (D, G)), (2.0, (D, K)), (3.0, (B, K))]
    while acik:
        halka = acik.pop()
        while True:
            c = cevre(halka[-1])
            adaylar = [((cevre(a[0]) - c) % 4, i) for i, a in enumerate(acik)] + [((cevre(halka[0]) - c) % 4, -1)]
            uzaklik, i = min(adaylar)
            halka += [p for u, p in sorted(((k - c) % 4, p) for k, p in koseler) if u < uzaklik]
            if i < 0:
                break
            halka += acik.pop(i)
        kapali.append(halka + [halka[0]])
    return kapali


def sadelestir(pts, tol_m: float) -> list[tuple]:
    """Douglas-Peucker (yinelemesiz)."""
    P = np.array([(x * KX, y * KY) for x, y in pts])
    tut, yigin = {0, len(P) - 1}, [(0, len(P) - 1)]
    while yigin:
        i, j = yigin.pop()
        if j - i < 2:
            continue
        v, w = P[j] - P[i], P[i + 1:j] - P[i]
        n2 = v @ v
        t = np.clip(w @ v / n2, 0, 1) if n2 else np.zeros(len(w))
        d = np.hypot(*(w - t[:, None] * v).T)
        m = int(d.argmax())
        if d[m] > tol_m:
            tut.add(i + 1 + m)
            yigin += [(i, i + 1 + m), (i + 1 + m, j)]
    return [pts[i] for i in sorted(tut)]


def maliyet_izgarasi(cokgenler) -> np.ndarray:
    """Hucre gecis maliyeti: kara sonsuz, kiyiya 200 m'den yakin su pahali (rota kanal ortasina itilir)."""
    xs, ys = RB + (np.arange(NX) + .5) * HUCRE_M / KX, RG + (np.arange(NY) + .5) * HUCRE_M / KY
    merkez = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
    kara = np.zeros(NX * NY, bool)
    for c in cokgenler:
        kara |= Cokgen(c).contains_points(merkez)
    kara = kara.reshape(NY, NX)
    m, yakin = np.ones((NY, NX)), kara.copy()
    for ceza in (4.0, 2.5, 1.5, 0.7):
        genis = yakin.copy()
        genis[1:] |= yakin[:-1]; genis[:-1] |= yakin[1:]; genis[:, 1:] |= yakin[:, :-1]; genis[:, :-1] |= yakin[:, 1:]
        m[genis & ~yakin] += ceza
        yakin = genis
    m[kara] = np.inf
    return m


def en_yakin_su(m: np.ndarray, lon: float, lat: float) -> int:
    y, x = np.nonzero(np.isfinite(m))
    d = ((x + .5) * HUCRE_M - (lon - RB) * KX) ** 2 + ((y + .5) * HUCRE_M - (lat - RG) * KY) ** 2
    i = int(d.argmin())
    if d[i] > 300 ** 2:
        sys.exit(f"Iskele sudan {math.sqrt(d[i]):.0f} m uzakta: {lat}, {lon}")
    return int(y[i]) * NX + int(x[i])


def hat_maliyeti(m: np.ndarray, a, b) -> float:
    """a-b dogru parcasinin izgara uzerindeki maliyeti (karadan gecerse sonsuz)."""
    boy = math.hypot((b[0] - a[0]) * KX, (b[1] - a[1]) * KY)
    t = np.linspace(0, 1, max(2, int(boy / 20)))
    x = ((a[0] + t * (b[0] - a[0]) - RB) * KX / HUCRE_M).astype(int)
    y = ((a[1] + t * (b[1] - a[1]) - RG) * KY / HUCRE_M).astype(int)
    return boy * float(m[y, x].mean())


def duzlestir(m: np.ndarray, pts: list[tuple]) -> list[tuple]:
    """Izgaradan gelen 45 derecelik koseleri, dogru parcasi daha pahali olmadikca atlar."""
    # Sadelestirme bir parcayi kara hucresine degdirmis olabilir; sonsuz toplam her kestirmeyi ucuz gosterir.
    toplam = np.cumsum([0.0] + [min(hat_maliyeti(m, a, b), 1e6) for a, b in zip(pts, pts[1:])])
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        i = next(j for j in range(len(pts) - 1, i, -1)
                 if j == i + 1 or hat_maliyeti(m, pts[i], pts[j]) <= toplam[j] - toplam[i])
        out.append(pts[i])
    return out


def rotalar_tek_kaynak(arg) -> dict[int, list[tuple]]:
    m, kaynak, hedefler = arg
    m = m.ravel().tolist()
    komsular = [(dy * NX + dx, dx, math.hypot(dx, dy)) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
    uz, once, kuyruk, kalan = {kaynak: 0.0}, {}, [(0.0, kaynak)], set(hedefler)
    while kuyruk and kalan:
        u, i = heapq.heappop(kuyruk)
        if u > uz[i]:
            continue
        kalan.discard(i)
        x = i % NX
        for d, dx, adim in komsular:
            j = i + d
            if not (0 <= j < NX * NY and 0 <= x + dx < NX) or m[j] == math.inf:
                continue
            v = u + adim * (m[i] + m[j]) / 2
            if v < uz.get(j, math.inf):
                uz[j], once[j] = v, i
                heapq.heappush(kuyruk, (v, j))
    if kalan:
        sys.exit("Bazi iskeleler arasinda su yolu bulunamadi.")
    out = {}
    for h in hedefler:
        yol = [h]
        while yol[-1] != kaynak:
            yol.append(once[yol[-1]])
        out[h] = [(RB + (i % NX + .5) * HUCRE_M / KX, RG + (i // NX + .5) * HUCRE_M / KY) for i in reversed(yol)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--osm", type=Path, help="kayitli Overpass yaniti (JSON)")
    ap.add_argument("--cikti", type=Path, default=ROOT / "data" / "islenmis" / "harita.json")
    args = ap.parse_args()
    osm = json.loads(args.osm.read_text(encoding="utf-8")) if args.osm else indir()
    cokgenler = kara_cokgenleri(birlestir([e for e in osm["elements"] if e["type"] == "way"]))
    m = maliyet_izgarasi(cokgenler)
    print(f"{len(cokgenler)} kara cokgeni, izgara {NX}x{NY}, kara orani %{100 * np.isinf(m).mean():.1f}")

    with open(ROOT / "data" / "islenmis" / "iskeleler.csv", encoding="utf-8", newline="") as f:
        isk = [r for r in csv.DictReader(f) if r["charge_candidate"] == "True"]
    konum = [(float(r["lon"]), float(r["lat"])) for r in isk]
    hucre = [en_yakin_su(m, *k) for k in konum]
    # Zincirler ag ve gun tipine gore degistigi icin bos seyirler dahil tum iskele ciftleri uretilir.
    with Pool(6) as havuz:
        yollar = havuz.map(rotalar_tek_kaynak, [(m, hucre[i], hucre[i + 1:]) for i in range(len(isk) - 1)], chunksize=1)
    rotalar = {}
    for i, y in enumerate(yollar):
        for j in range(i + 1, len(isk)):
            orta = duzlestir(m, sadelestir(y[hucre[j]], 45))[1:-1]
            rotalar[f"{isk[i]['pier_id']}|{isk[j]['pier_id']}"] = [
                [round(c, 5) for c in p] for p in [konum[i], *orta, konum[j]]]
    kara = [[[round(c, 5) for c in p] for p in sadelestir(c, 12)] for c in cokgenler]
    kara = [c for c in kara if len(c) > 3]
    args.cikti.write_text(json.dumps({
        "kaynak": "© OpenStreetMap katkıcıları (ODbL)", "kutu": [B, G, D, K], "kara": kara, "rotalar": rotalar,
    }, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(rotalar)} rota, {sum(map(len, kara))} kiyi noktasi -> {args.cikti} ({args.cikti.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
