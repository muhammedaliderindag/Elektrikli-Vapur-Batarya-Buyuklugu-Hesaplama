"""Algoritmanin dogrulanmasi: en iyilik (butun secenekler ve ikinci cozucu), kayitli cozumlerin yeniden hesabi, enerji modeli, guclerin makullugu.

Kullanim: python scripts/dogrulama.py      (once model_calistir.py, hafta_sonu.py --senaryolar ve duyarlilik.py)
Cikti: cikti/tarife_sentetik/dogrulama.json (panelin "Dogruluk" sayfasi okur)
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import duyarlilik
import pandas as pd

from vapur_opt import ag, energy, iskele, metrics, sentetik
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.instance import toy_instance
from vapur_opt.milp import solve_milp
from vapur_opt.senaryo import DRIVETRAIN_EFF, GUN_SAYISI, all_scenarios
from vapur_opt.simulate import simulate

OUT = ROOT / "cikti" / "tarife_sentetik"
# Sentetik sinif -> karsilastirilan yayimlanmis gemiler: (yaz yolcu alt, ust sinir)
YAYIN_ESI = {"buyuk": (1450, 1519), "orta": (700, 700)}
# Elektrikli Ellen feribotu (Danimarka, 60 m): 22 deniz mili gidis donus icin bataryaya 1600 kWh; olcum, hrcak.srce.hr/file/410688
ELLEN_KWH_NM = 1600 / 22
KAYIT_TOLERANSI = 1e-5       # MILP'in tamsayi toleransi; CSV'de maliyet TL'ye yuvarlidir


def ozet_oku() -> dict:
    return json.loads((OUT / "ozet.json").read_text(encoding="utf-8"))


def en_iyilik(is_: tuple[str, int | None]) -> dict:
    """MILP sonucunu butun seceneklerin en iyisiyle karsilastirir."""
    ad, sinir = is_
    inst = toy_instance(int(ad[1:])) if ad[0] == "T" else ag.yillik_ornek(ag.load(), ag.ALT_AGLAR[ad], name=ad)
    m, d = solve_milp(inst, max_chargers=sinir, mip_gap=0.0), tum_secenekler(inst, sinir)
    c = solve_milp(inst, max_chargers=sinir, mip_gap=0.0, time_limit_s=900, cbc=True)
    return {"ag": ad, "iskele": len(inst.piers), "gemi": sum(inst.n_k(k) for k in inst.classes), "en_fazla_unite": sinir, "secenek": d["secenek"],
            "Z_milp": m["objective"], "Z_deneme": d["objective"], "Z_cbc": c["objective"], "durum": m["status"], "durum_cbc": c["status"],
            "fark_cbc_pct": 100 * (c["objective"] - m["objective"]) / m["objective"],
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
                ("Şebeke CO₂", 70, energy.grid_co2_kg(mek / 0.9, energy.GRID_EF_DAGITIM_2022), "kg"))],
            "adim_10sn_kwh": e10, "adim_1sn_kwh": e1, "adim_fark_pct": 100 * (e10 - e1) / e1,
            "bacak": len(hi), "hiz_sinirinda": int(hi.speed_capped.sum()),
            "gecikme_medyan_dk": float(hi.delay_min[hi.speed_capped].median()), "gecikme_en_cok_dk": float(hi.delay_min.max())}


def ellen() -> dict:
    """Buyuk sinifin 12 knotta deniz mili basina tuketimi, olculmus elektrikli bir feribotla yan yana."""
    c = sentetik.SINIFLAR["buyuk"]
    return {"model_kwh_nm": (c.p_ref_kw * (12 / c.v_ref_kn) ** 3 / DRIVETRAIN_EFF + c.hotel_kw) / 12, "ellen_kwh_nm": ELLEN_KWH_NM}


def makulluk() -> list[dict]:
    """Sinif gucu, yayimlanan makine gucunun %85'ine ayarlidir; bu satirlar ayarin tuttugunu gosterir, bagimsiz bir sinama degildir."""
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


MODEL_ADIMLARI = (("Öneri Ek 2 modeli", ag.ONERI), ("+ gece şarjının elektriği", replace(ag.ONERI, gece_sarji=True)),
                  ("+ iskelede otel yükü", replace(ag.ONERI, gece_sarji=True, bekleme_oteli=True)))


