"""Algoritmanin dogrulanmasi: en iyilik (butun secenekler), enerji modeli ve sentetik guclerin makullugu.

Kullanim: python scripts/dogrulama.py
Cikti: cikti/tarife_sentetik/dogrulama.json (panelin "Dogruluk" sayfasi okur)
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from vapur_opt import ag, energy, sentetik
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.instance import toy_instance
from vapur_opt.milp import solve_milp

OUT = ROOT / "cikti" / "tarife_sentetik"
# Sentetik sinif -> karsilastirilan yayimlanmis gemiler: (yaz yolcu alt, ust sinir)
YAYIN_ESI = {"buyuk": (1450, 1519), "orta": (700, 700)}


def en_iyilik(is_: tuple[str, int | None]) -> dict:
    """MILP sonucunu butun seceneklerin en iyisiyle karsilastirir."""
    ad, sinir = is_
    inst = toy_instance(int(ad[1:])) if ad[0] == "T" else ag.build_instance(ag.load(), ag.ALT_AGLAR[ad], name=ad)
    m, d = solve_milp(inst, max_chargers=sinir, mip_gap=0.0), tum_secenekler(inst, sinir)
    return {"ag": ad, "iskele": len(inst.piers), "gemi": len(inst.vessels), "en_fazla_unite": sinir, "secenek": d["secenek"],
            "Z_milp": m["objective"], "Z_deneme": d["objective"], "durum": m["status"],
            "fark_pct": 100 * (m["objective"] - d["objective"]) / d["objective"], "kisit_ok": verify(inst, m)["ok"]}


def hafta_ici_enerjisi(dt_s: float) -> float:
    """Hafta ici butun bacaklarin enerjisi (kWh), verilen zaman adimiyla."""
    s = pd.read_csv(ag.DATA / "seferler.csv").query("day_type == 'hafta_ici'")
    eski, sentetik.DT_S = sentetik.DT_S, dt_s
    try:
        n = s.assign(dk=s.arr_min - s.dep_min).groupby(["vessel_class", "distance_nm", "dk"]).size()
        return sum(adet * sentetik.leg_energy(nm, dk, sentetik.SINIFLAR[k])["energy_kwh"] for (k, nm, dk), adet in n.items())
    finally:
        sentetik.DT_S = eski


def enerji() -> dict:
    mek = energy.propulsion_power_kw(10, 400, 10) * 20 / 60
    e10, e1 = hafta_ici_enerjisi(10.0), hafta_ici_enerjisi(1.0)
    e = pd.read_csv(ag.DATA / "sefer_enerji.csv")
    hi = e[e.trip_id.str.startswith("HI-") & ~e.trip_id.str.contains("BOS")]
    return {"ek5": [{"ad": a, "beklenen": b, "hesaplanan": h, "birim": br} for a, b, h, br in (
                ("Sevk enerjisi", 133, mek, "kWh"), ("Dizel yakıt", 28.1, energy.diesel_fuel_kg(mek), "kg"),
                ("Dizel CO₂", 90, energy.diesel_co2_kg(mek), "kg"), ("Şebekeden çekilen", 148, mek / 0.9, "kWh"),
                ("Şebeke CO₂", 70, energy.grid_co2_kg(mek / 0.9), "kg"))],
            "adim_10sn_kwh": e10, "adim_1sn_kwh": e1, "adim_fark_pct": 100 * (e10 - e1) / e1,
            "bacak": len(hi), "hiz_sinirinda": int(hi.speed_capped.sum())}


def makulluk() -> list[dict]:
    d = pd.read_csv(ROOT / "data" / "ham" / "gemi_yayin_degerleri.csv")
    out = []
    for k, (alt, ust) in YAYIN_ESI.items():
        g, c = d[d.yolcu_yaz.between(alt, ust) & d.guc_kw.notna()], sentetik.SINIFLAR[k]
        assert g.guc_kw.nunique() == g.hiz.nunique() == 1
        kw, hiz = float(g.guc_kw.iloc[0]), float(g.hiz.iloc[0])
        model = energy.propulsion_power_kw(hiz, c.p_ref_kw, c.v_ref_kn)
        out.append({"sinif": k, "sinif_yolcu": c.pax, "gemi": len(g), "yolcu": [int(g.yolcu_yaz.min()), int(g.yolcu_yaz.max())],
                    "hiz_kn": hiz, "yayin_kw": kw, "model_kw": model, "fark_pct": 100 * (model - kw) / kw})
    return out


def gece_sarji() -> dict:
    """Amac fonksiyonu (oneri Ek 2) yalnizca gun ici sarjin elektrigini sayar. Gece sarji da ayni fiyattan sayilsa ne degisirdi?

    Eksik enerji yoksa gun ici + gece toplami sabittir; bu durumda karar, elektrik fiyati 0 alinarak bulunur.
    """
    inst = ag.build_instance(ag.load(), name="TUM_AG")

    def ozet(fiyat: float) -> dict:
        s = solve_milp(replace(inst, elec_price=fiyat), time_limit_s=600)
        gece = sum(inst.soc_max * s["battery_kwh"][v.vessel_class] - s["trajectories"][v.vessel_id]["E"][-1] for v in inst.vessels)
        gun = sum(sum(t["q"]) for t in s["trajectories"].values())
        yatirim = s["objective"] - inst.days * fiyat * gun / inst.eta_c
        return {"durum": s["status"], "unite": len(s["chargers"]), "batarya_kwh": {k: round(b) for k, b in s["battery_kwh"].items()},
                "gun_ici_tl": inst.days * inst.elec_price * gun / inst.eta_c, "gece_tl": inst.days * inst.elec_price * gece / inst.eta_c,
                "yatirim_ve_ceza_tl": yatirim}
    return {"kayitli": ozet(inst.elec_price), "gece_dahil": ozet(0.0)}


def kayitlar() -> dict:
    with open(OUT / "sonuc_senaryo.csv", encoding="utf-8", newline="") as f:
        r = list(csv.DictReader(f))
    return {"cozum": len(r), "gecen": sum(x["verified"] == "True" for x in r)}


def main() -> None:
    isler = [("MERKEZ", None), ("HALIC", 3), *((f"T{i}", None) for i in range(1, 6))]
    with ProcessPoolExecutor(4) as h:
        gece = h.submit(gece_sarji)
        eniyi = list(h.map(en_iyilik, isler))
        gece = gece.result()
    d = {"en_iyilik": eniyi, "enerji": enerji(), "makulluk": makulluk(), "gece_sarji": gece, "kisit_denetimi": kayitlar()}
    (OUT / "dogrulama.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1))
    assert all(abs(e["fark_pct"]) < 1e-3 for e in eniyi), "MILP en iyi cozumu bulamadi"


if __name__ == "__main__":
    main()
