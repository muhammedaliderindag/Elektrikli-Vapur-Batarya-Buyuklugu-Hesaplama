"""Iskele verisi ve iskeleler arasi mesafe matrisi (oneri IP1, Ek 4 iskeleler.csv).

Kaynak: Sehir Hatlari aktif iskeleleri KML dosyasi (data/ham/sehir_hatlari_iskeleleri.kml).
Ayni iskelenin birden fazla yanasma noktasi (KADIKOY-1/-2, EMINONU-1..4, BESIKTAS-1/-2,
KARAKOY/-2) tek bir dugume birlestirilir; koordinat yanasma noktalarinin ortalamasidir.
Arabali (feribot) iskeleleri kapsam disidir.

Mesafe, IBB Acik Veri Portali'ndaki deniz ulasim hatlari vektor verisinden (data/ham/deniz_ulasim_hatlari.geojson)
hat boyunca olculur; veri_hazirla.py sonucu data/islenmis/hat_mesafeleri.csv'ye yazar. Iki iskele arasindaki hat baska
bir iskeleye ugruyorsa olculen uzunluk ust sinirdir ve kestirimden buyuk olamaz. Verisi olmayan ciftlerde (bos seyir)
kestirim kullanilir: kus ucusu uzaklik x 1,05 (cok kisa) - 1,15 (2 deniz mili ve ustu). Bkz. docs/SENTETIK_VERI.md, Bolum 2.
"""
from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from .schemas import haversine_m

NS = {"k": "http://www.opengis.net/kml/2.2"}
M_PER_NM = 1852.0
DETOUR_FACTOR = 1.15          # uzun bacaklar
DETOUR_FACTOR_SHORT = 1.05    # cok kisa bacaklar
DETOUR_RAMP_NM = 2.0
HAT_MESAFE = Path(__file__).resolve().parents[1] / "data" / "islenmis" / "hat_mesafeleri.csv"
HAT_YAKIN_M = 250.0           # iskeleye bu kadar yaklasan hat o iskeleden geciyor sayilir
ARA_ISKELE_M = 150.0          # yolun ortasinda bu kadar yaklasilan baska iskele: hat oraya ugruyor


def baslik_tr(s: str) -> str:
    """Turkce baslik duzeni: str.title() "I" ve "İ" harflerini bozar (KADIKÖY -> Kadiköy)."""
    return " ".join(w[0] + w[1:].replace("İ", "i").replace("I", "ı").lower() for w in s.split())


def pier_id(name: str) -> str:
    base = re.sub(r"-\d+$", "", name.strip())
    base = base.replace("İ", "I").replace("ı", "i")
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z]", "", base.upper())


def read_kml(path: str | Path) -> list[dict]:
    """KML'deki tum yer imlerini {name, group, lat, lon} olarak dondurur."""
    root = ET.parse(str(path)).getroot()
    out = []

    def walk(el, group):
        for c in el:
            tag = c.tag.split("}")[1]
            if tag == "Folder":
                walk(c, c.findtext("k:name", namespaces=NS))
            elif tag == "Placemark":
                co = c.find(".//k:coordinates", NS)
                lon, lat = (float(v) for v in co.text.strip().split(",")[:2])
                out.append({"name": c.findtext("k:name", namespaces=NS).strip(), "group": group, "lat": lat, "lon": lon})

    walk(root.find("k:Document", NS), "")
    return out


def piers_from_kml(path: str | Path) -> list[dict]:
    """Yanasma noktalarini iskele dugumlerine birlestirir (arabali iskeleler haric)."""
    marks = [m for m in read_kml(path) if "ARABALI" not in m["group"].upper()]
    nodes: dict[str, dict] = {}
    for m in marks:
        pid = pier_id(m["name"])
        if m["name"].upper() == "EMİNÖNÜ HALİÇ":
            pid = "EMINONUHALIC"
        n = nodes.setdefault(pid, {"pier_id": pid, "name": baslik_tr(re.sub(r"-\d+$", "", m["name"])),
                                   "group": baslik_tr(m["group"]), "pts": []})
        n["pts"].append((m["lat"], m["lon"]))
    out = []
    for pid, n in sorted(nodes.items()):
        lat = sum(p[0] for p in n["pts"]) / len(n["pts"])
        lon = sum(p[1] for p in n["pts"]) / len(n["pts"])
        out.append({"pier_id": pid, "name": n["name"], "group": n["group"], "lat": round(lat, 6),
                    "lon": round(lon, 6), "n_berths": len(n["pts"])})
    return out