def model_farki(is_: tuple[str, ag.Girdi]) -> dict:
    """Oneri Ek 2 modelinden temel modele giden adimlar; ayni veri ve maliyetlerle yeniden cozulur. Son adim (baglanti suresi) temel modeldir."""
    ad, girdi = is_
    inst = ag.yillik_ornek(ag.load(), name="TUM_AG", girdi=girdi)
    s = solve_milp(inst, time_limit_s=900)
    return {"ad": ad, "durum": s["status"], "kanit_farki_pct": 100 * (s["objective"] - s["alt_sinir"]) / s["objective"], "Z_tl": s["objective"], "unite": len(s["chargers"]),
            "Re_pct": metrics.electric_share(inst, s), "batarya_kwh": {k: round(b) for k, b in s["battery_kwh"].items()}, "kisit_ok": verify(inst, s)["ok"]}


def temel_model() -> dict:
    m = ozet_oku()["aglar"]["TUM_AG"]["milp"]
    return {"ad": "+ bağlantı süresi (temel model)", "durum": m["durum"], "kisit_ok": m["dogrulama"], "unite": len(m["sarj"])} | {a: m[a] for a in ("kanit_farki_pct", "Z_tl", "Re_pct", "batarya_kwh")}


def gun_tipleri() -> dict:
    """Kayitli temel karar gun tipi gun tipi ne veriyor?"""
    k = ozet_oku()["aglar"]["TUM_AG"]["milp"]
    d, gunler = ag.load(), []
    for gun in GUN_SAYISI:
        inst = ag.build_instance(d, day=gun)
        s = simulate(inst, {i: inst.secenek(kw) for i, kw in k["sarj"].items()}, k["batarya_kwh"], "ihtiyac")
        eksik = [sum(t["u"]) for t in s["trajectories"].values()]
        gunler.append({"gun": gun, "gun_sayisi": GUN_SAYISI[gun], "gemi": len(inst.vessels), "Re_pct": metrics.electric_share(inst, s),
                       "yetmeyen_gemi": sum(bool(u > metrics.EPS) for u in eksik), "eksik_kwh_gun": float(sum(eksik)),
                       "azaltim_t_365_gun": metrics.co2_t_per_year(inst, s)["reduction_t"]})
    return {"gunler": gunler, "azaltim_t_yil": sum(g["azaltim_t_365_gun"] * g["gun_sayisi"] for g in gunler) / 365}


def _satir_farki(r: dict) -> str | None:
    """Kayitli satirin kararini bastan simule eder; maliyet, Re ve kisitlar tutmuyorsa nedenini dondurur."""
    if "girdi" in r:      # duyarlilik.csv satiri
        inst = duyarlilik._kur(json.loads(r["girdi"]))
        sarj = {i: inst.charger_kw.index(kw) for i, kw in json.loads(r["sarj_kw"]).items()}
        r = r | {"battery_kwh_by_class": r["batarya_kwh"], "cost_tl": r["Z_tl"], "electric_share_pct": r["Re_pct"], "method": "MILP"}
    else:
        inst = _ornek(r["network"].removesuffix("_YILLIK"), r["scenario_id"])
        sarj = {i: inst.charger_kw.index(float(kw.removesuffix("kW"))) for i, kw in (x.split(":") for x in r["charging_piers"].split(";") if x)}
    s = simulate(inst, sarj, json.loads(r["battery_kwh_by_class"]), "maks" if r["method"] == "GA-maks" else "ihtiyac")
    fark = abs(s["objective"] - float(r["cost_tl"])) / s["objective"]
    v = verify(inst, s)
    if not v["ok"]:
        return v["errors"][0]
    if fark > KAYIT_TOLERANSI or abs(metrics.electric_share(inst, s) - float(r["electric_share_pct"])) > 0.01:
        return f"Z farki {fark:.2e}"
    return None


@lru_cache(maxsize=None)
def _ornek(ad: str, senaryo: str):
    return ag.yillik_ornek(ag.load(), ag.ALT_AGLAR.get(ad), scenario=next(x for x in all_scenarios() if x.code == senaryo))


