"""Batarya kapasitesinin neye gore belirlendigi: gemi basina gereken kapasite ve duzey karsilastirmasi.

Sarj yerlesimi sabitken bir geminin gun boyu enerji dengesi gun basindan kritik varisa kadar
    B = (harcanan - sarj edilen) / (SoC_max - SoC_min)
verir. Sarj edilebilen enerji de B'ye bagli oldugu icin (kisit 3 ve 5) B ikiye bolmeyle bulunur.
Sinifin bataryasini, ihtiyaci en yuksek olan gemi belirler.
"""
from __future__ import annotations

from dataclasses import replace

from . import sentetik
from .instance import Instance, Vessel
from .metrics import EPS
from .senaryo import DRIVETRAIN_EFF
from .simulate import simulate

HASSASIYET_KWH = 0.05


def _tek_gemi(inst: Instance, sarj: dict[str, int], v: Vessel, kwh: float) -> dict:
    tek = replace(inst, vessels=[v], classes=[v.vessel_class], charger_adet=None)      # gemi tek basina, paylasacak kimse yok
    return simulate(tek, sarj, {v.vessel_class: kwh}, "ihtiyac")["trajectories"][v.vessel_id]


def gereken_kwh(inst: Instance, sarj: dict[str, int], v: Vessel) -> float:
    """Geminin butun seferlerini bataryayla yapabildigi en kucuk kapasite (fiziksel ust sinir uygulanmaz)."""
    alt, ust = 0.0, sum(t.energy_kwh + t.otel_kwh for t in v.trips) / (inst.soc_max - inst.soc_min)   # ust: hic sarj yok
    while ust - alt > HASSASIYET_KWH:
        orta = (alt + ust) / 2
        if sum(_tek_gemi(inst, sarj, v, orta)["u"]) <= 1e-6:
            ust = orta
        else:
            alt = orta
    return ust


def _bacak_hesabi(inst: Instance, v: Vessel, s: int) -> dict:
    """Bir bacagin enerjisini ara degerleriyle yeniden hesaplar (sentetik.leg_energy)."""
    lg, c = inst.notes["legs"][v.trips[s].trip_id], inst.notes["siniflar"][v.vessel_class]
    e = sentetik.leg_energy(lg["distance_nm"], lg["arr_min"] - lg["dep_min"], c, n_exp=inst.notes["us"])
    return {
        "sira": s, "kalkis": lg["dep_pier_id"], "varis": lg["arr_pier_id"], "t0": int(lg["dep_min"]), "t1": int(lg["arr_min"]),
        "mesafe_nm": float(lg["distance_nm"]), "sure_dk": int(lg["arr_min"] - lg["dep_min"]),
        "seyir_kn": e["max_speed_kn"], "hiz_siniri": bool(e["speed_capped"]),
        "p_ref_kw": c.p_ref_kw, "v_ref_kn": c.v_ref_kn, "us": inst.notes["us"],
        "seyir_kw": c.p_ref_kw * (e["max_speed_kn"] / c.v_ref_kn) ** inst.notes["us"],
        "mekanik_kwh": float(e["mech_kwh"]), "otel_kw": c.hotel_kw, "otel_kwh": e["hotel_kwh"],
        "verim": DRIVETRAIN_EFF, "hava_payi": inst.notes["hava_payi"], "enerji_kwh": v.trips[s].energy_kwh,
        "iskele_kwh": v.trips[s].otel_kwh,      # varistan sonra beklerken cekilen otel yuku
    }


def sinif_hesabi(inst: Instance, sarj: dict[str, int], k: str) -> dict:
    """Siniftaki gemilerin ihtiyaci ve en cok ihtiyaci olan (belirleyen) geminin enerji dengesi."""
    gemiler = sorted(((gereken_kwh(inst, sarj, v), v) for v in inst.vessels if v.vessel_class == k),
                     key=lambda g: (-g[0], g[1].vessel_id))
    B, v = gemiler[0]
    tr = _tek_gemi(inst, sarj, v, B)
    varis = [tr["E"][s] - t.energy_kwh + tr["u"][s] for s, t in enumerate(v.trips)]
    kritik = min(range(len(varis)), key=varis.__getitem__)
    en_agir = max(range(kritik + 1), key=lambda s: v.trips[s].energy_kwh)
    return {
        "gemiler": [{"id": g.vessel_id, "gereken_kwh": round(b, 1)} for b, g in gemiler],
        "gereken_kwh": B, "yeten_duzey": next((d for d in inst.levels_for(k) if d >= B - HASSASIYET_KWH), None),
        "ust_sinir_kwh": max(inst.levels_for(k)), "gemi": v.vessel_id,
        "harcanan_kwh": sum(t.energy_kwh for t in v.trips[:kritik + 1]) + sum(t.otel_kwh for t in v.trips[:kritik]), "sarj_kwh": sum(tr["q"][:kritik]),
        "kritik": _bacak_hesabi(inst, v, kritik), "ornek_bacak": _bacak_hesabi(inst, v, en_agir),
    }


def duzey_tablosu(inst: Instance, sarj: dict[str, int], batarya: dict[str, float], k: str, kural: str) -> list[dict]:
    """k sinifinin her batarya duzeyi icin sonuc; sarj yerlesimi ve diger siniflar sabit."""
    out = []
    for d in inst.levels_for(k):
        sol = simulate(inst, sarj, {**batarya, k: d}, kural)
        u = [sum(sol["trajectories"][v.vessel_id]["u"]) for v in inst.vessels if v.vessel_class == k]
        out.append({"kwh": d, "Z_tl": sol["objective"], "batarya_tl": inst.battery_cost_per_kwh * inst.n_k(k) * d,
                    "eksik_kwh_gun": float(sum(u)), "yetmeyen_gemi": sum(bool(x > EPS) for x in u)})
    return out