def _gecisler(hat: list[list[float]], p: dict) -> list[tuple[float, float]]:
    """Hattin iskeleye her yaklasmasinda (hat boyunca konum, iskeleye uzaklik), metre."""
    kx, ky = 111_320 * math.cos(math.radians(p["lat"])), 110_950
    xy = [((n[0] - p["lon"]) * kx, (n[1] - p["lat"]) * ky) for n in hat]
    out, yol, en_yakin = [], 0.0, None
    for (x1, y1), (x2, y2) in zip(xy, xy[1:]):
        boy = math.hypot(x2 - x1, y2 - y1)
        t = max(0.0, min(1.0, -(x1 * (x2 - x1) + y1 * (y2 - y1)) / boy ** 2)) if boy else 0.0
        uzak = math.hypot(x1 + t * (x2 - x1), y1 + t * (y2 - y1))
        if uzak < HAT_YAKIN_M:
            if en_yakin is None or uzak < en_yakin[1]:
                en_yakin = (yol + t * boy, uzak)
        elif en_yakin:
            out.append(en_yakin)
            en_yakin = None
        yol += boy
    return out + ([en_yakin] if en_yakin else [])


def hat_mesafeleri(piers: list[dict], geojson: str | Path) -> list[dict]:
    """Ayni hattin gectigi iskele ciftleri arasindaki en kisa hat uzunlugu; varsa baska iskeleye ugramayan yol."""
    en_iyi: dict[tuple[str, str], tuple] = {}
    for f in json.loads(Path(geojson).read_text(encoding="utf-8"))["features"]:
        g = {p["pier_id"]: _gecisler(f["geometry"]["coordinates"], p) for p in piers}
        g = {i: x for i, x in g.items() if x}
        for a in g:
            for b in g:
                if a >= b:
                    continue
                for s1, u1 in g[a]:
                    for s2, u2 in g[b]:
                        alt, ust = sorted((s1, s2))
                        ugrar = any(alt + 30 < s < ust - 30 and u < ARA_ISKELE_M for i in g if i not in (a, b) for s, u in g[i])
                        aday = (ugrar, abs(s1 - s2) + u1 + u2, f["properties"]["ISIM_HAT"])
                        en_iyi[a, b] = min(en_iyi.get((a, b), aday), aday)
    P = {p["pier_id"]: p for p in piers}
    return [{"a": a, "b": b, "nm": round(min(m / M_PER_NM, _kestirim_nm(P[a], P[b])) if ugrar else m / M_PER_NM, 3),
             "kus_ucusu_nm": round(haversine_m(P[a]["lat"], P[a]["lon"], P[b]["lat"], P[b]["lon"]) / M_PER_NM, 3),
             "baska_iskeleye_ugrar": ugrar, "hat": hat} for (a, b), (ugrar, m, hat) in sorted(en_iyi.items())]


def _kestirim_nm(p1: dict, p2: dict) -> float:
    d = haversine_m(p1["lat"], p1["lon"], p2["lat"], p2["lon"]) / M_PER_NM
    return d * (DETOUR_FACTOR_SHORT + (DETOUR_FACTOR - DETOUR_FACTOR_SHORT) * min(1.0, d / DETOUR_RAMP_NM))


@lru_cache(maxsize=1)
def _hat_nm() -> dict[tuple[str, str], float]:
    with open(HAT_MESAFE, encoding="utf-8", newline="") as f:
        return {(r["a"], r["b"]): float(r["nm"]) for r in csv.DictReader(f)}


def distance_nm(p1: dict, p2: dict) -> float:
    a, b = sorted((p1["pier_id"], p2["pier_id"]))
    if a == b:
        return 0.0
    return _hat_nm().get((a, b)) or _kestirim_nm(p1, p2)


def distance_matrix(piers: list[dict]) -> dict[tuple[str, str], float]:
    return {(a["pier_id"], b["pier_id"]): distance_nm(a, b) for a in piers for b in piers}