def hibrit_hipotez() -> list[dict]:
    """Oneri 2.6: Ri <= %20 iken Re >= %80 olan bir cozum var mi? Hibritte en ucuz cozum bunu saglamaz; ayni fizikli tam elektrikli senaryonun 8 uniteli karari hibritte denenir."""
    with open(OUT / "senaryolar_yillik.csv", encoding="utf-8", newline="") as f:
        sekiz = {r["scenario_id"]: r for r in csv.DictReader(f) if r["en_fazla_unite"]}
    out = []
    for kod, r in sekiz.items():
        if kod[0] == "H":
            e, inst = sekiz["E" + kod[1:]], _ornek("TUM_AG", kod)
            sarj = {i: inst.charger_kw.index(float(kw.removesuffix("kW"))) for i, kw in (x.split(":") for x in e["charging_piers"].split(";"))}
            s = simulate(inst, sarj, json.loads(e["battery_kwh_by_class"]), "ihtiyac")
            assert verify(inst, s)["ok"], kod
            out.append({"senaryo": kod, "unite": len(sarj), "Re_pct": metrics.electric_share(inst, s), "Z_tl": s["objective"],
                        "en_ucuz_Re_pct": float(r["electric_share_pct"]), "en_ucuz_Z_tl": float(r["cost_tl"])})
    return out


def _maks_re(inst, sarj: dict, batarya: dict, ek_ilk: dict, ek_son: dict) -> tuple[float, dict]:
    """(Re, gun sonu doluluklari); ilk ve son bacaga ek enerji yazilir. Gun sonunda dolu kalmak onemli oldugu icin kural 'maks'."""
    gemiler = []
    for v in inst.vessels:
        t = list(v.trips)
        t[0] = replace(t[0], energy_kwh=t[0].energy_kwh + ek_ilk.get(v.vessel_id, 0.0))
        t[-1] = replace(t[-1], energy_kwh=t[-1].energy_kwh + ek_son.get(v.vessel_id, 0.0))
        gemiler.append(replace(v, trips=t))
    tr = simulate(replace(inst, vessels=gemiler), sarj, batarya, "maks")["trajectories"]
    b = [(v.pay, u <= metrics.EPS) for v in inst.vessels for t, u in zip(v.trips, tr[v.vessel_id]["u"]) if inst.notes["legs"][t.trip_id]["line_id"] != "BOS"]
    return 100 * sum(p for p, ok in b if ok) / sum(p for p, _ in b), {g: x["E"][-1] for g, x in tr.items()}


