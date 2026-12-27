"""Performans gostergeleri (oneri Ek 5)."""
from __future__ import annotations

from dataclasses import replace

from . import energy
from .instance import Instance
from .simulate import eksigi_yerlestir, eksik_kwh, simulate

EPS = 1e-3


def _tamamlanan(inst: Instance, sol: dict) -> list[tuple[float, str, bool]]:
    """Her yolculu bacak icin (gun payi, gemi hareketi, bataryayla tamamlandi mi). Bos seyir sayilmaz.

    Bataryadan karsilanamayan enerji yoksa (u = 0) bacak tamamlanmistir. Cozumun kendi u dagilimi kullanilmaz: maliyet yalnizca toplam u'ya bagli oldugundan MILP eksik
    enerjinin tamamini tek sefere yigabilir ve Re oldugundan yuksek cikar. Ayni sarj/batarya karari
    simule edilir; eksik enerji, bataryanin yetmedigi seferde sayilir.
    """
    if inst.charger_adet:
        tr = eksigi_yerlestir(inst, sol)["trajectories"]
    else:
        tr = simulate(inst, sol["chargers"], sol["battery_kwh"], "ihtiyac")["trajectories"]
    legs = inst.notes.get("legs", {})
    return [(v.pay, (v.vessel_id, legs.get(t.trip_id, {}).get("run_id", t.trip_id)), u <= EPS) for v in inst.vessels for t, u in zip(v.trips, tr[v.vessel_id]["u"])
            if legs.get(t.trip_id, {}).get("line_id") != "BOS"]


def electric_share(inst: Instance, sol: dict) -> float:
    """Re: bataryadan karsilanamayan enerji olmadan tamamlanan yolculu bacaklarin orani (%)."""
    b = _tamamlanan(inst, sol)
    return 100.0 * sum(p for p, _, ok in b if ok) / sum(p for p, *_ in b)


def sailing_share(inst: Instance, sol: dict) -> float:
    """Butun bacaklari bataryayla tamamlanan gemi hareketlerinin (tarifedeki bir kalkistan son varisa) orani (%)."""
    h: dict = {}
    for p, ad, ok in _tamamlanan(inst, sol):
        h[ad] = (p, ok and h.get(ad, (p, True))[1])
    return 100.0 * sum(p for p, ok in h.values() if ok) / sum(p for p, _ in h.values())


def yapilamayan_seferler(inst: Instance, sol: dict) -> list[dict]:
    """Bataryayla tamamlanamayan yolculu bacaklar (Re'nin saymadiklari) ve nedenleri.

    Neden, tek basina degisince o bacagi elektrikli yapan seydir: sinifin en buyuk bataryasi, her iskelede en guclu unite ya da
    uniteli iskelelerde bataryayi dolduracak kadar uzun bekleme. Birden cok neden cikabilir; hicbiri tek basina yetmiyorsa liste bostur.
    """
    sarj, bat, legs = sol["chargers"], sol["battery_kwh"], inst.notes.get("legs", {})

    def eksik(ornek: Instance, unite: dict, batarya: dict) -> dict:
        tr = simulate(ornek, unite, batarya, "ihtiyac")["trajectories"]
        return {t.trip_id: u for v in ornek.vessels for t, u in zip(v.trips, tr[v.vessel_id]["u"])}

    yalin = replace(inst, charger_adet=None)      # paylasim aciksa nedenler gemi basina guc siniriyla aranir
    if inst.charger_adet:
        tr = eksigi_yerlestir(inst, sol)["trajectories"]
        simdi = {t.trip_id: u for v in inst.vessels for t, u in zip(v.trips, tr[v.vessel_id]["u"])}
    else:
        simdi = eksik(yalin, sarj, bat)
    if max(simdi.values()) <= EPS:
        return []
    guclu = max(range(len(inst.charger_kw)), key=lambda j: inst.charger_kw[j])
    uzun = replace(yalin, vessels=[replace(v, trips=[replace(t, wait_h=24.0) if t.wait_pier in sarj else t for t in v.trips]) for v in inst.vessels])
    dene = {"Batarya küçük": eksik(yalin, sarj, {k: max(inst.levels_for(k)) for k in inst.classes}),
            "Ünite yok ya da zayıf": eksik(yalin, dict.fromkeys(inst.piers, guclu), bat),
            "Bekleme kısa": eksik(uzun, sarj, bat)}
    if inst.charger_adet:
        dene = {"Ünite paylaşılıyor": eksik(yalin, sarj, bat)} | dene
    out = []
    for v in inst.vessels:
        for t in v.trips:
            b = legs.get(t.trip_id, {})
            if simdi[t.trip_id] > EPS and b.get("line_id") != "BOS":
                out.append({"gemi": v.vessel_id, "sinif": v.vessel_class, "sefer": t.trip_id, "hat": b.get("line_id"), "kalkis": b.get("dep_pier_id"), "varis": b.get("arr_pier_id"),
                            "t0": b.get("dep_min"), "t1": b.get("arr_min"), "eksik_kwh": float(simdi[t.trip_id]), "nedenler": [ad for ad, u in dene.items() if u[t.trip_id] <= EPS]})
    return out


def charger_share(inst: Instance, sol: dict) -> float:
    """Ri: sarj unitesi kurulan iskele sayisinin aday iskele sayisina orani (%)."""
    return 100.0 * len(sol["chargers"]) / len(inst.piers)


def optimality_gap(z_ga: float, z_milp: float) -> float:
    return 100.0 * (z_ga - z_milp) / z_milp


def co2_t_per_year(inst: Instance, sol: dict, ef_kg_per_kwh: float = energy.GRID_EF_DAGITIM,
                   drivetrain_eff: float = 0.90) -> dict:
    """Ek 5: dizel referans emisyonu, elektrikli isletme emisyonu ve yillik CO2 azaltimi (t/yil).

    Dizel referans: tum seferlerin sevk (mekanik) + otel yuku enerjisi (inst.notes['mech_kwh']);
    dizel gemide otel yuku de dizel jeneratorden karsilandigi icin referansa eklenir.
    Elektrikli isletme: sebekeden cekilen enerji = gun ici sarj (q / eta_c) + gece sarji
    (gece modeli yoksa gun sonu enerjisini SoC_max'a tamamlama / eta_c). Gece bos seyri dizel referansa girmez. Karsilanamayan enerji (u) hibritte
    dizel yardimci guçle uretilir ve dizel emisyonuna eklenir.
    """
    mech = inst.notes.get("mech_kwh", {})
    ref = sum(v.pay * energy.diesel_co2_kg(mech.get(t.trip_id, 0.0)) for v in inst.vessels for t in v.trips)
    grid = residual = 0.0
    eksik = eksik_kwh(sol)
    for v in inst.vessels:
        tr = sol["trajectories"][v.vessel_id]
        Bk = sol["battery_kwh"][v.vessel_class]
        grid += v.pay * sum(tr["q"]) / inst.eta_c
        grid += v.pay * (sol["gece"][v.vessel_id]["q"] if inst.gece else max(0.0, inst.soc_max * Bk - tr["E"][-1])) / inst.eta_c
        residual += v.pay * energy.diesel_co2_kg(eksik[v.vessel_id] * drivetrain_eff)
    elec = energy.grid_co2_kg(grid, ef_kg_per_kwh) + residual
    return {"diesel_ref_t": ref * inst.days / 1000, "electric_t": elec * inst.days / 1000,
            "reduction_t": (ref - elec) * inst.days / 1000, "grid_mwh_per_year": grid * inst.days / 1000}
