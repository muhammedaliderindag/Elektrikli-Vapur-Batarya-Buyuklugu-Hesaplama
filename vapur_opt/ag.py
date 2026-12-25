"""Islenmis CSV'lerden (data/islenmis) optimizasyon problemi ornegi kurar.

Alt ag: secilen hatlarin seferleri ayri bir filo gibi isletilir; zincirler yalnizca bu
seferlerle yeniden kurulur. Tum ag: tum hatlar.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from . import iskele, senaryo, sentetik, zincir
from .instance import Instance, Trip, Vessel, paylasimli_ornek
from .senaryo import BASE, Scenario

ROOT = Path(__file__).resolve().parents[1]
EN_FAZLA_ADET = 4       # paylasimda iskele basina en cok unite
DATA = ROOT / "data" / "islenmis"

ALT_AGLAR = {
    "HALIC": ["H24", "H25", "H27"],
    "ADALAR": ["H09", "H10", "H11", "H12", "H14"],
    "MERKEZ": ["H01", "H02", "H03", "H05"],
}


# Girdi alanlarinin panelde ve duyarlilik analizinde izin verilen araligi
GIRDI_SINIR = {
    "guc": (0.5, 1.5), "otel": (0.0, 2.0), "us": (2.5, 3.5), "batarya_maliyet": (0.2, 3.0), "sarj_maliyet": (0.2, 3.0),
    "elektrik_tl": (0.5, 20.0), "ceza_tl": (50.0, 10_000.0), "donus_dk": (1, 10), "bos_seyir_nm": (0.0, 10.0),
    "baglanti_dk": (0, 5),
}


@dataclass(frozen=True)
class Girdi:
    """Senaryo matrisinde olmayan, degistirilebilir model girdileri. Varsayilanlar kayitli sonuclarin girdileridir."""
    guc: float = 1.0                                  # SINIFLAR.p_ref_kw carpani
    otel: float = 1.0                                 # SINIFLAR.hotel_kw carpani
    us: float = 3.0                                   # P = P_ref (v/v_ref)^us
    batarya_maliyet: float = 1.0                      # carpan
    sarj_maliyet: float = 1.0                         # carpan
    elektrik_tl: float = senaryo.ELEC_PRICE_TL_KWH
    ceza_tl: float = senaryo.PENALTY_TL_KWH           # yalnizca tam elektrikli senaryoda
    donus_dk: int = zincir.MIN_TURN_MIN               # iki sefer arasi en kisa bekleme
    bos_seyir_nm: float = zincir.BOS_SEYIR_MAX_NM     # en uzun bos seyir
    baglanti_dk: int = 1                              # her beklemede kabloya baglanma ve ayrilmanin sarj suresinden goturdugu
    bekleme_oteli: bool = True                        # iskelede beklerken otel yuku bataryadan karsilansin
    gece_sarji: bool = True                           # gece sarjinin elektrigi de maliyete girsin
    paylasim: bool = False                            # gemiler unitelerin toplam gucunu paylasir, iskelede birden cok unite olabilir

    def __post_init__(self):
        for ad, (alt, ust) in GIRDI_SINIR.items():
            if not alt <= getattr(self, ad) <= ust:
                raise ValueError(f"{ad} {alt:g} ile {ust:g} arasinda olmali")


ONERI = Girdi(baglanti_dk=0, bekleme_oteli=False, gece_sarji=False)      # oneri Ek 2'deki model, karsilastirma icin


def load(data_dir: Path = DATA) -> dict:
    return {
        "seferler": pd.read_csv(data_dir / "seferler.csv"),
        "enerji": pd.read_csv(data_dir / "sefer_enerji.csv"),
        "iskeleler": pd.read_csv(data_dir / "iskeleler.csv"),
    }


def bos_seyir_suresi(sef: pd.DataFrame, dist, cls: str, a: str, b: str) -> int:
    """Bos seyir suresi (dk): o gunun tarifesinde ayni iskele ciftinin medyani, yoksa sinif hizindan."""
    same = sef[((sef.dep_pier_id == a) & (sef.arr_pier_id == b)) | ((sef.dep_pier_id == b) & (sef.arr_pier_id == a))]
    if len(same):
        return int((same.arr_min - same.dep_min).median())
    return int(round(2 * sentetik.MANEUVER_MIN + 60 * dist(a, b) / (0.9 * sentetik.SINIFLAR[cls].v_max_kn))) + 1


def build_instance(d: dict, lines: list[str] | None = None, day: str = "hafta_ici",
                   scenario: Scenario = BASE, name: str | None = None, girdi: Girdi = Girdi()) -> Instance:
    sef = d["seferler"]
    sef = sef[sef.day_type == day]
    if lines:
        sef = sef[sef.line_id.isin(lines)]
    P = {r.pier_id: {"pier_id": r.pier_id, "lat": r.lat, "lon": r.lon} for r in d["iskeleler"].itertuples()}
    cls_of = dict(zip(sef.line_id, sef.vessel_class))

    def dist(a, b):
        return iskele.distance_nm(P[a], P[b])

    def dh_dur(cls, a, b):
        return bos_seyir_suresi(sef, dist, cls, a, b)

    siniflar = {k: replace(c, p_ref_kw=c.p_ref_kw * girdi.guc, hotel_kw=c.hotel_kw * girdi.otel)
                for k, c in sentetik.SINIFLAR.items()}
    csv_enerjisi = (girdi.guc, girdi.otel, girdi.us) == (1.0, 1.0, 3.0)
    legs = sef.to_dict("records")
    chains, deadheads = zincir.build_chains(legs, cls_of, dist, dh_dur, allow_deadhead=True,
                                            min_turn_min=girdi.donus_dk, max_deadhead_nm=girdi.bos_seyir_nm)
    en = d["enerji"].set_index("trip_id")
    margin = scenario.params()["weather_margin"]
    trip_info = {lg["trip_id"]: lg for lg in legs}
    for dh in deadheads:
        trip_info[dh["trip_id"]] = dh
    vessels: dict[str, list[Trip]] = {}
    vcls, mech, hesap = {}, {}, {}
    for r in chains:
        tid = r["trip_id"]
        if csv_enerjisi and tid in en.index:
            e_kwh = float(en.at[tid, "energy_kwh"])
            m_kwh = float(en.at[tid, "mech_kwh"]) + float(en.at[tid, "hotel_kwh"])
        else:   # bos seyir ya da degistirilmis guc girdisi
            info = trip_info[tid]
            key = (r["vessel_class"], info["distance_nm"], info["arr_min"] - info["dep_min"])
            if key not in hesap:
                hesap[key] = sentetik.leg_energy(key[1], key[2], siniflar[key[0]], n_exp=girdi.us)
            e = hesap[key]
            e_kwh, m_kwh = e["energy_kwh"], e["mech_kwh"] + e["hotel_kwh"]
        bekleme = siniflar[r["vessel_class"]].hotel_kw * r["wait_min"] / 60 if girdi.bekleme_oteli else 0.0      # hava payi uygulanmaz
        mech[tid] = m_kwh * (1 + margin) + bekleme
        vessels.setdefault(r["vessel_id"], []).append(
            Trip(tid, round(e_kwh * (1 + margin), 3), max(0, r["wait_min"] - girdi.baglanti_dk) / 60.0, r["wait_pier_id"],
                 int(trip_info[tid]["arr_min"]) + girdi.baglanti_dk, round(bekleme, 3)))
        vcls[r["vessel_id"]] = r["vessel_class"]
    piers = sorted(set(sef.dep_pier_id) | set(sef.arr_pier_id))
    classes = sorted(set(vcls.values()))
    p = scenario.params()
    ceza = girdi.ceza_tl if scenario.sevk == "E" else p["unmet_cost"]
    inst = Instance(
        piers=piers, charger_kw=p["charger_kw"], charger_cost=[c * girdi.sarj_maliyet for c in p["charger_cost"]], classes=classes,
        vessels=[Vessel(v, vcls[v], t) for v, t in vessels.items()],
        battery_levels_kwh=p["battery_levels_kwh"], battery_cost_per_kwh=p["battery_cost_per_kwh"] * girdi.batarya_maliyet,
        elec_price=girdi.elektrik_tl, unmet_cost=ceza, days=p["days"], eta_c=p["eta_c"],
        c_max=p["c_max"], soc_min=p["soc_min"], soc_max=p["soc_max"], battery_max_kwh=p["battery_max_kwh"], gece_sarji=girdi.gece_sarji,
        name=name or f"{'+'.join(lines) if lines else 'TUM_AG'}_{day}_{scenario.code}",
        notes={"mech_kwh": mech, "scenario": scenario.code, "deadheads": len(deadheads), "legs": trip_info,
               "siniflar": siniflar, "us": girdi.us, "hava_payi": margin,
               "sentetik": "Enerji, zincir ve maliyetler sentetiktir; bkz. docs/SENTETIK_VERI.md"},
    )
    return paylasimli_ornek(inst, EN_FAZLA_ADET) if girdi.paylasim else inst


def yillik_ornek(d: dict, lines: list[str] | None = None, scenario: Scenario = BASE, name: str | None = None, girdi: Girdi = Girdi()) -> Instance:
    """Hafta ici, cumartesi ve pazari birlikte iceren ornek: unite ve batarya karari ortak, isletme gideri gun sayisiyla agirlikli.

    Her gun tipinin zincirleri ayri gemilerdir; batarya, sinif basina en kalabalik gundeki gemi sayisi kadar alinir.
    """
    if girdi.paylasim:
        raise ValueError("Unite paylasimi (kisit 8) gun tiplerini ayirmaz; birlikte kullanilamaz")
    gunler = {g: build_instance(d, lines, g, scenario, girdi=girdi) for g in senaryo.GUN_SAYISI}
    vessels, mech, legs = [], {}, {}
    for g, inst in gunler.items():
        for v in inst.vessels:      # kimliklere gun eklenir; bos seyir adlari gunler arasinda cakisir
            vessels.append(replace(v, vessel_id=f"{g}:{v.vessel_id}", pay=senaryo.GUN_SAYISI[g] / inst.days,
                                   trips=[replace(t, trip_id=f"{g}:{t.trip_id}") for t in v.trips]))
        mech |= {f"{g}:{t}": x for t, x in inst.notes["mech_kwh"].items()}
        legs |= {f"{g}:{t}": x for t, x in inst.notes["legs"].items()}
    classes = sorted({v.vessel_class for v in vessels})
    ilk = gunler["hafta_ici"]
    return replace(ilk, piers=sorted({i for inst in gunler.values() for i in inst.piers}), classes=classes, vessels=vessels,
                   filo={k: max(inst.n_k(k) for inst in gunler.values()) for k in classes},
                   name=name or f"{'+'.join(lines) if lines else 'TUM_AG'}_yillik_{scenario.code}",
                   notes=ilk.notes | {"mech_kwh": mech, "legs": legs, "deadheads": sum(i.notes["deadheads"] for i in gunler.values())})
