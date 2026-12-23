"""Tek girdi degistirilerek yapilan duyarlilik analizi (oneri Bolum 2.3, 2.6 ve risk tablosunun B plani).

Kullanim: python scripts/duyarlilik.py [--surec 4]
Her durumda tum ag, hafta ici, E-LFP-H10 MILP ile yeniden cozulur. "temel_karar" sutunlari ise temel durumun
sarj ve batarya karari degistirilmeden, yeni girdiyle simule edildiginde ne oldugunu verir.
Cikti: cikti/tarife_sentetik/duyarlilik.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from vapur_opt import ag, metrics
from vapur_opt.ag import Girdi
from vapur_opt.check import verify
from vapur_opt.milp import solve_milp
from vapur_opt.simulate import simulate

OUT = ROOT / "cikti" / "tarife_sentetik" / "duyarlilik.csv"
SURE_SINIRI_S = 900
# (grup, durum, degisen girdiler)
DURUMLAR = [
    ("Temel", "temel", {}),
    ("Gemi gücü", "−%20", {"guc": 0.8}), ("Gemi gücü", "+%20", {"guc": 1.2}),
    ("Gemi gücü", "yayımlanan değer (−%37)", {"guc": 0.63}),
    ("Hız üssü n", "2,5", {"us": 2.5}), ("Hız üssü n", "3,5", {"us": 3.5}),
    ("Otel yükü", "−%20", {"otel": 0.8}), ("Otel yükü", "+%20", {"otel": 1.2}),
    ("Batarya maliyeti", "−%20", {"batarya_maliyet": 0.8}), ("Batarya maliyeti", "+%20", {"batarya_maliyet": 1.2}),
    ("Şarj ünitesi maliyeti", "−%20", {"sarj_maliyet": 0.8}), ("Şarj ünitesi maliyeti", "+%20", {"sarj_maliyet": 1.2}),
    ("Elektrik fiyatı", "−%20", {"elektrik_tl": 3.2}), ("Elektrik fiyatı", "+%20", {"elektrik_tl": 4.8}),
    ("Ceza", "100 TL/kWh", {"ceza_tl": 100.0}), ("Ceza", "10.000 TL/kWh", {"ceza_tl": 10_000.0}),
    ("En kısa bekleme", "1 dk", {"donus_dk": 1}), ("En kısa bekleme", "5 dk", {"donus_dk": 5}),
    ("Boş seyir", "yok", {"bos_seyir_nm": 0.0}), ("Boş seyir", "en çok 10 mil", {"bos_seyir_nm": 10.0}),
]


def _kur(degisen: dict):
    return ag.build_instance(ag.load(), name="TUM_AG", girdi=Girdi(**degisen))


def coz(is_: tuple[str, str, dict]) -> dict:
    grup, durum, degisen = is_
    inst = _kur(degisen)
    s = solve_milp(inst, time_limit_s=SURE_SINIRI_S)
    s["battery_kwh"] = {k: min(inst.levels_for(k), key=lambda d: abs(d - b)) for k, b in s["battery_kwh"].items()}
    kanitli = s["status"] == "Optimal" and s["runtime_s"] < SURE_SINIRI_S
    assert verify(inst, s)["ok"], (grup, durum)
    return {"grup": grup, "durum": durum, "girdi": json.dumps(degisen), "gemi": len(inst.vessels), "Z_tl": round(s["objective"]),
            "unite": len(s["chargers"]), "Re_pct": round(metrics.electric_share(inst, s), 2), "batarya_kwh": json.dumps(s["battery_kwh"]),
            "sarj_kw": json.dumps({i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())}),
            "cozum": "en iyi" if kanitli else "süre sınırı"}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")      # Windows'ta cp1254 "−" yazamaz
    ap = argparse.ArgumentParser()
    ap.add_argument("--surec", type=int, default=4)
    with ProcessPoolExecutor(ap.parse_args().surec) as h:
        satirlar = []
        for r in h.map(coz, DURUMLAR):
            satirlar.append(r)
            print(r["grup"], r["durum"], f"{r['Z_tl']:,}", r["unite"], r["Re_pct"], r["batarya_kwh"], r["cozum"], flush=True)
    temel = satirlar[0]
    for r, (_, _, degisen) in zip(satirlar, DURUMLAR):
        inst = _kur(degisen)
        sarj = {i: inst.charger_kw.index(kw) for i, kw in json.loads(temel["sarj_kw"]).items()}
        s = simulate(inst, sarj, json.loads(temel["batarya_kwh"]), "ihtiyac")
        r["Re_temel_karar_pct"] = round(metrics.electric_share(inst, s), 2)
        r["eksik_temel_karar_kwh_gun"] = round(sum(sum(t["u"]) for t in s["trajectories"].values()), 1)
    pd.DataFrame(satirlar).to_csv(OUT, index=False)
    print(pd.DataFrame(satirlar).drop(columns=["sarj_kw", "girdi"]).to_string())


if __name__ == "__main__":
    main()
