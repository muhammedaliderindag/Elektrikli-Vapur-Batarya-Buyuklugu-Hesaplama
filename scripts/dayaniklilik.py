"""Kayitli tum ag cozumunun dayanikliligi: yaslanmaya dayanikli tasarim, birlikte degisen girdiler, paylasilan uniteler.

Kullanim: python scripts/dayaniklilik.py [--deneme 1000] [--surec 4]     (yaklasik 4 dk)
Cikti: cikti/tarife_sentetik/dayaniklilik.json (panelin "Dayaniklilik" sayfasi okur)
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from vapur_opt import ag, dayaniklilik, metrics, panel
from vapur_opt.check import verify
from vapur_opt.milp import solve_milp

OUT = panel.CIKTI / "dayaniklilik.json"
SURE_SINIRI_S = 900

veri = lru_cache(maxsize=1)(ag.load)


def karar(inst) -> tuple[dict, dict]:
    r = panel._referans(panel.Secim())
    return {i: inst.charger_kw.index(kw) for i, kw in r["sarj_kw"].items()}, r["batarya_kwh"]


def deneme(g: ag.Girdi) -> dict:
    inst = ag.build_instance(veri(), name="TUM_AG", girdi=g)
    return dayaniklilik.deneme(inst, *karar(inst))


def tasarim(f: float) -> dict:
    """Bataryasi f oranina dustugunde bile en ucuz olan karar; batarya kWh degerleri yeni bataryanindir."""
    inst = dayaniklilik.omur_sonu_ornegi(ag.build_instance(veri(), name="TUM_AG"), f)
    s = solve_milp(inst, time_limit_s=SURE_SINIRI_S)
    assert verify(inst, s)["ok"], f
    return {"kapasite_pct": round(100 * f), "Z_tl": s["objective"], "unite": len(s["chargers"]), "Re_pct": metrics.electric_share(inst, s),
            "batarya_kwh": {k: round(b / f) for k, b in s["battery_kwh"].items()},
            "sarj_kw": {i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())},
            "cozum": "en iyi" if s["status"] == "Optimal" and s["runtime_s"] < SURE_SINIRI_S else "süre sınırı"}


def paylasim() -> dict:
    inst = ag.build_instance(veri(), name="TUM_AG")
    sarj, bat = karar(inst)
    bagli = {r["iskele"]: r["ayni_anda"] for r in dayaniklilik.iskele_yuku(inst, sarj, bat)["iskeleler"]}
    adet = dayaniklilik.yeterli_adet(inst, sarj, bat, bagli)
    return {"adet": adet, "bagli": bagli, "ek_tl": sum((n - 1) * inst.charger_cost[sarj[i]] for i, n in adet.items()),
            "tek_unite": dayaniklilik.paylasimli(inst, sarj, bat), "yeterli": dayaniklilik.paylasimli(inst, sarj, bat, adet)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deneme", type=int, default=1000)
    ap.add_argument("--surec", type=int, default=4)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.surec) as h:
        tas, pay = h.map(tasarim, (1.0, 0.9, 0.8)), h.submit(paylasim)
        r = list(h.map(deneme, dayaniklilik.rastgele_girdiler(a.deneme), chunksize=10))
        tas, pay = list(tas), pay.result()
    inst = ag.build_instance(veri(), name="TUM_AG")
    bat, re = karar(inst)[1], np.array([x["Re_pct"] for x in r])
    yuzdelik = lambda x: dict(zip(("p5", "p50", "p95"), np.percentile(x, [5, 50, 95]).round(2).tolist()))
    gereken = {k: np.array([x["gereken_kwh"][k] for x in r]) for k in inst.classes}
    d = {"tasarim": tas, "paylasim": pay, "deneme": {
        "sayi": len(r), "araliklar": dayaniklilik.RASTGELE, "Re_pct": re.round(2).tolist(), "Re": yuzdelik(re) | {"en_dusuk": float(re.min())},
        "tam_elektrikli": int((re >= 100 - 1e-9).sum()), "yetmeyen_gemi": yuzdelik([x["yetmeyen_gemi"] for x in r]),
        "siniflar": {k: yuzdelik(g) | {"secili_kwh": bat[k], "yeten_pct": float(100 * (g <= bat[k] + 0.1).mean()),
                                       "ust_sinir_kwh": max(inst.levels_for(k)), "sinirda_yeten_pct": float(100 * (g <= max(inst.levels_for(k)) + 0.1).mean())}
                     for k, g in gereken.items()}}}
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(d | {"deneme": {k: v for k, v in d["deneme"].items() if k != "Re_pct"}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
