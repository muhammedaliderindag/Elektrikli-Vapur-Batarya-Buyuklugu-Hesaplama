"""Verilen sarj iskelesi ve batarya secimi icin acgozlu sarj simulasyonu (oneri Ek 2, GA degerlendirmesi).

Kural: Gemi gune dolu bataryayla (SoC_max) baslar; gece modeli aciksa (inst.gece) geceledigi uniteli iskeleden sabah ilk
iskelesine donus icin harcadigi kadar eksik baslar. Her seferden sonra doluluk
SoC_min altina dusecekse eksik kisim karsilanamayan enerji (u) sayilir. Sarj
unitesi olan iskelede bekleme suresinin, sarj gucunun, sarj orani sinirinin ve
SoC_max'in izin verdigi kadar sarj edilir; iskeledeki otel yuku bu sirada cekilir.
"""
from __future__ import annotations

from collections import defaultdict

from .instance import Instance, Trip, Vessel
from .milp import gece_yerleri, solve_milp

HIZLI_TUR = 12      # hizli gece dagitiminda en cok yineleme


def _bekle(inst: Instance, B: float, sonra: float, t: Trip, q: float) -> tuple[float, float]:
    """Varistan sonra (doluluk 'sonra') bekleme bitince (doluluk, karsilanamayan otel yuku)."""
    E = sonra - t.otel_kwh + q
    u = max(0.0, inst.soc_min * B - E)
    return E + u, u


def _gun(inst: Instance, chargers: dict[str, int], v: Vessel, Bk: float, E: float, rule: str, aksam: float = 0.0) -> dict:
    """Bir geminin E doluluguyla baslayan gunu; aksam: gun bitince uniteli iskeleye gitmek icin gereken enerji ("ihtiyac" kurali bunu da sarj eder)."""
    Es, qs, us = [E], [], []
    alt, ust, orani, ihtiyac = inst.soc_min * Bk, inst.soc_max * Bk, inst.c_max * Bk, rule == "ihtiyac"
    guc = {i: inst.eta_c * inst.charger_kw[j] for i, j in chargers.items()}
    kalan = aksam + sum(t.energy_kwh + t.otel_kwh for t in v.trips) if ihtiyac else 0.0      # gunun bu andan sonraki tuketimi
    for t in v.trips:
        after, u, q = E - t.energy_kwh, 0.0, 0.0
        if after < alt:
            u, after = alt - after, alt
        kalan -= t.energy_kwh + t.otel_kwh
        if t.wait_h > 0 and t.wait_pier in guc:
            q = min(guc[t.wait_pier] * t.wait_h, orani * t.wait_h, max(0.0, ust - after + t.otel_kwh))
            if ihtiyac:
                q = min(q, max(0.0, kalan + alt - after + t.otel_kwh))
        E = after - t.otel_kwh + q
        if E < alt:
            u, E = u + alt - E, alt
        Es.append(E); qs.append(q); us.append(u)
    return {"E": Es, "q": qs, "u": us}


def simulate(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float],
             rule: str = "maks", hizli: bool = False) -> dict:
    """rule="maks": izin verilen en fazla sarj (oneri Ek 2).
    rule="ihtiyac": en fazla, zincirin kalan seferleri icin gereken kadar sarj
    (gun sonunda gereksiz doldurmayi onler; elektrikli sefer orani degismez).
    Unite paylasimi aciksa (inst.charger_adet) kural kullanilmaz, en ucuz dagitim aranir.
    Gece modeli aciksa (inst.gece) ve gece gucu butun gemileri doldurmaya yetmiyorsa da oyle; hizli=True bu durumda kestirim kullanir (GA).
    """
    if inst.charger_adet:
        return _en_ucuz_dagitim(inst, chargers, battery_kwh)
    if inst.gece:
        return _geceli(inst, chargers, battery_kwh, rule, hizli)
    traj = {v.vessel_id: _gun(inst, chargers, v, battery_kwh[v.vessel_class], inst.soc_max * battery_kwh[v.vessel_class], rule) for v in inst.vessels}
    return _sonuc(inst, chargers, battery_kwh, traj)


