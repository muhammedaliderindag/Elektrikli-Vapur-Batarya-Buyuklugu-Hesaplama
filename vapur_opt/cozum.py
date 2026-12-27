"""Gece modelli ornegin cozumu: gevsek model, yerel arama ve tam MILP.

Gece kisitlari (milp._gece_kisitlari) MILP'i zorlastirir. Bu yuzden once gece bos seyri ve gece gucu sayilmayan gevsek model cozulur. Ayni karar
gevsek modelde hicbir zaman daha pahali degildir, bu nedenle onun alt siniri tam model icin de gecerlidir. Buldugu karar yerel aramayla
iyilestirilir ve tam MILP'e baslangic olarak verilir.
"""
from __future__ import annotations

import json
import time
from dataclasses import replace

from .ag import ROOT
from .instance import Instance
from .milp import solve_milp
from .simulate import simulate

Karar = tuple[dict[str, int], dict[str, float]]


def _komsular(inst: Instance, karar: Karar, en_fazla: int | None):
    """Tek degisiklikle ulasilan kararlar: bir batarya duzeyi, bir unitenin gucu, sokulmesi, eklenmesi ya da baska iskeleye tasinmasi."""
    sarj, bat = karar
    J, bos = range(len(inst.charger_kw)), [i for i in inst.piers if i not in sarj]
    yield from ((sarj, {**bat, k: b}) for k in inst.classes for b in inst.levels_for(k) if b != bat[k])
    yield from (({**sarj, i: j}, bat) for i in sarj for j in J if j != sarj[i])
    yield from (({a: b for a, b in sarj.items() if a != i}, bat) for i in sarj)
    if en_fazla is None or len(sarj) < en_fazla:
        yield from (({**sarj, i: j}, bat) for i in bos for j in J)
    yield from (({a: b for a, b in sarj.items() if a != i} | {yeni: j}, bat) for i in sarj for yeni in bos for j in J)


def yerel_arama(inst: Instance, karar: Karar, en_fazla: int | None = None, sure_s: float = 180.0) -> Karar:
    """Maliyeti dusuren ilk komsuya gecerek ilerler; iyilestiren komsu kalmayinca ya da sure bitince durur."""
    bitis, maliyet = time.perf_counter() + sure_s, lambda k: simulate(inst, *k, "ihtiyac", hizli=True)["objective"]
    z, suruyor = maliyet(karar), True
    while suruyor:
        suruyor = False
        for yeni in _komsular(inst, karar, en_fazla):
            if time.perf_counter() > bitis:
                return karar
            if (zy := maliyet(yeni)) < z - 1:
                z, karar, suruyor = zy, yeni, True
                break
    return karar


def kayitli_baslangic(inst: Instance, en_fazla: int | None = None) -> Karar:
    """Kayitli odunlesim egrisinde (model_calistir.py) sinira uyan en buyuk yerlesim. Yalnizca aramanin basladigi yerdir, sonuc yine cozucununkudur."""
    egri = json.loads((ROOT / "cikti" / "tarife_sentetik" / "ozet.json").read_text(encoding="utf-8"))["odunlesim"]
    n = max((x for x in egri if en_fazla is None or x["en_fazla_unite"] <= en_fazla), key=lambda x: x["en_fazla_unite"])
    return ({i: inst.charger_kw.index(kw) for i, kw in n["sarj"].items() if i in inst.piers},
            {k: min(inst.levels_for(k), key=lambda b: abs(b - n["batarya_kwh"][k])) for k in inst.classes})


def coz(inst: Instance, time_limit_s: int = 900, max_chargers: int | None = None, baslangic: Karar | None = None) -> dict:
    """solve_milp ile ayni sozlugu dondurur. Sure: ucte biri gevsek modele, en cok beste biri yerel aramaya, kalani tam modele.

    alt_sinir iki modelin sinirlarinin buyugudur; durum, farklari HiGHS'in varsayilan toleransinda (%0,01) kapaniyorsa "Optimal".
    """
    if not inst.gece or inst.charger_adet:
        return solve_milp(inst, time_limit_s=time_limit_s, max_chargers=max_chargers)
    t0 = time.perf_counter()
    duzey = lambda s: (s["chargers"], {k: min(inst.levels_for(k), key=lambda d: abs(d - b)) for k, b in s["battery_kwh"].items()})
    g = solve_milp(replace(inst, gece=[]), time_limit_s=time_limit_s // 3, max_chargers=max_chargers)
    adaylar = [duzey(g)] + ([baslangic] if baslangic else [])
    bas = min((yerel_arama(inst, k, max_chargers, time_limit_s / 5 / len(adaylar)) for k in adaylar), key=lambda k: simulate(inst, *k)["objective"])
    s = solve_milp(inst, time_limit_s=max(1, round(time_limit_s - (time.perf_counter() - t0))), max_chargers=max_chargers, baslangic=bas)
    b = simulate(inst, *bas, "ihtiyac")
    if s["objective"] is None or s["objective"] > b["objective"] + 1:      # cozucu baslangici tamamlayamadan sure doldu
        s = s | b | {"method": "MILP"}
    alt = max(s["alt_sinir"], g["alt_sinir"])
    return s | {"alt_sinir": alt, "gevsek_alt_sinir": g["alt_sinir"], "baslangic_Z": b["objective"], "runtime_s": time.perf_counter() - t0,
                "status": "Optimal" if s["objective"] - alt <= 1e-4 * abs(s["objective"]) else "Feasible"}
