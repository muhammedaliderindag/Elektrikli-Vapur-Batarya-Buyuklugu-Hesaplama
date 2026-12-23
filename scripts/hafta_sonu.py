"""Unite ve batarya kararinin hafta ici, cumartesi ve pazar icin birlikte secilmesi (tum ag, temel senaryo, MILP).

Kullanim: python scripts/hafta_sonu.py [--sure 900]     (iki cozum yan yana; sure siniri cozum basina)
          python scripts/hafta_sonu.py --senaryolar [--surec 6]     (Ek 3'teki 16 senaryo, unite siniri olmadan ve %20 siniriyla)
Cikti: cikti/tarife_sentetik/hafta_sonu.json; --senaryolar ile senaryolar_yillik.csv
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from model_calistir import result_row
from vapur_opt import ag, metrics
from vapur_opt.check import verify
from vapur_opt.milp import solve_milp
from vapur_opt.senaryo import GUN_SAYISI, Scenario, all_scenarios
from vapur_opt.simulate import simulate

OUT = ROOT / "cikti" / "tarife_sentetik"


def ozet(sarj_kw: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bir kararin yillik ornekteki sonucu ve gun tiplerine gore dokumu."""
    d = ag.load()

    def sonuc(inst) -> tuple[dict, dict]:
        s = simulate(inst, {i: inst.secenek(kw) for i, kw in sarj_kw.items()}, batarya, "ihtiyac")
        assert verify(inst, s)["ok"]
        eksik = [sum(t["u"]) for t in s["trajectories"].values()]
        return s, {"Re_pct": metrics.electric_share(inst, s), "yetmeyen_gemi": sum(bool(u > metrics.EPS) for u in eksik),
                   "eksik_kwh_gun": float(sum(eksik))}
    yil = ag.yillik_ornek(d)
    s, r = sonuc(yil)
    return {"Z_tl": s["objective"], "Re_pct": r["Re_pct"], "unite": len(sarj_kw), "Ri_pct": metrics.charger_share(yil, s),
            "ceza_tl": yil.days * yil.unmet_cost * sum(v.pay * sum(s["trajectories"][v.vessel_id]["u"]) for v in yil.vessels),
            "azaltim_t_yil": metrics.co2_t_per_year(yil, s)["reduction_t"], "batarya_kwh": batarya, "sarj_kw": sarj_kw,
            "gunler": {g: sonuc(ag.build_instance(d, day=g))[1] for g in GUN_SAYISI}}


def coz(is_: tuple[int | None, int]) -> dict:
    en_fazla, sure = is_
    inst = ag.yillik_ornek(ag.load())
    s = solve_milp(inst, time_limit_s=sure, max_chargers=en_fazla)
    assert verify(inst, s)["ok"]
    bat = {k: min(inst.levels_for(k), key=lambda b: abs(b - x)) for k, x in s["battery_kwh"].items()}
    return {"en_fazla_unite": en_fazla, "durum": s["status"], "alt_sinir_tl": s["alt_sinir"], "sure_s": round(s["runtime_s"])} | ozet(
        {i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())}, bat)


def senaryo_coz(is_: tuple[Scenario, int | None, int]) -> dict:
    """Bir senaryonun yillik cozumu: Ek 4 sutunlari, ardindan sinir, kanit ve gun tipi sutunlari."""
    sc, en_fazla, sure = is_
    d = ag.load()
    inst = ag.yillik_ornek(d, scenario=sc)
    s = solve_milp(inst, time_limit_s=sure, max_chargers=en_fazla)
    s["battery_kwh"] = {k: min(inst.levels_for(k), key=lambda b: abs(b - x)) for k, x in s["battery_kwh"].items()}
    r = result_row(inst, s, sc, 0, None, "TUM_AG_YILLIK")
    r |= {"n_vessels": sum(inst.filo.values()), "en_fazla_unite": en_fazla, "durum": s["status"], "kanit_farki_pct": round(100 * (s["objective"] - s["alt_sinir"]) / s["objective"], 3),
          "karsilanamayan_tl": round(inst.days * inst.unmet_cost * sum(v.pay * sum(s["trajectories"][v.vessel_id]["u"]) for v in inst.vessels))}
    for g in GUN_SAYISI:
        r[f"Re_{g}_pct"] = round(metrics.electric_share(ag.build_instance(d, day=g, scenario=sc), s), 2)
    return r


def senaryolar(sure: int, surec: int, sinir: int) -> None:
    satirlar = []
    with ProcessPoolExecutor(surec) as h:
        for r in h.map(senaryo_coz, [(sc, n, sure) for n in (None, sinir) for sc in all_scenarios()]):
            satirlar.append(r)
            print(r["scenario_id"], r["en_fazla_unite"], r["durum"], f"{r['cost_tl']:,}", r["n_chargers"], r["electric_share_pct"], r["battery_kwh_by_class"], f"{r['runtime_s']:.0f} s", flush=True)
    assert all(r["verified"] for r in satirlar)
    pd.DataFrame(satirlar).astype({"en_fazla_unite": "Int64"}).to_csv(OUT / "senaryolar_yillik.csv", index=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sure", type=int, default=900)
    ap.add_argument("--senaryolar", action="store_true")
    ap.add_argument("--surec", type=int, default=6)
    args = ap.parse_args()
    sure = args.sure
    k = json.loads((OUT / "ozet.json").read_text(encoding="utf-8"))["aglar"]["TUM_AG"]["milp"]
    yil = ag.yillik_ornek(ag.load())
    sinir = math.floor(0.20 * len(yil.piers))
    if args.senaryolar:
        return senaryolar(sure, args.surec, sinir)
    with ProcessPoolExecutor(2) as h:
        ortak, sinirli = h.map(coz, [(None, sure), (sinir, sure)])
    d = {"gun_sayisi": GUN_SAYISI, "filo": yil.filo, "hafta_ici_karari": ozet(k["sarj"], k["batarya_kwh"]), "ortak_karar": ortak, "yuzde20_unite": sinirli}
    (OUT / "hafta_sonu.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
