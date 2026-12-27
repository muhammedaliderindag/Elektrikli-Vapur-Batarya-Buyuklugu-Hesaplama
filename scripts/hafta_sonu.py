"""Yalnizca hafta icine gore secilen karar ile uc gun tipine birlikte gore secilen karar (tum ag, temel senaryo, MILP).

Kullanim: python scripts/hafta_sonu.py [--sure 1800]     (birlikte secilen kararlar ozet.json'dan okunur; once model_calistir.py)
          python scripts/hafta_sonu.py --senaryolar [--surec 6]     (Ek 3'teki 16 senaryo, unite siniri olmadan ve %20 siniriyla)
Cikti: cikti/tarife_sentetik/hafta_sonu.json ve yapilamayan_seferler.csv; --senaryolar ile senaryolar_yillik.csv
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
from vapur_opt import ag, cozum, metrics
from vapur_opt.check import verify
from vapur_opt.senaryo import GUN_SAYISI, Scenario, all_scenarios
from vapur_opt.simulate import eksik_kwh, simulate

OUT = ROOT / "cikti" / "tarife_sentetik"


def ozet(sarj_kw: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bir kararin yillik ornekteki sonucu ve gun tiplerine gore dokumu."""
    d = ag.load()

    def sonuc(inst) -> tuple[dict, dict]:
        s = simulate(inst, {i: inst.secenek(kw) for i, kw in sarj_kw.items()}, batarya, "ihtiyac")
        assert verify(inst, s)["ok"]
        eksik = eksik_kwh(s).values()
        return s, {"Re_pct": metrics.electric_share(inst, s), "yetmeyen_gemi": sum(bool(u > metrics.EPS) for u in eksik),
                   "eksik_kwh_gun": float(sum(eksik))}
    yil = ag.yillik_ornek(d)
    s, r = sonuc(yil)
    eksik = eksik_kwh(s)
    return {"Z_tl": s["objective"], "Re_pct": r["Re_pct"], "unite": len(sarj_kw), "Ri_pct": metrics.charger_share(yil, s),
            "ceza_tl": yil.days * yil.unmet_cost * sum(v.pay * eksik[v.vessel_id] for v in yil.vessels),
            "batarya_omru": {k: float(yil.batarya_omru(k, b)) for k, b in batarya.items()},
            "azaltim_t_yil": metrics.co2_t_per_year(yil, s)["reduction_t"], "batarya_kwh": batarya, "sarj_kw": sarj_kw,
            "gunler": {g: sonuc(ag.build_instance(d, day=g))[1] for g in GUN_SAYISI}}


def hafta_ici_karari(sure: int) -> dict:
    inst = ag.build_instance(ag.load())
    s = cozum.coz(inst, sure, baslangic=cozum.kayitli_baslangic(inst))
    assert verify(inst, s)["ok"]
    bat = {k: min(inst.levels_for(k), key=lambda b: abs(b - x)) for k, x in s["battery_kwh"].items()}
    return {"durum": s["status"]} | ozet({i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())}, bat)


def yapilamayan_seferler(kararlar: dict[str, dict]) -> pd.DataFrame:
    """Her karar icin bataryayla tamamlanamayan seferler, uc gun tipinde; sutunlar metrics.yapilamayan_seferler'den."""
    d = ag.load()
    ad, inst = dict(zip(d["iskeleler"].pier_id, d["iskeleler"].name)), ag.yillik_ornek(d)
    saat = lambda dk: f"{int(dk) // 60 % 24:02d}:{int(dk) % 60:02d}"
    satirlar = []
    for karar, k in kararlar.items():
        s = simulate(inst, {i: inst.secenek(kw) for i, kw in k["sarj_kw"].items()}, k["batarya_kwh"], "ihtiyac")
        for r in metrics.yapilamayan_seferler(inst, s):
            gun, gemi = r["gemi"].split(":")
            satirlar.append({"karar": karar, "gun": gun, "gemi": gemi, "sinif": r["sinif"], "hat": r["hat"], "kalkis": ad[r["kalkis"]], "varis": ad[r["varis"]],
                             "kalkis_saati": saat(r["t0"]), "varis_saati": saat(r["t1"]), "eksik_kwh": round(r["eksik_kwh"], 1),
                             "neden": " + ".join(r["nedenler"]) or "Birden çok neden birlikte"})
    return pd.DataFrame(satirlar)


def senaryo_coz(is_: tuple[Scenario, int | None, int]) -> dict:
    """Bir senaryonun yillik cozumu: Ek 4 sutunlari, ardindan sinir, kanit ve gun tipi sutunlari."""
    sc, en_fazla, sure = is_
    d = ag.load()
    inst = ag.yillik_ornek(d, scenario=sc)
    s = cozum.coz(inst, sure, en_fazla, cozum.kayitli_baslangic(inst, en_fazla))
    s["battery_kwh"] = {k: min(inst.levels_for(k), key=lambda b: abs(b - x)) for k, x in s["battery_kwh"].items()}
    r, eksik = result_row(inst, s, sc, 0, None, "TUM_AG_YILLIK"), eksik_kwh(s)
    r |= {"n_vessels": sum(inst.filo.values()), "en_fazla_unite": en_fazla, "durum": s["status"], "kanit_farki_pct": round(100 * (s["objective"] - s["alt_sinir"]) / s["objective"], 3),
          "karsilanamayan_tl": round(inst.days * inst.unmet_cost * sum(v.pay * eksik[v.vessel_id] for v in inst.vessels)),
          "batarya_tl": round(sum(inst.batarya_tl(k, b) for k, b in s["battery_kwh"].items())), "batarya_omru_yil": json.dumps({k: round(float(inst.batarya_omru(k, b)), 2) for k, b in sorted(s["battery_kwh"].items())})}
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
    ap.add_argument("--sure", type=int, default=1800)
    ap.add_argument("--senaryolar", action="store_true")
    ap.add_argument("--surec", type=int, default=6)
    args = ap.parse_args()
    sure = args.sure
    yil = ag.yillik_ornek(ag.load())
    sinir = math.floor(0.20 * len(yil.piers))
    if args.senaryolar:
        return senaryolar(sure, args.surec, sinir)
    egri = json.loads((OUT / "ozet.json").read_text(encoding="utf-8"))["odunlesim"]
    sinirli = next(c for c in egri if c["en_fazla_unite"] == sinir)
    d = {"gun_sayisi": GUN_SAYISI, "filo": yil.filo, "hafta_ici_karari": hafta_ici_karari(sure),
         "ortak_karar": ozet(egri[-1]["sarj"], egri[-1]["batarya_kwh"]), "yuzde20_unite": ozet(sinirli["sarj"], sinirli["batarya_kwh"])}
    yapilamayan_seferler({a: d[a] for a in ("ortak_karar", "yuzde20_unite")}).to_csv(OUT / "yapilamayan_seferler.csv", index=False)
    (OUT / "hafta_sonu.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
