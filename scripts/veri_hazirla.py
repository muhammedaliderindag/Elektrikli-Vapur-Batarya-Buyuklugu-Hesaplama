"""IP1-IP2 veri hattini calistirir: tarife -> seferler, KML -> iskeleler ve mesafeler,
sefer zincirleri, sefer enerjileri ve sentetik AIS denemesi.

Kullanim:
  python scripts/veri_hazirla.py                    # data/ara/tarife_hucreleri.json'dan
  python scripts/veri_hazirla.py --pdf tarife.pdf   # hucreleri PDF'ten yeniden okur

Ciktilar data/islenmis/ altina yazilir (CSV semalari oneri Ek 4 ile ayni, ek sutunlar sonda).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from vapur_opt import ag, iskele, schemas, sentetik, tarife, zincir
from vapur_opt import tarife_tanim as TT

DAY_CODE = {"hafta_ici": "HI", "cumartesi": "CT", "pazar": "PZ"}
SEASON = "kis_2026_2027"


def fit_duration_model(legs: pd.DataFrame) -> tuple[dict, dict]:
    """Tarifede iki ucu da saatli bacaklardan (a) iskele cifti medyan suresi, (b) sinif bazinda
    sure = a + b * mesafe dogrusal modeli kestirilir."""
    obs = legs[legs.arr_time_source.isin(["tarife", "tarife_kalkis_eksi_1dk"])]
    od = defaultdict(list)
    for r in obs.itertuples():
        od[frozenset((r.dep_pier_id, r.arr_pier_id))].append(r.arr_min - r.dep_min)
    od_med = {k: float(statistics.median(v)) for k, v in od.items()}
    reg = {}
    for cls, g in obs.groupby("vessel_class"):
        A = np.c_[np.ones(len(g)), g.distance_nm.values]
        coef, *_ = np.linalg.lstsq(A, (g.arr_min - g.dep_min).values.astype(float), rcond=None)
        reg[cls] = (float(coef[0]), float(coef[1]))
    return od_med, reg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", help="tarife PDF yolu (verilmezse kayitli hucreler kullanilir)")
    ap.add_argument("--ais-legs", type=int, default=100, help="sinif basina sentetik AIS bacagi")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    ara, out = ROOT / "data" / "ara", ROOT / "data" / "islenmis"
    ara.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    cell_path = ara / "tarife_hucreleri.json"
    if args.pdf:
        tarife.hucreleri_kaydet(tarife.pdf_hucreleri(args.pdf), cell_path)
    cells = tarife.hucreleri_oku(cell_path)

    # ---- 1. Iskeleler ve mesafeler -------------------------------------------------
    piers = iskele.piers_from_kml(ROOT / "data" / "ham" / "sehir_hatlari_iskeleleri.kml")
    P = {p["pier_id"]: p for p in piers}
    pd.DataFrame(iskele.hat_mesafeleri(piers, ROOT / "data" / "ham" / "deniz_ulasim_hatlari.geojson")).to_csv(iskele.HAT_MESAFE, index=False)

    def dist(a, b):
        return iskele.distance_nm(P[a], P[b])

    # ---- 2. Tarife -> seferler ------------------------------------------------------
    runs, rep = tarife.tablolari_coz(cells)
    cls_of = {lid: v[1] for lid, v in TT.HATLAR.items()}
    first = pd.DataFrame(tarife.bacaklara_ayir(runs, lambda l, a, b: (0, "yok")))
    first["vessel_class"] = first.line_id.map(cls_of)
    first["distance_nm"] = [dist(a, b) for a, b in zip(first.dep_pier_id, first.arr_pier_id)]
    od_med, reg = fit_duration_model(first)

    def synth_duration(cls, a, b):
        k = frozenset((a, b))
        if k in od_med:
            return max(1, int(round(od_med[k])))
        c0, c1 = reg[cls]
        vc = sentetik.SINIFLAR[cls]
        floor = 2 * sentetik.MANEUVER_MIN + 60 * dist(a, b) / (0.9 * vc.v_max_kn)   # sinif hizini asmasin
        return max(2, int(math.ceil(max(c0 + c1 * dist(a, b), floor))))

    def duration_fn(line_id, a, b):
        k = frozenset((a, b))
        if k in od_med:
            return max(1, int(round(od_med[k]))), "sentetik_od_medyan"
        return synth_duration(cls_of[line_id], a, b), "sentetik_mesafe_modeli"

    legs = tarife.bacaklara_ayir(runs, duration_fn)
    rows = []
    for lg in legs:
        for day in lg["days"]:
            rows.append({
                "trip_id": f"{DAY_CODE[day]}-{lg['run_id']}-{lg['leg_seq']:02d}",
                "line_id": lg["line_id"], "dep_pier_id": lg["dep_pier_id"], "arr_pier_id": lg["arr_pier_id"],
                "dep_time": tarife.fmt(lg["dep_min"]), "arr_time": tarife.fmt(lg["arr_min"]),
                "distance_nm": round(dist(lg["dep_pier_id"], lg["arr_pier_id"]), 3),
                "day_type": day, "season": SEASON,
                "run_id": lg["run_id"], "leg_seq": lg["leg_seq"], "dep_min": lg["dep_min"], "arr_min": lg["arr_min"],
                "arr_time_source": lg["arr_time_source"], "tariff_page": lg["tariff_page"],
                "line_name": TT.HATLAR[lg["line_id"]][0], "vessel_class": cls_of[lg["line_id"]],
            })
    sef = pd.DataFrame(rows)
    assert not schemas.check_columns(sef, "seferler.csv")
    sef.to_csv(out / "seferler.csv", index=False)

    # ---- 3. Iskele tablosu ve mesafe matrisi -----------------------------------------
    hi = sef[sef.day_type == "hafta_ici"]
    dep_cnt = Counter(hi.dep_pier_id)
    visited = set(sef.dep_pier_id) | set(sef.arr_pier_id)
    isk = pd.DataFrame([{**p, "charge_candidate": p["pier_id"] in visited,
                         "weekday_departures": dep_cnt.get(p["pier_id"], 0)} for p in piers])
    isk = isk[schemas.COLUMNS["iskeleler.csv"] + ["group", "n_berths", "weekday_departures"]]
    isk.to_csv(out / "iskeleler.csv", index=False)
    vis = sorted(visited)
    mat = pd.DataFrame([[round(dist(a, b), 3) for b in vis] for a in vis], index=vis, columns=vis)
    mat.index.name = "pier_id"
    mat.to_csv(out / "mesafe_matrisi_nm.csv")

    # ---- 4. Sefer zincirleri (her gun tipi) ----------------------------------------
    chain_rows, dh_rows, fleet = [], [], {}
    for day, code in DAY_CODE.items():
        d = sef[sef.day_type == day]
        lg = d.to_dict("records")
        ch, dh = zincir.build_chains(lg, cls_of, dist, lambda cls, a, b: ag.bos_seyir_suresi(d, dist, cls, a, b), allow_deadhead=True, day_prefix=f"{code}-")
        for r in ch:
            r["day_type"] = day
        for r in dh:
            r.update({"day_type": day, "vessel_class": None, "dep_time": tarife.fmt(r["dep_min"]),
                      "arr_time": tarife.fmt(r["arr_min"]), "season": SEASON})
        chain_rows += ch
        dh_rows += dh
        fleet[day] = dict(Counter(r["vessel_class"] for r in ch if r["seq"] == 1))
    zin = pd.DataFrame(chain_rows)
    assert not schemas.check_columns(zin, "sefer_zinciri.csv")
    zin.to_csv(out / "sefer_zinciri.csv", index=False)
    dh_df = pd.DataFrame(dh_rows)
    vc_of_trip = dict(zip(zin.trip_id, zin.vessel_class))
    if len(dh_df):
        dh_df["vessel_class"] = dh_df.trip_id.map(vc_of_trip)
        dh_df.to_csv(out / "bos_seyirler.csv", index=False)

    # ---- 5. Sefer enerjileri (sentetik hiz profili + sinif parametreleri) ----------
    cache = {}
    en_rows = []
    all_legs = pd.concat([sef[["trip_id", "vessel_class", "distance_nm", "dep_min", "arr_min"]],
                          dh_df[["trip_id", "vessel_class", "distance_nm", "dep_min", "arr_min"]] if len(dh_df) else None])
    for r in all_legs.itertuples():
        dur = int(r.arr_min - r.dep_min)
        key = (r.vessel_class, round(r.distance_nm, 3), dur)
        if key not in cache:
            cache[key] = sentetik.leg_energy(r.distance_nm, dur, sentetik.SINIFLAR[r.vessel_class])
        e = cache[key]
        en_rows.append({"trip_id": r.trip_id, "vessel_class": r.vessel_class, "duration_min": dur,
                        "mean_speed_kn": round(e["mean_speed_kn"], 2), "energy_kwh": round(e["energy_kwh"], 2),
                        "weather_margin_pct": 0, "mech_kwh": round(e["mech_kwh"], 2),
                        "hotel_kwh": round(e["hotel_kwh"], 2),
                        "max_speed_kn": round(e["max_speed_kn"], 2), "speed_capped": e["speed_capped"],
                        "delay_min": round(e["delay_min"], 2),
                        "source": "sentetik_trapez_profil"})
    en = pd.DataFrame(en_rows)
    assert not schemas.check_columns(en, "sefer_enerji.csv")
    en.to_csv(out / "sefer_enerji.csv", index=False)

    # ---- 6. Sentetik AIS ve kalite kontrol / MAPE denemesi --------------------------
    rng = random.Random(args.seed)
    ais_rows, val = [], []
    hi_legs = hi[(hi.arr_min - hi.dep_min >= 3)].to_dict("records")
    for k, cls in enumerate(sentetik.SINIFLAR):
        pool = [l for l in hi_legs if l["vessel_class"] == cls]
        for j, lg in enumerate(rng.sample(pool, min(args.ais_legs, len(pool)))):
            mmsi = 990_000_000 + k * 1000 + j      # sentetik MMSI, gercek gemiye ait degil
            recs, true_dur = sentetik.synthetic_ais(lg, P, sentetik.SINIFLAR[cls], mmsi, rng)
            df = pd.DataFrame(recs)
            n0 = len(df)
            df = schemas.drop_outliers(df)
            gap = schemas.has_gap(df.timestamp_utc)
            ts = pd.to_datetime(df.timestamp_utc)
            moving = df[df.sog_kn >= schemas.PIER_MATCH_MAX_SOG_KN]
            # Yanasilan iskele, tarifeye bakmadan butun iskeleler arasindan bulunur
            bulunan = [schemas.matched_pier(df.lat.iloc[i], df.lon.iloc[i], df.sog_kn.iloc[i], piers) for i in (0, -1)]
            measured = (pd.to_datetime(moving.timestamp_utc).max() - pd.to_datetime(moving.timestamp_utc).min()
                        ).total_seconds() / 60 + sentetik.DT_S / 60 if len(moving) > 1 else float("nan")
            planned = lg["arr_min"] - lg["dep_min"]
            val.append({"trip_id": lg["trip_id"], "vessel_class": cls, "mmsi": mmsi, "planned_min": planned,
                        "true_min": round(true_dur, 2), "measured_min": round(measured, 2),
                        "outliers_removed": n0 - len(df), "gap_over_5min": gap, "dep_berth_matched": bulunan[0] == lg["dep_pier_id"], "arr_berth_matched": bulunan[1] == lg["arr_pier_id"],
                        "duration_suspicious": schemas.duration_suspicious(measured, planned)})
            ais_rows += recs
    ais = pd.DataFrame(ais_rows)
    assert not schemas.check_columns(ais, "ais_kayit.csv")
    ais.to_csv(out / "ais_kayit_sentetik.csv.gz", index=False, compression="gzip")
    v = pd.DataFrame(val)
    v.to_csv(out / "ais_dogrulama_sentetik.csv", index=False)
    ok = v[~v.gap_over_5min]
    mape = float((abs(ok.measured_min - ok.planned_min) / ok.planned_min).mean() * 100)
    mape_cls = {c: round(float((abs(g.measured_min - g.planned_min) / g.planned_min).mean() * 100), 2)
                for c, g in ok.groupby("vessel_class")}

    # ---- 7. Ozet --------------------------------------------------------------------
    n_runs_hi = hi.run_id.nunique()
    summary = {
        "tarife_saat_hucresi_kapsam_ici": rep.cells_total,
        "tarife_saat_hucresi_kullanilan": rep.cells_used,
        "tarife_kapsami_pct": round(100 * rep.cells_used / rep.cells_total, 2),
        "tarife_saat_hucresi_kapsam_disi": rep.cells_excluded,
        "tarife_kapsami_tum_tablolar_pct": round(100 * rep.cells_used / (rep.cells_total + rep.cells_excluded), 2),
        "kapsam_disi_tablolar": TT.KAPSAM_DISI,
        "uyarilar": rep.warnings,
        "hat_sayisi": int(sef.line_id.nunique()),
        "sefer_sayisi_gemi_hareketi": {d: int(sef[sef.day_type == d].run_id.nunique()) for d in DAY_CODE},
        "bacak_sayisi": {d: int((sef.day_type == d).sum()) for d in DAY_CODE},
        "iskele_kalkis_sayisi_hafta_ici": int(len(hi)),
        "aktif_iskele_kml": len(piers),
        "kis_tarifesinde_kullanilan_iskele": len(visited),
        "varis_saati_kaynagi": sef.arr_time_source.value_counts().to_dict(),
        "sure_modeli_dk": {c: {"sabit_dk": round(a, 2), "dk_per_nm": round(b, 2)}
                           for c, (a, b) in reg.items()},
        "filo_buyuklugu_turetilen": fleet,
        "bos_seyir_sayisi": dict(Counter(dh_df.day_type)) if len(dh_df) else {},
        "hiz_siniri_asilan_bacak": int(en.speed_capped.sum()),
        "gecikme_dk": {"medyan": round(float(en.delay_min[en.speed_capped].median()), 2), "en_cok": round(float(en.delay_min.max()), 2)},
        "hat_verisi_olan_iskele_cifti": sum(tuple(sorted(c)) in iskele._hat_nm() for c in {frozenset(x) for x in zip(sef.dep_pier_id, sef.arr_pier_id)}),
        "iskele_cifti": len({frozenset(x) for x in zip(sef.dep_pier_id, sef.arr_pier_id)}),
        "sentetik_ais": {"bacak": len(v), "mesaj": len(ais), "aykiri_elenen": int(v.outliers_removed.sum()),
                         "bosluklu_bacak": int(v.gap_over_5min.sum()),
                         "kalkis_iskele_eslesme_pct": round(100 * v.dep_berth_matched.mean(), 1),
                         "varis_iskele_eslesme_pct": round(100 * v.arr_berth_matched.mean(), 1),
                         "sure_MAPE_pct": round(mape, 2), "sure_MAPE_sinif_pct": mape_cls},
    }
    (out / "veri_ozeti.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("kapsam_disi_tablolar",)},
                     ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