def gece_sarji() -> list[dict]:
    """Oneri kisit (7) her gemiyi sabah dolu sayar, gece durdugu iskelede unite olmasa da. Kayitli 8 uniteli kararlar iki siki durumda denenir:

    yer_degistirerek: gemi gun sonunda uniteli bir iskeleye bos gider, dolar, sabah ilk kalkis iskelesine bos doner (9 kn, varsayim).
    sarjsiz: gemi yer degistirmez; unitesiz iskelede geceleyen gemi hic dolmaz, gune bir onceki gunun sonundaki dolulukla baslar.
    shortcut: gece ayni unitedeki gemilerin sirasi modellenmez; en_uzun_gece_saat yalnizca gereken sureyi verir (EKSIKLER 16).
    """
    with open(OUT / "senaryolar_yillik.csv", encoding="utf-8", newline="") as f:
        satirlar = [r for r in csv.DictReader(f) if r["scenario_id"][0] == "E"]
    P = {r.pier_id: r._asdict() for r in ag.load()["iskeleler"].itertuples()}
    out = []
    for r in satirlar:
        inst, batarya = _ornek("TUM_AG", r["scenario_id"]), json.loads(r["battery_kwh_by_class"])
        sarj = {i: inst.charger_kw.index(float(kw.removesuffix("kW"))) for i, kw in (x.split(":") for x in r["charging_piers"].split(";"))}
        nm = lambda a, b: 0.0 if a == b else iskele.distance_nm(P[a], P[b])
        def bos(k, mil): return (1 + inst.notes["hava_payi"]) * sentetik.leg_energy(mil, mil / 9 * 60 + 2, sentetik.SINIFLAR[k])["energy_kwh"] if mil else 0.0
        ilk, son, yer = {}, {}, {}
        for v in inst.vessels:
            a, z = inst.notes["legs"][v.trips[0].trip_id]["dep_pier_id"], v.trips[-1].wait_pier
            j = yer[v.vessel_id] = min(sarj, key=lambda i: nm(z, i) + nm(i, a))
            ilk[v.vessel_id], son[v.vessel_id] = bos(v.vessel_class, nm(j, a)), bos(v.vessel_class, nm(z, j))
        re_yer, E = _maks_re(inst, sarj, batarya, ilk, son)
        saat = defaultdict(float)
        for v in inst.vessels:
            if v.vessel_id.startswith("hafta_ici"):
                saat[yer[v.vessel_id]] += (inst.soc_max * batarya[v.vessel_class] - E[v.vessel_id]) / inst.eta_c / inst.charger_kw[sarj[yer[v.vessel_id]]]
        eksik = {}
        for _ in range(500):      # sabit nokta: gunun basi = bir onceki gunun sonu
            re_yok, E = _maks_re(inst, sarj, batarya, eksik, {})
            yeni = {v.vessel_id: inst.soc_max * batarya[v.vessel_class] - E[v.vessel_id] for v in inst.vessels if v.trips[-1].wait_pier not in sarj}
            if max((abs(x - eksik.get(g, 0.0)) for g, x in yeni.items()), default=0.0) < 1e-3:
                break
            eksik = yeni
        else:
            raise RuntimeError("gun basi dolulugu yakinsamadi")
        en = max(saat, key=saat.get)
        out.append({"senaryo": r["scenario_id"], "en_fazla_unite": int(float(r["en_fazla_unite"])) if r["en_fazla_unite"] else None, "unite": len(sarj),
                    "Re_pct": float(r["electric_share_pct"]), "Re_yer_degistirerek_pct": re_yer, "Re_sarjsiz_pct": re_yok,
                    "unitesiz_geceleyen": len(eksik), "gemi_gun": len(inst.vessels), "en_uzun_gece_saat": saat[en], "en_uzun_gece_iskele": en})
    return out


def kayitlar() -> dict:
    """Kaydedilmis butun cozumleri karar degiskenlerinden yeniden hesaplar; dosyadaki 'verified' sutununa bakmaz."""
    r = []
    for ad in ("sonuc_senaryo.csv", "senaryolar_yillik.csv"):
        with open(OUT / ad, encoding="utf-8", newline="") as f:
            r += list(csv.DictReader(f))
    r.sort(key=lambda x: (x["scenario_id"], x["network"]))
    with open(OUT / "duyarlilik.csv", encoding="utf-8", newline="") as f:
        r += [x | {"network": "duyarlilik", "scenario_id": x["grup"], "run_id": x["durum"]} for x in csv.DictReader(f)]
    with ProcessPoolExecutor(6) as h:
        fark = list(h.map(_satir_farki, r, chunksize=20))
    return {"cozum": len(r), "gecen": fark.count(None), "hatalar": [f"{x['network']} {x['scenario_id']} {x.get('method', '')} {x['run_id']}: {f}" for x, f in zip(r, fark) if f][:10]}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")      # Windows'ta cp1254 "₂" yazamaz
    isler = [("MERKEZ", None), ("HALIC", 3), ("ADALAR", 3), *((f"T{i}", None) for i in range(1, 6))]
    with ProcessPoolExecutor(6) as h:
        eniyi, fark = h.map(en_iyilik, isler), h.map(model_farki, MODEL_ADIMLARI)
        eniyi, fark = list(eniyi), [*fark, temel_model()]
    d = {"en_iyilik": eniyi, "enerji": enerji(), "makulluk": makulluk(), "ellen": ellen(), "model_farki": fark,
         "gun_tipleri": gun_tipleri(), "hibrit_hipotez": hibrit_hipotez(), "gece_sarji": gece_sarji(),
         "kisit_denetimi": kayitlar()}
    (OUT / "dogrulama.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1))
    assert all(abs(e["fark_pct"]) < 1e-3 and abs(e["fark_cbc_pct"]) < 1e-3 for e in eniyi), "MILP en iyi cozumu bulamadi"
    assert d["kisit_denetimi"]["gecen"] == d["kisit_denetimi"]["cozum"], d["kisit_denetimi"]["hatalar"]


if __name__ == "__main__":
    main()
