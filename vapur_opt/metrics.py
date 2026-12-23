"""Performans gostergeleri (oneri Ek 5)."""
from __future__ import annotations

from . import energy
from .instance import Instance
from .simulate import eksigi_yerlestir, simulate

EPS = 1e-3


def electric_share(inst: Instance, sol: dict) -> float:
    """Re: bataryadan karsilanamayan enerji olmadan (u = 0) tamamlanan seferlerin orani (%).

    Cozumun kendi u dagilimi kullanilmaz: maliyet yalnizca toplam u'ya bagli oldugundan MILP eksik
    enerjinin tamamini tek sefere yigabilir ve Re oldugundan yuksek cikar. Ayni sarj/batarya karari
    simule edilir; eksik enerji, bataryanin yetmedigi seferde sayilir.
    """
    if inst.charger_adet:
        tr = eksigi_yerlestir(inst, sol["battery_kwh"], sol["trajectories"])
    else:
        tr = simulate(inst, sol["chargers"], sol["battery_kwh"], "ihtiyac")["trajectories"]
    ok = sum(v.pay * sum(u <= EPS for u in tr[v.vessel_id]["u"]) for v in inst.vessels)
    return 100.0 * ok / sum(v.pay * len(v.trips) for v in inst.vessels)


def charger_share(inst: Instance, sol: dict) -> float:
    """Ri: sarj unitesi kurulan iskele sayisinin aday iskele sayisina orani (%)."""
    return 100.0 * len(sol["chargers"]) / len(inst.piers)


def optimality_gap(z_ga: float, z_milp: float) -> float:
    return 100.0 * (z_ga - z_milp) / z_milp


def co2_t_per_year(inst: Instance, sol: dict, ef_kg_per_kwh: float = energy.GRID_EF_DAGITIM_2022,
                   drivetrain_eff: float = 0.90) -> dict:
    """Ek 5: dizel referans emisyonu, elektrikli isletme emisyonu ve yillik CO2 azaltimi (t/yil).

    Dizel referans: tum seferlerin sevk (mekanik) + otel yuku enerjisi (inst.notes['mech_kwh']);
    dizel gemide otel yuku de dizel jeneratorden karsilandigi icin referansa eklenir.
    Elektrikli isletme: sebekeden cekilen enerji = gun ici sarj (q / eta_c) + gece sarji
    (gun sonu enerjisini SoC_max'a tamamlama / eta_c). Karsilanamayan enerji (u) hibritte
    dizel yardimci guçle uretilir ve dizel emisyonuna eklenir.
    """
    mech = inst.notes.get("mech_kwh", {})
    ref = sum(v.pay * energy.diesel_co2_kg(mech.get(t.trip_id, 0.0)) for v in inst.vessels for t in v.trips)
    grid = residual = 0.0
    for v in inst.vessels:
        tr = sol["trajectories"][v.vessel_id]
        Bk = sol["battery_kwh"][v.vessel_class]
        grid += v.pay * sum(tr["q"]) / inst.eta_c
        grid += v.pay * max(0.0, inst.soc_max * Bk - tr["E"][-1]) / inst.eta_c
        residual += v.pay * energy.diesel_co2_kg(sum(tr["u"]) * drivetrain_eff)
    elec = energy.grid_co2_kg(grid, ef_kg_per_kwh) + residual
    return {"diesel_ref_t": ref * inst.days / 1000, "electric_t": elec * inst.days / 1000,
            "reduction_t": (ref - elec) * inst.days / 1000, "grid_mwh_per_year": grid * inst.days / 1000}