def _sonuc(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float], traj: dict, gece: dict | None = None) -> dict:
    elec_kwh = unmet_kwh = 0.0
    for v in inst.vessels:
        t = traj[v.vessel_id]
        elec_kwh += v.pay * sum(t["q"]) / inst.eta_c
        unmet_kwh += v.pay * sum(t["u"])
        if gece:
            elec_kwh += v.pay * gece[v.vessel_id]["q"] / inst.eta_c
            unmet_kwh += v.pay * sum(gece[v.vessel_id]["u"])
        elif inst.gece_sarji:
            elec_kwh += v.pay * (inst.soc_max * battery_kwh[v.vessel_class] - t["E"][-1]) / inst.eta_c
    capex = sum(inst.charger_cost[j] for j in chargers.values()) + sum(inst.batarya_tl(k, battery_kwh[k]) for k in inst.classes)
    return {"objective": capex + inst.days * (inst.elec_price * elec_kwh + inst.unmet_cost * unmet_kwh), "trajectories": traj,
            "chargers": dict(chargers), "battery_kwh": dict(battery_kwh)} | ({"gece": gece} if gece else {})


def eksik_kwh(sol: dict) -> dict[str, float]:
    """Gemi basina bataryadan karsilanamayan enerji; gece bos seyrinin eksigi aksam o iskeleden ayrilan gemiye yazilir."""
    gece = sol.get("gece", {})
    return {g: sum(t["u"]) + sum(gece[g]["u"] if g in gece else ()) for g, t in sol["trajectories"].items()}


def _gece_sonu(inst: Instance, B: float, yer: tuple, E: float, q: float | None) -> tuple[dict, float]:
    """Gunu E ile bitiren geminin gecesi ve sabahki doluluk; q None: dolana kadar sarj."""
    i, gidis, donus = yer
    u1 = max(0.0, inst.soc_min * B - (E - gidis))
    varis = E - gidis + u1
    if q is None:
        q = max(0.0, inst.soc_max * B - varis) if i else 0.0
    sabah = varis + q - donus
    u2 = max(0.0, inst.soc_min * B - sabah)
    return {"iskele": i, "gidis_kwh": gidis, "donus_kwh": donus, "q": q, "u": [u1, u2]}, sabah + u2


def _gereken_baslangic(inst: Instance, chargers: dict[str, int], v: Vessel, Bk: float, aksam: float) -> float:
    """Gemi her bekleyiste olabildigince sarj olursa gunu eksiksiz bitirecegi en dusuk sabah dolulugu."""
    E = inst.soc_min * Bk + aksam
    for t in reversed(v.trips):
        j = chargers.get(t.wait_pier)
        q = 0.0 if j is None else t.wait_h * min(inst.eta_c * inst.charger_kw[j], inst.c_max * Bk)
        E = max(inst.soc_min * Bk, min(E, inst.soc_max * Bk) + t.otel_kwh - q) + t.energy_kwh
    return E


def _geceli(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float], rule: str, hizli: bool) -> dict:
    """Gemiler geceyi uniteli iskelede gecirir; bir gun tipinin sabahi, ayni gun tipinin aksamini izler.

    Gece gucu herkesi doldurmaya yetiyorsa dolu baslamak en iyisidir ve sonuc kesindir. Yetmiyorsa enerji LP ile dagitilir (hizli: kestirim).
    """
    yer = gece_yerleri(inst, chargers)
    B = {v.vessel_id: battery_kwh[v.vessel_class] for v in inst.vessels}
    gemi = {v.vessel_id: v for v in inst.vessels}
    sabah = {a: b for g in inst.gece for a, b in g.sabah.items() if a in gemi}
    grup = {a: (n, yer[a][0]) for n, g in enumerate(inst.gece) for a in g.sabah if a in gemi and yer[a][0]}
    sinir = {x: inst.eta_c * inst.gece[x[0]].saat * inst.charger_kw[chargers[x[1]]] for x in grup.values()}

    def yuru(b: str, E: float, kural: str) -> dict:
        return _gun(inst, chargers, gemi[b], B[b], E, kural, yer[b][1])
    for kural in ("maks",) if hizli else dict.fromkeys((rule, "maks")):      # gece yetmiyorsa gunduz olabildigince cok sarj edilir; maliyet kurala bagli degildir
        # unite hic yoksa gece bos seyri sayilmaz: butun enerji zaten karsilanamaz
        bas = {b: max(inst.soc_min * B[b], inst.soc_max * B[b] - yer[a][2]) if yer[a][0] else inst.soc_min * B[b] for a, b in sabah.items()}
        traj = {g: yuru(g, bas[g], kural) for g in gemi}
        gece = {a: _gece_sonu(inst, B[a], yer[a], traj[a]["E"][-1], None)[0] for a in gemi}
        yuk = defaultdict(float)
        for a, x in grup.items():
            yuk[x] += gece[a]["q"]
        dar = {x for x, kwh in yuk.items() if kwh > sinir[x] * (1 + 1e-9)}
        if not dar:
            return _sonuc(inst, chargers, battery_kwh, traj, gece)
    if not hizli:
        return _en_ucuz_dagitim(inst, chargers, battery_kwh)

    # Kestirim: once sabahki gemiyi eksiksiz calistiracak enerji verilir, kalan guc dolmamis bataryalara oranla dagitilir; gun ve gece birlikte yinelenir.
    # shortcut: HIZLI_TUR sonunda gun basi ile onceki gecenin sonu tam esitlenmemis olabilir; GA'nin son cozumu LP ile yeniden hesaplanir.
    gereken = {b: _gereken_baslangic(inst, chargers, gemi[b], B[b], yer[b][1]) for a, b in sabah.items() if grup.get(a) in dar}
    uyeler = defaultdict(list)
    for a, x in grup.items():
        if x in dar:
            uyeler[x].append(a)
    for _ in range(HIZLI_TUR):
        degisen = {}
        for x, ad in uyeler.items():
            dolu = {a: _gece_sonu(inst, B[a], yer[a], traj[a]["E"][-1], None)[0]["q"] for a in ad}
            once = {a: min(dolu[a], max(0.0, gereken[sabah[a]] + yer[a][2] - (inst.soc_max * B[a] - dolu[a]))) for a in ad}
            n, d = sum(once.values()), sum(dolu.values())
            for a in ad:
                q = dolu[a] if d <= sinir[x] else once[a] * sinir[x] / n if n >= sinir[x] else once[a] + (sinir[x] - n) * (dolu[a] - once[a]) / (d - n)
                gece[a], E = _gece_sonu(inst, B[a], yer[a], traj[a]["E"][-1], q)
                if abs(E - traj[sabah[a]]["E"][0]) > 0.1:
                    degisen[sabah[a]] = E
        if not degisen:
            break
        traj |= {b: yuru(b, E, "maks") for b, E in degisen.items()}
    return _sonuc(inst, chargers, battery_kwh, traj, gece)


