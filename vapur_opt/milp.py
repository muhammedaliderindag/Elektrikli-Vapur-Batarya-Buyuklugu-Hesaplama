"""Sarj iskelesi secimi ve batarya kapasitesi icin MILP modeli (oneri Ek 2).

Kisitlar (1)-(7) oneri Ek 2'deki numaralarla ayni sirada kodlanmistir. Trip.otel_kwh > 0 ise bekleme sonunda da (2) aranir.
Cozucu: PuLP uzerinden acik kaynak HiGHS.
"""
from __future__ import annotations

import time
from collections import defaultdict

import pulp

from .instance import Instance


def _egemen_olunan(inst: Instance) -> set[int]:
    """Paylasimda hicbir zaman secilmesi gerekmeyen secenekler: gemi basina ve toplam gucu en az o kadar olan daha ucuz bir secenek var."""
    s = [(c, -kw, -kw * n) for c, kw, n in zip(inst.charger_cost, inst.charger_kw, inst.charger_adet)]
    return {j for j, a in enumerate(s) if any(b != a and all(x <= y for x, y in zip(b, a)) for b in s)}


def _paylasim_kisitlari(m: pulp.LpProblem, inst: Instance, x: dict, B: dict, q: dict, sabit: tuple | None) -> dict:
    """(8) Bir iskelede ayni anda sarj olan gemiler unitelerin toplam gucunu paylasir.

    Her iskelenin gunu varis ve kalkis anlariyla araliklara bolunur; q, beklemenin araliklarina r olarak dagitilir.
    """
    J, bekleyen, r = range(len(inst.charger_kw)), defaultdict(list), {}
    for v in inst.vessels:
        for s, t in enumerate(v.trips):
            if t.wait_h > 0 and (t.wait_pier in inst.piers if sabit is None else t.wait_pier in sabit[0]):
                bekleyen[t.wait_pier].append((*t.bekleme, v.vessel_id, s, B[v.vessel_class]))
    for i, liste in bekleyen.items():
        for j in _egemen_olunan(inst) if sabit is None else ():
            m += x[i, j] == 0, f"egemen_{i}_{j}"
        anlar = sorted({an for w in liste for an in w[:2]})
        araliklar = [(a, b, [w for w in liste if w[0] <= a and b <= w[1]]) for a, b in zip(anlar, anlar[1:])]
        cakisan = {w[2:4] for *_, ws in araliklar if len(ws) > 1 for w in ws}      # digerlerine (4) ve (5) yeter
        guc, toplam = pulp.lpSum(inst.charger_kw[j] * x[i, j] for j in J), pulp.lpSum(inst.charger_kw[j] * inst.charger_adet[j] * x[i, j] for j in J)
        parca = defaultdict(list)
        for a, b, ws in araliklar:
            saat, burada = (b - a) / 60, []
            for *_, vid, s, Bk in ws:
                if (vid, s) in cakisan:
                    y = r[vid, s, a, b] = pulp.LpVariable(f"r_{vid}_{s}_{a}", lowBound=0)
                    m += y <= inst.eta_c * saat * guc, f"c8g_{vid}_{s}_{a}"
                    m += y <= inst.c_max * saat * Bk, f"c8b_{vid}_{s}_{a}"
                    parca[vid, s].append(y); burada.append(y)
            if len(burada) > 1:
                m += pulp.lpSum(burada) <= inst.eta_c * saat * toplam, f"c8_{i}_{a}"
        for (vid, s), ys in parca.items():
            m += pulp.lpSum(ys) == q[vid, s], f"c8q_{vid}_{s}"
    return r


