"""Bagimsiz cozum dogrulama betigi (oneri Ek 4, 'Cozum dogrulamasi').

Bir cozumun (sarj uniteleri, batarya kapasiteleri, E/q/u yorungeleri) oneri
Ek 2'deki (1)-(7) kisitlarini sagladigini modelden bagimsiz olarak kontrol eder
ve amac fonksiyonunu yeniden hesaplar.
"""
from __future__ import annotations

import itertools
from collections import defaultdict
from dataclasses import replace

from .instance import Instance
from .simulate import simulate

TOL = 1e-4


def verify(inst: Instance, sol: dict) -> dict:
    errors: list[str] = []
    ch, B, traj = sol["chargers"], sol["battery_kwh"], sol["trajectories"]
    # (6) her iskelede en fazla bir unite: sozluk yapisi geregi saglanir, iskele adlarini kontrol et
    for i in ch:
        if i not in inst.piers:
            errors.append(f"(6) aday olmayan iskelede unite: {i}")
    for k, b in B.items():
        cap = (inst.battery_max_kwh or {}).get(k)
        if cap is not None and b > cap + TOL:
            errors.append(f"batarya ust siniri asildi: {k} {b:.0f} > {cap:.0f}")
    elec = unmet = 0.0
    for v in inst.vessels:
        Bk = B[v.vessel_class]
        E, q, u = traj[v.vessel_id]["E"], traj[v.vessel_id]["q"], traj[v.vessel_id]["u"]
        if abs(E[0] - inst.soc_max * Bk) > TOL * max(1, Bk):
            errors.append(f"(7) {v.vessel_id}: gun basi doluluk {E[0]:.2f} != {inst.soc_max * Bk:.2f}")
        for s, t in enumerate(v.trips):
            after = E[s] - t.energy_kwh + u[s]
            if abs(E[s + 1] - (after - t.otel_kwh + q[s])) > TOL * max(1, Bk):
                errors.append(f"(1) {v.vessel_id}/{s}: enerji dengesi")
            if after < inst.soc_min * Bk - TOL * max(1, Bk):
                errors.append(f"(2) {v.vessel_id}/{s}: alt sinir ihlali ({after:.2f})")
            if E[s + 1] < inst.soc_min * Bk - TOL * max(1, Bk):
                errors.append(f"(2) {v.vessel_id}/{s}: bekleme sonunda alt sinir ihlali ({E[s + 1]:.2f})")
            if after - t.otel_kwh + q[s] > inst.soc_max * Bk + TOL * max(1, Bk):
                errors.append(f"(3) {v.vessel_id}/{s}: ust sinir ihlali")
            j = ch.get(t.wait_pier)
            pmax = inst.eta_c * t.wait_h * inst.charger_kw[j] if j is not None else 0.0
            if q[s] > pmax + TOL * max(1, pmax):
                errors.append(f"(4) {v.vessel_id}/{s}: sarj gucu/iskele ihlali (q={q[s]:.2f}, sinir={pmax:.2f})")
            if q[s] > inst.c_max * t.wait_h * Bk + TOL * max(1, Bk):
                errors.append(f"(5) {v.vessel_id}/{s}: sarj orani ihlali")
            if u[s] < -TOL or q[s] < -TOL:
                errors.append(f"{v.vessel_id}/{s}: negatif q veya u")
            elec += v.pay * q[s] / inst.eta_c
            unmet += v.pay * u[s]
        if inst.gece_sarji:
            elec += v.pay * (inst.soc_max * Bk - E[-1]) / inst.eta_c
    if inst.charger_adet:
        errors += _paylasim_hatalari(inst, sol)
    z = sum(inst.charger_cost[j] for j in ch.values())
    z += sum(inst.battery_cost_per_kwh * inst.n_k(k) * B[k] for k in inst.classes)
    z += inst.days * (inst.elec_price * elec + inst.unmet_cost * unmet)
    rel = abs(z - sol["objective"]) / max(1.0, abs(z))
    if rel > 1e-5:
        errors.append(f"Amac fonksiyonu tutarsiz: bildirilen {sol['objective']:.2f}, yeniden hesaplanan {z:.2f}")
    return {"ok": not errors, "errors": errors, "objective_recomputed": z}


