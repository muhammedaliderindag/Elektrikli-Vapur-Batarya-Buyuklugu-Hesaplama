"""Batarya kapasitesinin neye gore belirlendigi: gemi basina gereken kapasite ve duzey karsilastirmasi.

Sarj yerlesimi sabitken bir geminin gun boyu enerji dengesi gun basindan kritik varisa kadar
    B = (harcanan - sarj edilen) / (SoC_max - SoC_min)
verir; gece modelinde uniteli iskeleden donus ve oraya gidis de harcanana girer. Sarj edilebilen enerji de B'ye bagli oldugu icin (kisit 3 ve 5) B ikiye bolmeyle bulunur.
Sinifin bataryasini, ihtiyaci en yuksek olan gemi belirler.
"""
from __future__ import annotations

from . import sentetik
from .instance import Instance, Vessel
from .metrics import EPS
from .senaryo import DRIVETRAIN_EFF
from .simulate import _gun, eksik_kwh, simulate

HASSASIYET_KWH = 0.05


def _gece_yolu(inst: Instance, sarj: dict[str, int], v: Vessel) -> tuple[float, float]:
    """(sabah uniteli iskeleden ilk kalkisa, aksam uniteli iskeleye) bos seyir enerjisi, kWh."""
    for g in inst.gece:
        if v.vessel_id in g.sabah and sarj:
            once = next(a for a, b in g.sabah.items() if b == v.vessel_id)
            return tuple(next(yol[n] for i, yol in g.yol[a].items() if i in sarj) for a, n in ((once, 1), (v.vessel_id, 0)))
    return 0.0, 0.0


def _tek_gemi(inst: Instance, sarj: dict[str, int], v: Vessel, kwh: float, gece_yolu: tuple[float, float] | None = None) -> dict:
    """Gemi uniteleri tek basina kullanirken ve gece tam dolarken gunu; gece_u: gece bos seyrinde yetmeyen enerji."""
    donus, gidis = gece_yolu or _gece_yolu(inst, sarj, v)
    alt, bas = inst.soc_min * kwh, inst.soc_max * kwh - donus
    t = _gun(inst, sarj, v, kwh, max(alt, bas), "ihtiyac", gidis)
    return t | {"gece_u": max(0.0, alt - bas) + max(0.0, alt + gidis - t["E"][-1])}


def gereken_kwh(inst: Instance, sarj: dict[str, int], v: Vessel) -> float:
    """Geminin butun seferlerini bataryayla yapabildigi en kucuk kapasite (fiziksel ust sinir uygulanmaz)."""
    yol = _gece_yolu(inst, sarj, v)
    alt, ust = 0.0, (sum(yol) + sum(t.energy_kwh + t.otel_kwh for t in v.trips)) / (inst.soc_max - inst.soc_min)   # ust: hic gunduz sarji yok
    while ust - alt > HASSASIYET_KWH:
        orta = (alt + ust) / 2
        t = _tek_gemi(inst, sarj, v, orta, yol)
        if sum(t["u"]) + t["gece_u"] <= 1e-6:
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
    donus, gidis = _gece_yolu(inst, sarj, v)
    aksam = bool(tr["E"][-1] - gidis < varis[kritik] - 1e-6)      # batarya en cok aksam uniteli iskeleye varinca bosaliyor
    if aksam:
        kritik = len(varis) - 1
    en_agir = max(range(kritik + 1), key=lambda s: v.trips[s].energy_kwh)
    return {
        "gemiler": [{"id": g.vessel_id, "gereken_kwh": round(b, 1)} for b, g in gemiler],
        "gereken_kwh": B, "yeten_duzey": next((d for d in inst.levels_for(k) if d >= B - HASSASIYET_KWH), None),
        "ust_sinir_kwh": max(inst.levels_for(k)), "gemi": v.vessel_id,
        "harcanan_kwh": donus + sum(t.energy_kwh for t in v.trips[:kritik + 1]) + sum(t.otel_kwh for t in v.trips[:kritik]) + (v.trips[-1].otel_kwh + gidis if aksam else 0.0),
        "gece_yolu_kwh": donus + (gidis if aksam else 0.0), "aksam": aksam, "sarj_kwh": sum(tr["q"][:kritik]),
        "kritik": _bacak_hesabi(inst, v, kritik), "ornek_bacak": _bacak_hesabi(inst, v, en_agir),
    }


def duzey_tablosu(inst: Instance, sarj: dict[str, int], batarya: dict[str, float], k: str, kural: str) -> list[dict]:
    """k sinifinin her batarya duzeyi icin sonuc; sarj yerlesimi ve diger siniflar sabit."""
    out = []
    for d in inst.levels_for(k):
        sol = simulate(inst, sarj, {**batarya, k: d}, kural)
        eksik = eksik_kwh(sol)
        u = [eksik[v.vessel_id] for v in inst.vessels if v.vessel_class == k]
        out.append({"kwh": d, "Z_tl": sol["objective"], "batarya_tl": inst.batarya_tl(k, d),
                    "eksik_kwh_gun": float(sum(u)), "yetmeyen_gemi": sum(bool(x > EPS) for x in u)})
    return out