def solve_milp(inst: Instance, discrete_battery: bool = True, time_limit_s: int = 300, msg: bool = False,
               max_chargers: int | None = None, mip_gap: float | None = None,
               sabit: tuple[dict[str, int], dict[str, float]] | None = None, cbc: bool = False) -> dict:
    """max_chargers: odunlesim egrisi icin kurulabilecek en fazla sarj unitesi sayisi (ek kisit).
    sabit: (unite secimi, batarya) verilirse yalnizca sarjin en iyi dagitimi aranir (LP).
    cbc: HiGHS yerine PuLP ile gelen CBC cozer (scripts/dogrulama.py'deki ikinci cozucu karsilastirmasi).
    """
    m = pulp.LpProblem("sarj_batarya", pulp.LpMinimize)
    I, J, K = inst.piers, range(len(inst.charger_kw)), inst.classes
    L = range(len(inst.battery_levels_kwh))
    bmax = max(inst.battery_levels_kwh)

    x = {(i, j): pulp.LpVariable(f"x_{i}_{j}", cat="Binary") if sabit is None else int(sabit[0].get(i) == j) for i in I for j in J}
    if sabit is not None:
        B = dict(sabit[1])
    elif discrete_battery:
        y = {(k, l): pulp.LpVariable(f"y_{k}_{l}", cat="Binary") for k in K for l in L}
        B = {k: pulp.lpSum(inst.battery_levels_kwh[l] * y[k, l] for l in L) for k in K}
        for k in K:
            m += pulp.lpSum(y[k, l] for l in L) == 1, f"tek_duzey_{k}"
            allowed = inst.levels_for(k)
            for l in L:
                if inst.battery_levels_kwh[l] not in allowed:
                    m += y[k, l] == 0, f"ust_sinir_{k}_{l}"
    else:
        Bv = {k: pulp.LpVariable(f"B_{k}", lowBound=0, upBound=max(inst.levels_for(k))) for k in K}
        B = {k: Bv[k] for k in K}

    E, q, u = {}, {}, {}
    for v in inst.vessels:
        S = len(v.trips)
        for s in range(S + 1):
            E[v.vessel_id, s] = pulp.LpVariable(f"E_{v.vessel_id}_{s}", lowBound=0)
        for s in range(S):
            q[v.vessel_id, s] = pulp.LpVariable(f"q_{v.vessel_id}_{s}", lowBound=0)
            u[v.vessel_id, s] = pulp.LpVariable(f"u_{v.vessel_id}_{s}", lowBound=0)

    # Amac fonksiyonu
    m += (
        pulp.lpSum(inst.charger_cost[j] * x[i, j] for i in I for j in J)
        + pulp.lpSum(inst.battery_cost_per_kwh * inst.n_k(k) * B[k] for k in K)
        + inst.days * pulp.lpSum(
            v.pay * inst.elec_price / inst.eta_c * q[v.vessel_id, s] + v.pay * inst.unmet_cost * u[v.vessel_id, s] for v in inst.vessels for s in range(len(v.trips))
        )
        + (inst.days * inst.elec_price / inst.eta_c * pulp.lpSum(
            v.pay * (inst.soc_max * B[v.vessel_class] - E[v.vessel_id, len(v.trips)]) for v in inst.vessels) if inst.gece_sarji else 0)
    )

    for v in inst.vessels:
        vid, Bk = v.vessel_id, B[v.vessel_class]
        for s, t in enumerate(v.trips):
            after = E[vid, s] - t.energy_kwh + u[vid, s]
            m += E[vid, s + 1] == after - t.otel_kwh + q[vid, s], f"c1_{vid}_{s}"                     # (1)
            m += after >= inst.soc_min * Bk, f"c2_{vid}_{s}"                             # (2)
            if t.otel_kwh:
                m += E[vid, s + 1] >= inst.soc_min * Bk, f"c2b_{vid}_{s}"
            m += after - t.otel_kwh + q[vid, s] <= inst.soc_max * Bk, f"c3_{vid}_{s}"    # (3)
            power = pulp.lpSum(inst.charger_kw[j] * x[t.wait_pier, j] for j in J) if t.wait_pier in I else 0
            m += q[vid, s] <= inst.eta_c * t.wait_h * power, f"c4_{vid}_{s}"           # (4)
            m += q[vid, s] <= inst.c_max * t.wait_h * Bk, f"c5_{vid}_{s}"              # (5)
        m += E[vid, 0] == inst.soc_max * Bk, f"c7_{vid}"                                 # (7)
    for i in I if sabit is None else ():
        m += pulp.lpSum(x[i, j] for j in J) <= 1, f"c6_{i}"                              # (6)
    r = _paylasim_kisitlari(m, inst, x, B, q, sabit) if inst.charger_adet else {}
    if max_chargers is not None:
        m += pulp.lpSum((inst.charger_adet[j] if inst.charger_adet else 1) * x[i, j] for i in I for j in J) <= max_chargers, "en_fazla_unite"

    opts = {"msg": msg, "timeLimit": time_limit_s}
    if mip_gap is not None:
        opts["gapRel"] = mip_gap
    solver = pulp.PULP_CBC_CMD(**opts) if cbc else pulp.HiGHS(**opts)
    t0 = time.perf_counter()
    m.solve(solver)
    runtime = time.perf_counter() - t0

    chargers = {i: j for i in I for j in J if (x[i, j].value() or 0) > 0.5} if sabit is None else dict(sabit[0])
    battery = {k: float(pulp.value(B[k])) if sabit is None else B[k] for k in K}
    traj = {}
    for v in inst.vessels:
        vid, S = v.vessel_id, len(v.trips)
        traj[vid] = {
            "E": [E[vid, s].value() for s in range(S + 1)],
            "q": [q[vid, s].value() for s in range(S)],
            "u": [u[vid, s].value() for s in range(S)],
        }
    cizelge = defaultdict(list)
    for (vid, s, a, b), y in r.items():
        cizelge[vid, s].append((a, b, y.value()))
    if inst.charger_adet:
        for v in inst.vessels:
            for s, t in enumerate(v.trips):
                if (v.vessel_id, s) not in cizelge and traj[v.vessel_id]["q"][s] > 0:
                    cizelge[v.vessel_id, s] = [(*t.bekleme, traj[v.vessel_id]["q"][s])]
    return {
        **({"cizelge": dict(cizelge)} if inst.charger_adet else {}),
        "method": "MILP",
        # Sure sinirinda PuLP durumu yine "Optimal" yazar; kanitlanmamis cozum "Feasible" doner.
        "status": "Feasible" if m.sol_status == pulp.LpSolutionIntegerFeasible else pulp.LpStatus[m.status],
        "alt_sinir": None if cbc else m.solverModel.getInfo().mip_dual_bound if sabit is None else pulp.value(m.objective),
        "objective": pulp.value(m.objective),
        "chargers": chargers,
        "battery_kwh": battery,
        "trajectories": traj,
        "runtime_s": runtime,
        "n_vars": len(m.variables()),
        "n_cons": len(m.constraints),
    }