def _paylasim_hatalari(inst: Instance, sol: dict) -> list[str]:
    """(8) Sarj cizelgesi q ile tutarli mi, beklemenin icinde mi, gemi ve iskele guclerini dakika dakika asiyor mu?"""
    errors, ch = [], sol["chargers"]
    iskele: dict[tuple[str, int], float] = defaultdict(float)
    for v in inst.vessels:
        for s, t in enumerate(v.trips):
            q, parca = sol["trajectories"][v.vessel_id]["q"][s], sol["cizelge"].get((v.vessel_id, s), [])
            if abs(sum(p for *_, p in parca) - q) > TOL * max(1, q):
                errors.append(f"(8) {v.vessel_id}/{s}: cizelge q ile tutmuyor")
            if not parca or q <= TOL:
                continue
            a0, b0 = t.bekleme
            sinir = min(inst.eta_c * inst.charger_kw[ch[t.wait_pier]], inst.c_max * sol["battery_kwh"][v.vessel_class]) / 60
            for a, b, p in parca:
                if a < a0 or b > b0 or p > sinir * (b - a) * (1 + TOL) + TOL:
                    errors.append(f"(8) {v.vessel_id}/{s}: gemi sarj hizi ya da bekleme penceresi asildi")
                for dk in range(a, b):
                    iskele[t.wait_pier, dk] += p / (b - a)
    for (i, dk), p in iskele.items():
        toplam = inst.eta_c * inst.charger_kw[ch[i]] * inst.charger_adet[ch[i]] / 60
        if p > toplam * (1 + TOL) + TOL:
            errors.append(f"(8) {i}/{dk}: iskelenin toplam gucu asildi ({60 * p:.0f} > {60 * toplam:.0f} kW)")
    return errors


def tum_secenekler(inst: Instance, en_fazla_unite: int | None = None) -> dict:
    """Butun sarj yerlesimlerini ve batarya duzeylerini deneyerek en dusuk maliyeti bulur (MILP'ten bagimsiz).

    Sarj yerlesimi sabitken siniflarin maliyetleri birbirinden bagimsizdir; her sinifin en iyi bataryasi ayri aranir.
    en_fazla_unite verilirse yalnizca en cok o kadar uniteli yerlesimler denenir.
    """
    if inst.charger_adet and len(inst.classes) > 1:
        raise ValueError("Unite paylasiminda siniflar birbirinden bagimsiz degildir")
    J = range(len(inst.charger_kw))
    parca = {k: replace(inst, classes=[k], vessels=[v for v in inst.vessels if v.vessel_class == k],
                        charger_cost=[0.0] * len(J)) for k in inst.classes}
    ugrak = {k: {t.wait_pier for v in p.vessels for t in v.trips if t.wait_h > 0} for k, p in parca.items()}
    bellek: dict[tuple, tuple[float, float]] = {}

    def sinif_en_iyi(k: str, sarj: dict[str, int]) -> tuple[float, float]:
        key = (k, tuple((i, j) for i, j in sarj.items() if i in ugrak[k]))
        if key not in bellek:
            bellek[key] = min((simulate(parca[k], dict(key[1]), {k: b}, "ihtiyac")["objective"], b) for b in inst.levels_for(k))
        return bellek[key]

    en_iyi, denenen = (float("inf"), {}, {}), 0
    for n in range(min(len(inst.piers), len(inst.piers) if en_fazla_unite is None else en_fazla_unite) + 1):
        for yer in itertools.combinations(inst.piers, n):
            for guc in itertools.product(J, repeat=n):
                sarj = dict(zip(yer, guc))
                sinif = {k: sinif_en_iyi(k, sarj) for k in inst.classes}
                z = sum(inst.charger_cost[j] for j in guc) + sum(c for c, _ in sinif.values())
                denenen += 1
                if z < en_iyi[0]:
                    en_iyi = (z, sarj, {k: b for k, (_, b) in sinif.items()})
    secenek = denenen
    for k in inst.classes:
        secenek *= len(inst.levels_for(k))
    return {"objective": en_iyi[0], "chargers": en_iyi[1], "battery_kwh": en_iyi[2], "secenek": secenek}