def eksigi_yerlestir(inst: Instance, sol: dict) -> dict:
    """Ayni sarjla (q) gunu yeniden yurutur; eksik enerji (u) bataryanin gercekten yetmedigi seferde sayilir.

    LP ve MILP yalnizca toplam u'ya bakar, onu gemi icinde herhangi bir sefere yazabilir. Gece modelinde bir gunden artan eksik ertesi sabaha gecer.
    """
    gemi, battery_kwh = {v.vessel_id: v for v in inst.vessels}, sol["battery_kwh"]
    sabah = {a: b for g in inst.gece for a, b in g.sabah.items()}
    traj, gece, bas = {}, {}, {g: sol["trajectories"][g]["E"][0] if inst.gece else inst.soc_max * battery_kwh[v.vessel_class] for g, v in gemi.items()}
    sira = list(gemi)
    while sira:
        g = sira.pop()
        v, B, qs = gemi[g], battery_kwh[gemi[g].vessel_class], sol["trajectories"][g]["q"]
        Es, us = [bas[g]], []
        for t, q in zip(v.trips, qs):
            sonra = Es[-1] - t.energy_kwh
            u = max(0.0, inst.soc_min * B - sonra)
            son, ek = _bekle(inst, B, sonra + u, t, q)
            us.append(u + ek)
            Es.append(son)
        traj[g] = {"E": Es, "q": qs, "u": us}
        if inst.gece:
            n, b = sol["gece"][g], sabah[g]
            gece[g], E = _gece_sonu(inst, B, (n["iskele"], n["gidis_kwh"], n["donus_kwh"]), Es[-1], n["q"])
            if abs(E - bas[b]) > 1e-6:
                bas[b] = E
                sira.append(b)
    return {"trajectories": traj} | ({"gece": gece} if gece else {})


def _en_ucuz_dagitim(inst: Instance, chargers: dict[str, int], battery_kwh: dict[str, float]) -> dict:
    """Gemiler unitelerin gucunu paylasirken (gunduz: kisit 8, gece: kisit 9) maliyeti en dusuk sarj dagitimi (LP).

    shortcut: cagri basina yaklasik 1 sn (tum ag); GA gece icin simulate(hizli=True) kullanir, gunduz paylasimi icin hizli kural yok.
    """
    s = solve_milp(inst, sabit=(chargers, battery_kwh))
    s["trajectories"] = {g: t | {"q": [max(0.0, q) for q in t["q"]]} for g, t in s["trajectories"].items()}
    y = eksigi_yerlestir(inst, s)
    return _sonuc(inst, chargers, battery_kwh, y["trajectories"], y.get("gece")) | ({"cizelge": s["cizelge"]} if "cizelge" in s else {})
