"""Sarj iskelesi secimi ve batarya kapasitesi icin MILP modeli (oneri Ek 2).

Kisitlar (1)-(7) oneri Ek 2'deki numaralarla ayni sirada kodlanmistir. Trip.otel_kwh > 0 ise bekleme sonunda da (2) aranir.
(8) gunduz, (9) gece unite gucunun paylasimidir; inst.gece doluysa (7)'nin yerini (9) alir.
Cozucu: PuLP uzerinden acik kaynak HiGHS.
"""
from __future__ import annotations

import time
from collections import defaultdict

import highspy
import pulp

from .instance import Instance


class _HiGHS(pulp.HiGHS):
    """HiGHS'e bilinen bir karari (tamsayi degiskenlerin degerleri) baslangic olarak verir; kalanini cozucu tamamlar."""
    baslangic: dict = {}

    def callSolver(self, lp):
        if self.baslangic:
            lp.solverModel.setSolution(len(self.baslangic), [d.index for d in self.baslangic], list(self.baslangic.values()))
        super().callSolver(lp)


def gece_yerleri(inst: Instance, chargers: dict[str, int]) -> dict[str, tuple[str | None, float, float]]:
    """Gemi -> (geceledigi iskele, oraya gidis kWh, sabah ilk kalkis iskelesine donus kWh): uniteli iskelelerden yolu en az uzatan; hic unite yoksa None."""
    yer = {}
    for g in inst.gece:
        for a, yol in g.yol.items():
            if id(yol) not in yer:
                i = next((i for i in yol if i in chargers), None)
                yer[id(yol)] = (i, *yol[i]) if i else (None, 0.0, 0.0)
    return {a: yer[id(yol)] for g in inst.gece for a, yol in g.yol.items()}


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


def _gece_kisitlari(m: pulp.LpProblem, inst: Instance, x: dict, B: dict, E: dict, sabit: tuple | None) -> dict:
    """(9) Gemi yolunu en az uzatan uniteli iskelede geceler, orada en cok dolana kadar sarj olur ve sabah seferlerini devraldigi geminin ilk iskelesine gider.

    Bir iskelede bir gece verilen enerji, unite gucu x gece suresini asamaz. W, unite yeri x tamsayi oldugunda kendiliginden 0 ya da 1 olur.
    Donen: gemi -> (iskele -> gece sarji, aksam eksigi, sabah eksigi).
    """
    J, gemi, gece = range(len(inst.charger_kw)), {v.vessel_id: v for v in inst.vessels}, {}
    guc = lambda i: pulp.lpSum(inst.charger_kw[j] * (inst.charger_adet[j] if inst.charger_adet else 1) * x[i, j] for j in J)
    yer = gece_yerleri(inst, sabit[0]) if sabit else {}
    W = {}
    for n, g in enumerate(inst.gece):
        yuk = defaultdict(list)
        for a, b in g.sabah.items():
            if a not in gemi:      # tek sinifin incelendigi alt ornek
                continue
            yol, k = g.yol[a], gemi[a].vessel_class
            if sabit:
                w = {yer[a][0]: 1} if yer[a][0] else {}
            elif id(yol) not in W:      # ayni iskeleden ayni iskeleye gidecek gemiler ayni yerde geceler
                w = W[id(yol)] = {i: pulp.LpVariable(f"w_{len(W)}_{i}", 0, 1) for i in yol if i in inst.piers}
                m += pulp.lpSum(w.values()) <= 1, f"c9t_{len(W)}"
                yakin = []
                for i in w:
                    acik = pulp.lpSum(x[i, j] for j in J)
                    yakin.append(w[i])
                    m += w[i] <= acik, f"c9w_{len(W)}_{i}"
                    m += pulp.lpSum(yakin) >= acik, f"c9y_{len(W)}_{i}"
            else:
                w = W[id(yol)]
            q = {i: pulp.LpVariable(f"g_{a}_{i}", 0) for i in w}
            u = [pulp.LpVariable(f"g{ad}_{a}", 0) for ad in ("aksam", "sabah")]
            dolu = (inst.soc_max - inst.soc_min) * max(inst.levels_for(k))
            for i in w:
                if not sabit:
                    m += q[i] <= dolu * w[i], f"c9q_{a}_{i}"
                yuk[i].append(q[i])
            varis = E[a, len(gemi[a].trips)] - pulp.lpSum(yol[i][0] * w[i] for i in w) + u[0]
            m += varis >= inst.soc_min * B[k], f"c9a_{a}"
            m += varis + pulp.lpSum(q.values()) <= inst.soc_max * B[k], f"c9u_{a}"
            m += E[b, 0] == varis + pulp.lpSum(q.values()) - pulp.lpSum(yol[i][1] * w[i] for i in w) + u[1], f"c9_{a}"
            m += E[b, 0] >= inst.soc_min * B[k], f"c9s_{a}"
            gece[a] = (q, *u)
        for i, qs in yuk.items():
            m += pulp.lpSum(qs) <= inst.eta_c * g.saat * guc(i), f"c9g_{n}_{i}"
    return gece


