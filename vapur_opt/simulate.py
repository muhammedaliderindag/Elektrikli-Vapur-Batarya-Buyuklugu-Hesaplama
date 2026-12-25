"""Verilen sarj iskelesi ve batarya secimi icin acgozlu sarj simulasyonu (oneri Ek 2, GA degerlendirmesi).

Kural: Gemi gune dolu bataryayla (SoC_max) baslar. Her seferden sonra doluluk
SoC_min altina dusecekse eksik kisim karsilanamayan enerji (u) sayilir. Sarj
unitesi olan iskelede bekleme suresinin, sarj gucunun, sarj orani sinirinin ve
SoC_max'in izin verdigi kadar sarj edilir; iskeledeki otel yuku bu sirada cekilir.
"""
from __future__ import annotations

from .instance import Instance, Trip
from .milp import solve_milp


def _bekle(inst: Instance, B: float, sonra: float, t: Trip, q: float) -> tuple[float, float]:
    """Varistan sonra (doluluk 'sonra') bekleme bitince (doluluk, karsilanamayan otel yuku)."""
    E = sonra - t.otel_kwh + q
    u = max(0.0, inst.soc_min * B - E)
    return E + u, u


def simulate(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float],
             rule: str = "maks") -> dict:
    """rule="maks": izin verilen en fazla sarj (oneri Ek 2).
    rule="ihtiyac": en fazla, zincirin kalan seferleri icin gereken kadar sarj
    (gun sonunda gereksiz doldurmayi onler; elektrikli sefer orani degismez).
    Unite paylasimi aciksa (inst.charger_adet) kural kullanilmaz, en ucuz dagitim aranir.
    """
    if inst.charger_adet:
        return _paylasimli(inst, chargers, battery_kwh)
    trajectories = {}
    elec_kwh = 0.0
    unmet_kwh = 0.0
    gece_kwh = 0.0
    for v in inst.vessels:
        Bk = battery_kwh[v.vessel_class]
        E = inst.soc_max * Bk
        Es, qs, us = [E], [], []
        remaining = [sum(t.energy_kwh + t.otel_kwh for t in v.trips[s + 1:]) for s in range(len(v.trips))]
        for s, t in enumerate(v.trips):
            after = E - t.energy_kwh
            u = max(0.0, inst.soc_min * Bk - after)
            after += u
            q = 0.0
            j = chargers.get(t.wait_pier)
            if j is not None and t.wait_h > 0:
                q = min(
                    inst.eta_c * t.wait_h * inst.charger_kw[j],
                    inst.c_max * t.wait_h * Bk,
                    max(0.0, inst.soc_max * Bk - after + t.otel_kwh),
                )
                if rule == "ihtiyac":
                    q = min(q, max(0.0, remaining[s] + inst.soc_min * Bk - after + t.otel_kwh))
            E, ek = _bekle(inst, Bk, after, t, q)
            u += ek
            Es.append(E); qs.append(q); us.append(u)
            elec_kwh += v.pay * q / inst.eta_c
            unmet_kwh += v.pay * u
        gece_kwh += v.pay * (inst.soc_max * Bk - E) / inst.eta_c
        trajectories[v.vessel_id] = {"E": Es, "q": qs, "u": us}

    return _sonuc(inst, chargers, battery_kwh, trajectories, elec_kwh, gece_kwh, unmet_kwh)


def _sonuc(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float], trajectories: dict,
           elec_kwh: float, gece_kwh: float, unmet_kwh: float) -> dict:
    capex = sum(inst.charger_cost[j] for j in chargers.values())
    capex += sum(inst.battery_cost_per_kwh * inst.n_k(k) * battery_kwh[k] for k in inst.classes)
    if inst.gece_sarji:
        elec_kwh += gece_kwh
    opex = inst.days * (inst.elec_price * elec_kwh + inst.unmet_cost * unmet_kwh)
    return {"objective": capex + opex, "trajectories": trajectories,
            "chargers": dict(chargers), "battery_kwh": dict(battery_kwh)}



def eksigi_yerlestir(inst: Instance, battery_kwh: dict[str, float], trajectories: dict) -> dict:
    """Ayni q ile gunu yeniden yurutur; eksik enerji (u) bataryanin gercekten yetmedigi seferde sayilir.

    LP ve MILP yalnizca toplam u'ya bakar, onu gemi icinde herhangi bir sefere yazabilir.
    """
    out = {}
    for v in inst.vessels:
        B, qs = battery_kwh[v.vessel_class], trajectories[v.vessel_id]["q"]
        Es, us = [inst.soc_max * B], []
        for t, q in zip(v.trips, qs):
            sonra = Es[-1] - t.energy_kwh
            u = max(0.0, inst.soc_min * B - sonra)
            son, ek = _bekle(inst, B, sonra + u, t, q)
            us.append(u + ek)
            Es.append(son)
        out[v.vessel_id] = {"E": Es, "q": qs, "u": us}
    return out


def _paylasimli(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float]) -> dict:
    """Gemiler unitelerin toplam gucunu paylasirken maliyeti en dusuk sarj dagitimi (LP).

    shortcut: cagri basina yaklasik 0,7 sn (tum ag); GA gibi binlerce degerlendirme gerekirse hizli bir dagitim kurali yazilmali.
    """
    s = solve_milp(inst, sabit=(chargers, battery_kwh))
    traj = {g: t | {"q": [max(0.0, q) for q in t["q"]]} for g, t in s["trajectories"].items()}
    traj = eksigi_yerlestir(inst, battery_kwh, traj)
    gece = sum(inst.soc_max * battery_kwh[v.vessel_class] - traj[v.vessel_id]["E"][-1] for v in inst.vessels) / inst.eta_c
    return _sonuc(inst, chargers, battery_kwh, traj, sum(sum(t["q"]) for t in traj.values()) / inst.eta_c, gece,
                  sum(sum(t["u"]) for t in traj.values())) | {"cizelge": s["cizelge"]}
