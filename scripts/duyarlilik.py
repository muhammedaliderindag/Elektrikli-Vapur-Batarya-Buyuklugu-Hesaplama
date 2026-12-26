"""Tek girdi degistirilerek yapilan duyarlilik analizi (oneri Bolum 2.3, 2.6 ve risk tablosunun B plani).

Kullanim: python scripts/duyarlilik.py [--surec 4]
Her durumda tum ag, uc gun tipi birlikte, E-LFP-H10 MILP ile yeniden cozulur. "temel_karar" sutunlari ise temel durumun
sarj ve batarya karari degistirilmeden, yeni girdiyle simule edildiginde ne oldugunu verir.
Cikti: cikti/tarife_sentetik/duyarlilik.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from vapur_opt import ag, metrics, sentetik
from vapur_opt.ag import Girdi
from vapur_opt.check import verify
from vapur_opt.milp import solve_milp
from vapur_opt.senaryo import BATARYA_OMUR, CHARGER_OMUR, yillik
from vapur_opt.simulate import simulate

OUT = ROOT / "cikti" / "tarife_sentetik" / "duyarlilik.csv"
SURE_SINIRI_S = 600


def _faiz(r: float) -> dict:
    return {"batarya_maliyet": round(yillik(1, BATARYA_OMUR, r) / yillik(1, BATARYA_OMUR), 4), "sarj_maliyet": round(yillik(1, CHARGER_OMUR, r) / yillik(1, CHARGER_OMUR), 4)}


# (grup, durum, degisen girdiler); Girdi alani olmayan anahtarlar _kur'da
DURUMLAR = [
    ("Temel", "temel", {}),
    ("Gemi gücü", "−%20", {"guc": 0.8}), ("Gemi gücü", "+%20", {"guc": 1.2}),
    ("Gemi gücü", "Rapor 2 değerleri", {"p_ref": {"buyuk": 1100.0, "orta": 550.0, "kucuk": 260.0}}),
    ("Gemi gücü", "yalnızca küçük sınıf +%50", {"p_ref": {"kucuk": 315.0}}),
    ("Hız üssü n", "2,5", {"us": 2.5}), ("Hız üssü n", "3,5", {"us": 3.5}),
    ("Otel yükü", "−%30", {"otel": 0.7}), ("Otel yükü", "+%30", {"otel": 1.3}),
    ("Batarya maliyeti", "−%20", {"batarya_maliyet": 0.8}), ("Batarya maliyeti", "+%20", {"batarya_maliyet": 1.2}),
    ("Batarya maliyeti", "−%35 (325 $/kWh)", {"batarya_maliyet": 0.65}), ("Batarya maliyeti", "+%60 (800 $/kWh)", {"batarya_maliyet": 1.6}),
    ("Şarj ünitesi maliyeti", "−%40", {"sarj_maliyet": 0.6}), ("Şarj ünitesi maliyeti", "iki katı", {"sarj_maliyet": 2.0}),
    ("Bütün yatırım maliyetleri", "−%20 (M−)", {"batarya_maliyet": 0.8, "sarj_maliyet": 0.8}),      # oneri Ek 3; +%20 olan M+ senaryolar_yillik.csv'de
    ("Reel faiz", "%5", _faiz(0.05)), ("Reel faiz", "%10", _faiz(0.10)),
    ("Elektrik fiyatı", "−%20", {"elektrik_tl": 3.27}), ("Elektrik fiyatı", "+%20", {"elektrik_tl": 4.91}),
    ("Ceza", "100 TL/kWh", {"ceza_tl": 100.0}), ("Ceza", "10.000 TL/kWh", {"ceza_tl": 10_000.0}),
    ("En kısa bekleme", "1 dk", {"donus_dk": 1}), ("En kısa bekleme", "5 dk", {"donus_dk": 5}),
    ("Bağlantı süresi", "yok", {"baglanti_dk": 0}), ("Bağlantı süresi", "2 dk", {"baglanti_dk": 2}),
    ("LFP şarj oranı", "en çok 0,5C", {"ornek": {"c_max": 0.5}}), ("LFP alt doluluk sınırı", "%10", {"ornek": {"soc_min": 0.10}}),
    ("Boş seyir", "yok", {"bos_seyir_nm": 0.0}), ("Boş seyir", "en çok 10 mil", {"bos_seyir_nm": 10.0}),
]


def _kur(degisen: dict):
    degisen, d = dict(degisen), ag.load()
    p_ref, ornek = degisen.pop("p_ref", None), degisen.pop("ornek", {})
    siniflar = sentetik.SINIFLAR
    if p_ref:       # kayitli enerji satirlari atilir, enerji yeni gucle hesaplanir
        siniflar = siniflar | {k: replace(siniflar[k], p_ref_kw=p) for k, p in p_ref.items()}
        d = d | {"enerji": d["enerji"].iloc[:0]}
    with mock.patch.object(sentetik, "SINIFLAR", siniflar):
        return replace(ag.yillik_ornek(d, name="TUM_AG", girdi=Girdi(**degisen)), **ornek)


def coz(is_: tuple[str, str, dict]) -> dict:
    grup, durum, degisen = is_
    inst = _kur(degisen)
    s = solve_milp(inst, time_limit_s=SURE_SINIRI_S)
    s["battery_kwh"] = {k: min(inst.levels_for(k), key=lambda d: abs(d - b)) for k, b in s["battery_kwh"].items()}
    kanitli = s["status"] == "Optimal" and s["runtime_s"] < SURE_SINIRI_S      # HiGHS sinirda durunca da kanit farki yazilir
    assert verify(inst, s)["ok"], (grup, durum)
    return {"grup": grup, "durum": durum, "girdi": json.dumps(degisen), "gemi": sum(inst.filo.values()), "Z_tl": round(s["objective"]),
            "unite": len(s["chargers"]), "Re_pct": round(metrics.electric_share(inst, s), 2), "batarya_kwh": json.dumps(s["battery_kwh"]),
            "sarj_kw": json.dumps({i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())}),
            "cozum": "en iyi" if kanitli else "süre sınırı", "kanit_farki_pct": round(100 * (s["objective"] - s["alt_sinir"]) / s["objective"], 2)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")      # Windows'ta cp1254 "−" yazamaz
    ap = argparse.ArgumentParser()
    ap.add_argument("--surec", type=int, default=6)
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
        r["eksik_temel_karar_kwh_gun"] = round(sum(v.pay * sum(s["trajectories"][v.vessel_id]["u"]) for v in inst.vessels), 1)
    pd.DataFrame(satirlar).to_csv(OUT, index=False)
    print(pd.DataFrame(satirlar).drop(columns=["sarj_kw", "girdi"]).to_string())


if __name__ == "__main__":
    main()