def solve_milp(inst: Instance, discrete_battery: bool = True, time_limit_s: int = 300, msg: bool = False,
               max_chargers: int | None = None, mip_gap: float | None = None,
               sabit: tuple[dict[str, int], dict[str, float]] | None = None, cbc: bool = False,
               baslangic: tuple[dict[str, int], dict[str, float]] | None = None) -> dict:
    """max_chargers: odunlesim egrisi icin kurulabilecek en fazla sarj unitesi sayisi (ek kisit).
    sabit: (unite secimi, batarya) verilirse yalnizca sarjin en iyi dagitimi aranir (LP).
    cbc: HiGHS yerine PuLP ile gelen CBC cozer (scripts/dogrulama.py'deki ikinci cozucu karsilastirmasi).
    baslangic: (unite secimi, batarya); cozucunun aramaya basladigi bilinen karar.
    Sure uygun cozum bulunmadan dolarsa "objective" None doner.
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
        if inst.gunluk_kwh:
            raise ValueError("Kullanima bagli batarya omru yalnizca kesikli batarya duzeyleriyle dogrusaldir")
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

    gece = _gece_kisitlari(m, inst, x, B, E, sabit) if inst.gece else {}

    # Amac fonksiyonu
    m += (
        pulp.lpSum(inst.charger_cost[j] * x[i, j] for i in I for j in J)
        + pulp.lpSum(inst.batarya_tl(k, B[k]) if sabit is not None else pulp.lpSum(inst.batarya_tl(k, inst.battery_levels_kwh[l]) * y[k, l] for l in L) if discrete_battery
                     else inst.battery_cost_per_kwh * inst.n_k(k) * B[k] for k in K)
        + inst.days * pulp.lpSum(
            v.pay * inst.elec_price / inst.eta_c * q[v.vessel_id, s] + v.pay * inst.unmet_cost * u[v.vessel_id, s] for v in inst.vessels for s in range(len(v.trips))
        )
        + (inst.days * inst.elec_price / inst.eta_c * pulp.lpSum(
            v.pay * (inst.soc_max * B[v.vessel_class] - E[v.vessel_id, len(v.trips)]) for v in inst.vessels) if inst.gece_sarji and not gece else 0)
        + inst.days * pulp.lpSum(v.pay * (inst.elec_price / inst.eta_c * pulp.lpSum(gece[v.vessel_id][0].values()) + inst.unmet_cost * (gece[v.vessel_id][1] + gece[v.vessel_id][2]))
                                 for v in inst.vessels if gece)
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
        if not gece:
            m += E[vid, 0] == inst.soc_max * Bk, f"c7_{vid}"                             # (7)
    for i in I if sabit is None else ():
        m += pulp.lpSum(x[i, j] for j in J) <= 1, f"c6_{i}"                              # (6)
    r = _paylasim_kisitlari(m, inst, x, B, q, sabit) if inst.charger_adet else {}
    if max_chargers is not None:
        m += pulp.lpSum((inst.charger_adet[j] if inst.charger_adet else 1) * x[i, j] for i in I for j in J) <= max_chargers, "en_fazla_unite"

    opts = {"msg": msg, "timeLimit": time_limit_s}
    if mip_gap is not None:
        opts["gapRel"] = mip_gap
    solver = pulp.PULP_CBC_CMD(**opts) if cbc else _HiGHS(**opts)
    if baslangic and not cbc:
        solver.baslangic = {x[i, j]: float(baslangic[0].get(i) == j) for i in I for j in J} | {y[k, l]: float(inst.battery_levels_kwh[l] == baslangic[1][k]) for k in K for l in L}
    t0 = time.perf_counter()
    m.solve(solver)
    runtime = time.perf_counter() - t0
    if not cbc and sabit is None:
        bilgi = m.solverModel.getInfo()
        sinir = max(0.0, bilgi.mip_dual_bound)      # butun maliyetler artidir
        if bilgi.primal_solution_status != 2:       # sure uygun cozum bulunmadan doldu; degiskenler 0 ya da None'dir
            return {"method": "MILP", "status": "Not Solved", "alt_sinir": sinir, "objective": None, "chargers": {}, "battery_kwh": {k: inst.levels_for(k)[0] for k in K},
                    "runtime_s": runtime, "n_vars": len(m.variables()), "n_cons": len(m.constraints)}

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
    yer = gece_yerleri(inst, chargers)
    gece = {a: {"iskele": yer[a][0], "gidis_kwh": yer[a][1], "donus_kwh": yer[a][2], "q": sum(max(0.0, g.value()) for g in q.values()), "u": [max(0.0, u.value()) for u in us]}
            for a, (q, *us) in gece.items()}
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
        **({"gece": gece} if gece else {}),
        "method": "MILP",
        # Sure sinirinda PuLP durumu yine "Optimal" yazar; kanitlanmamis cozum "Feasible" doner.
        "status": "Feasible" if m.sol_status == pulp.LpSolutionIntegerFeasible else pulp.LpStatus[m.status],
        "alt_sinir": None if cbc else sinir if sabit is None else pulp.value(m.objective),
        "objective": pulp.value(m.objective),
        "chargers": chargers,
        "battery_kwh": battery,
        "trajectories": traj,
        "runtime_s": runtime,
        "n_vars": len(m.variables()),
        "n_cons": len(m.constraints),
    }
