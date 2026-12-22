"""Iskele verisi ve iskeleler arasi mesafe matrisi (oneri IP1, Ek 4 iskeleler.csv).

Kaynak: Sehir Hatlari aktif iskeleleri KML dosyasi (data/ham/sehir_hatlari_iskeleleri.kml).
Ayni iskelenin birden fazla yanasma noktasi (KADIKOY-1/-2, EMINONU-1..4, BESIKTAS-1/-2,
KARAKOY/-2) tek bir dugume birlestirilir; koordinat yanasma noktalarinin ortalamasidir.
Arabali (feribot) iskeleleri kapsam disidir.

Mesafe SENTETIKTIR: iki iskele arasindaki buyuk daire (haversine) uzakligi bir kivrim
katsayisiyla carpilir: 2 deniz milinden uzun bacaklarda 1,15, cok kisa bacaklarda 1,05
(arada dogrusal). Kisa komsu iskele atlamalarinda gemi neredeyse duz gider; uzun
bacaklarda trafik ayrim duzeni ve burun donusleri yolu uzatir. Gercek seyir rotasi (IBB hat vektorleri ya da AIS izleri)
elde edildiginde bu katsayi kaldirilacaktir (docs/SENTETIK_VERI.md, Bolum 2).
"""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from .schemas import haversine_m

NS = {"k": "http://www.opengis.net/kml/2.2"}
M_PER_NM = 1852.0
DETOUR_FACTOR = 1.15          # uzun bacaklar
DETOUR_FACTOR_SHORT = 1.05    # cok kisa bacaklar
DETOUR_RAMP_NM = 2.0
# Duz cizginin karadan gectigi bilinen bacaklar icin ek kivrim payi (Halic agzi / Sarayburnu).
EXTRA_DETOUR = {
    frozenset(("KADIKOY", "KASIMPASA")): 1.10,
    frozenset(("USKUDAR", "KASIMPASA")): 1.05,
}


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


def distance_nm(p1: dict, p2: dict) -> float:
    if p1["pier_id"] == p2["pier_id"]:
        return 0.0
    d = haversine_m(p1["lat"], p1["lon"], p2["lat"], p2["lon"]) / M_PER_NM
    f = DETOUR_FACTOR_SHORT + (DETOUR_FACTOR - DETOUR_FACTOR_SHORT) * min(1.0, d / DETOUR_RAMP_NM)
    f *= EXTRA_DETOUR.get(frozenset((p1["pier_id"], p2["pier_id"])), 1.0)
    return d * f


def distance_matrix(piers: list[dict]) -> dict[tuple[str, str], float]:
    return {(a["pier_id"], b["pier_id"]): distance_nm(a, b) for a in piers for b in piers}
