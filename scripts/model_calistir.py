"""Kis tarifesinden turetilen (sentetik enerjili) veriyle modelin alt aglarda ve tum agda calistirilmasi.

Kullanim:
  python scripts/model_calistir.py [--runs 30] [--senaryolar]

Adimlar:
  1. Temel senaryo (E-LFP-H10-M0), hafta ici tasarim gunu: HALIC, ADALAR, MERKEZ alt aglari ve TUM_AG
     icin MILP (HiGHS) ve genetik algoritma (her kural icin --runs tohum).
  2. Tum ag icin odunlesim egrisi: en fazla N sarj unitesi kisitiyla MILP -> Re ve Z; temel hipotez
     (iskelelerin en fazla %20'si -> seferlerin en az %80'i) bu egriden okunur.
  3. (--senaryolar) Ek 3'teki 16 senaryonun tum agda MILP ile cozumu.
Ciktilar: cikti/tarife_sentetik/
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from vapur_opt import ag, metrics
from vapur_opt.check import verify
from vapur_opt.ga import run_ga
from vapur_opt.milp import solve_milp
from vapur_opt.schemas import COLUMNS
from vapur_opt.senaryo import BASE, all_scenarios

OUT = ROOT / "cikti" / "tarife_sentetik"


def result_row(inst, sol, scen, run_id, gap, net):
    co2 = metrics.co2_t_per_year(inst, sol)
    return {
        "scenario_id": scen.code, "method": sol["method"], "run_id": run_id,
        "charging_piers": ";".join(f"{i}:{int(inst.charger_kw[j])}kW" for i, j in sorted(sol["chargers"].items())),
        "battery_kwh_by_class": json.dumps({k: round(b) for k, b in sorted(sol["battery_kwh"].items())}),
        "cost_tl": round(sol["objective"]), "electric_share_pct": round(metrics.electric_share(inst, sol), 2),
        "co2_t": round(co2["reduction_t"], 1), "gap_pct": None if gap is None else round(gap, 3),
        "runtime_s": round(sol["runtime_s"], 2),
        "network": net, "n_piers": len(inst.piers), "n_vessels": len(inst.vessels), "n_trips": inst.n_trips,
        "n_chargers": len(sol["chargers"]), "charger_share_pct": round(metrics.charger_share(inst, sol), 2),
        "co2_diesel_ref_t": round(co2["diesel_ref_t"], 1), "co2_electric_t": round(co2["electric_t"], 1),
        "grid_mwh_per_year": round(co2["grid_mwh_per_year"], 1), "verified": verify(inst, sol)["ok"],
    }


def plot_map(d, inst, sol, path):
    isk = d["iskeleler"].set_index("pier_id")
    used = isk.loc[inst.piers]
    fig, ax = plt.subplots(figsize=(7.5, 8))
    ax.scatter(used.lon, used.lat, s=14, color="#8a8f98", zorder=2, label="Aday iskele")
    colors = {0: "#f2b134", 1: "#e8743b", 2: "#c0392b"}
    for j, kw in enumerate(inst.charger_kw):
        sel = [i for i, jj in sol["chargers"].items() if jj == j]
        if sel:
            ax.scatter(isk.loc[sel].lon, isk.loc[sel].lat, s=60 + 40 * j, color=colors[j], edgecolor="black",
                       zorder=3, label=f"Şarj ünitesi {int(kw)} kW")
    for pid, r in used.iterrows():
        ax.annotate(r["name"], (r.lon, r.lat), fontsize=6, xytext=(3, 2), textcoords="offset points")
    ax.set_aspect(1 / math.cos(math.radians(41.0)))
    ax.set_xlabel("Boylam"); ax.set_ylabel("Enlem")
    ax.set_title(f"MILP şarj iskelesi seçimi, tüm ağ ({BASE.code}, sentetik enerji)")
    ax.legend(fontsize=7, loc="lower left")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--senaryolar", action="store_true")
    ap.add_argument("--time-limit", type=int, default=900)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    d = ag.load()
    rows, summary = [], {"senaryo": BASE.code, "gun": "hafta_ici", "ga_calistirma": args.runs, "aglar": {}}
    nets = list(ag.ALT_AGLAR.items()) + [("TUM_AG", None)]
    full = None
    for net, lines in nets:
        inst = ag.build_instance(d, lines, scenario=BASE, name=net)
        m = solve_milp(inst, time_limit_s=args.time_limit)
        m_ok = verify(inst, m)["ok"]
        rows.append(result_row(inst, m, BASE, 0, 0.0, net))
        info = {"hatlar": lines or "hepsi", "iskele": len(inst.piers), "gemi": len(inst.vessels),
                "gemi_sinif": {k: inst.n_k(k) for k in inst.classes}, "bacak": inst.n_trips,
                "bos_seyir": inst.notes["deadheads"],
                "milp": {"durum": m["status"], "Z_tl": round(m["objective"]), "sure_s": round(m["runtime_s"], 2),
                         "degisken": m["n_vars"], "kisit": m["n_cons"], "dogrulama": m_ok,
                         "sarj": {i: int(inst.charger_kw[j]) for i, j in sorted(m["chargers"].items())},
                         "batarya_kwh": {k: round(b) for k, b in m["battery_kwh"].items()},
                         "Re_pct": round(metrics.electric_share(inst, m), 2),
                         "Ri_pct": round(metrics.charger_share(inst, m), 2),
                         "co2": {k: round(v, 1) for k, v in metrics.co2_t_per_year(inst, m).items()}}}
        print(f"\n[{net}] {len(inst.piers)} iskele, {len(inst.vessels)} gemi, {inst.n_trips} bacak")
        print(f"  MILP {m['status']} Z={m['objective']:,.0f} TL/yil  {m['runtime_s']:.1f} s  Re={info['milp']['Re_pct']}%"
              f"  Ri={info['milp']['Ri_pct']}%  sarj={info['milp']['sarj']}  B={info['milp']['batarya_kwh']}  kontrol={m_ok}")
        for rule in ("maks", "ihtiyac"):
            sols = []
            for seed in range(1, args.runs + 1):
                s = run_ga(inst, seed=seed, rule=rule)
                sols.append(s)
                rows.append(result_row(inst, s, BASE, seed, metrics.optimality_gap(s["objective"], m["objective"]), net))
            gaps = [metrics.optimality_gap(s["objective"], m["objective"]) for s in sols]
            best = min(sols, key=lambda s: s["objective"])
            info[f"ga_{rule}"] = {
                "Z_en_iyi": round(best["objective"]), "Z_ort": round(statistics.mean(s["objective"] for s in sols)),
                "Z_std": round(statistics.pstdev(s["objective"] for s in sols)),
                "fark_en_iyi_pct": round(min(gaps), 3), "fark_ort_pct": round(statistics.mean(gaps), 3),
                "fark_en_kotu_pct": round(max(gaps), 3), "sure_ort_s": round(statistics.mean(s["runtime_s"] for s in sols), 2),
                "tum_cozumler_dogrulandi": all(verify(inst, s)["ok"] for s in sols)}
            g = info[f"ga_{rule}"]
            print(f"  GA-{rule}: en iyi fark {g['fark_en_iyi_pct']}%, ortalama {g['fark_ort_pct']}%, "
                  f"en kotu {g['fark_en_kotu_pct']}%, {g['sure_ort_s']} s/calistirma")
            if net == "TUM_AG" and rule == "ihtiyac":
                ga_hist = [s["history"] for s in sols[:10]]
        summary["aglar"][net] = info
        if net == "TUM_AG":
            full = (inst, m)

    # ---- Odunlesim egrisi ve hipotez -------------------------------------------------
    inst, m = full
    n_star = len(m["chargers"])
    curve = []
    lim = math.floor(0.20 * len(inst.piers))
    for n in sorted(set(range(0, n_star, 2)) | {lim, n_star}):
        s = m if n == n_star else solve_milp(inst, time_limit_s=args.time_limit, max_chargers=n)
        curve.append({"en_fazla_unite": n, "kurulan": len(s["chargers"]), "Ri_pct": round(metrics.charger_share(inst, s), 2),
                      "Re_pct": round(metrics.electric_share(inst, s), 2), "Z_tl": round(s["objective"]),
                      "durum": s["status"], "batarya_kwh": {k: round(b) for k, b in s["battery_kwh"].items()},
                      "sarj": {i: int(inst.charger_kw[j]) for i, j in sorted(s["chargers"].items())}})
        print(f"  N<={n:2d}: Ri={curve[-1]['Ri_pct']:5.1f}%  Re={curve[-1]['Re_pct']:5.1f}%  Z={s['objective']:,.0f}")
    pd.DataFrame(curve).to_csv(OUT / "odunlesim_egrisi.csv", index=False)
    at_lim = next(c for c in curve if c["en_fazla_unite"] == lim)
    summary["hipotez"] = {"aday_iskele": len(inst.piers), "yuzde20_unite": lim, "Re_pct_bu_sinirda": at_lim["Re_pct"],
                          "Z_tl_bu_sinirda": at_lim["Z_tl"], "Z_tl_kisitsiz": round(m["objective"]),
                          "hedef_Re_pct": 80.0, "sonuc": "destekleniyor" if at_lim["Re_pct"] >= 80 else "desteklenmiyor",
                          "not": "Sentetik enerji ve maliyetlerle; gercek veriyle yeniden sinanacak."}
    summary["odunlesim"] = curve

    fig, ax1 = plt.subplots(figsize=(7.5, 4))
    ax1.plot([c["Ri_pct"] for c in curve], [c["Re_pct"] for c in curve], marker="o", color="#1f6f8b", label="Re")
    ax1.axvline(20, color="grey", ls="--", lw=1); ax1.axhline(80, color="grey", ls="--", lw=1)
    ax1.set_xlabel("Şarj ünitesi kurulan iskele oranı Ri (%)"); ax1.set_ylabel("Elektrikli sefer oranı Re (%)")
    ax2 = ax1.twinx()
    ax2.plot([c["Ri_pct"] for c in curve], [c["Z_tl"] / 1e6 for c in curve], marker="s", color="#c0392b", alpha=0.7, label="Z")
    ax2.set_ylabel("Toplam yıllık maliyet Z (milyon TL)")
    ax1.set_title("Tüm ağ ödünleşim eğrisi (MILP, sentetik enerji, E-LFP-H10-M0)")
    fig.tight_layout(); fig.savefig(OUT / "odunlesim_egrisi.png", dpi=160); plt.close(fig)

    plot_map(d, inst, m, OUT / "sarj_iskeleleri_harita.png")

    fig, ax = plt.subplots(figsize=(8, 3.6))
    for h in ga_hist:
        ax.plot([x / 1e6 for x in h], lw=0.8, alpha=0.7)
    ax.axhline(m["objective"] / 1e6, color="black", ls="--", lw=1, label="MILP optimumu")
    ax.set_ylim(m["objective"] / 1e6 * 0.99, m["objective"] / 1e6 * 1.3)
    ax.set_xlabel("Kuşak"); ax.set_ylabel("En iyi Z (milyon TL/yıl)")
    ax.set_title("GA yakınsaması, tüm ağ (ihtiyaç kuralı, ilk 10 çalıştırma)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "ga_yakinsama_tum_ag.png", dpi=160); plt.close(fig)

    # SoC yorungesi: her siniftan en cok bacakli gemi
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for k in inst.classes:
        v = max((v for v in inst.vessels if v.vessel_class == k), key=lambda v: len(v.trips))
        Bk = m["battery_kwh"][k]; tr = m["trajectories"][v.vessel_id]
        xs, ys = [0], [tr["E"][0] / Bk * 100]
        for s, t in enumerate(v.trips):
            after = tr["E"][s] - t.energy_kwh + tr["u"][s]
            xs += [s + 0.7, s + 1]; ys += [after / Bk * 100, tr["E"][s + 1] / Bk * 100]
        ax.plot(xs, ys, lw=1, label=f"{v.vessel_id} ({k}, {Bk:.0f} kWh, {len(v.trips)} bacak)")
    ax.axhline(inst.soc_min * 100, color="grey", ls="--", lw=1); ax.axhline(inst.soc_max * 100, color="grey", ls="--", lw=1)
    ax.set_xlabel("Bacak sırası"); ax.set_ylabel("Doluluk (%)"); ax.legend(fontsize=7)
    ax.set_title("Tüm ağ MILP çözümünde batarya doluluk yörüngesi (sentetik enerji)")
    fig.tight_layout(); fig.savefig(OUT / "soc_yorungesi_tum_ag.png", dpi=160); plt.close(fig)

    # ---- 16 senaryo (istege bagli) ---------------------------------------------------
    if args.senaryolar:
        sc_rows = []
        for sc in all_scenarios():
            inst_s = ag.build_instance(d, None, scenario=sc, name="TUM_AG")
            s = solve_milp(inst_s, time_limit_s=args.time_limit)
            r = result_row(inst_s, s, sc, 0, 0.0, "TUM_AG")
            rows.append(r); sc_rows.append(r)
            print(f"  {sc.code}: Z={s['objective']:,.0f} Re={r['electric_share_pct']}% Ri={r['charger_share_pct']}%")
        pd.DataFrame(sc_rows).to_csv(OUT / "senaryolar_tum_ag.csv", index=False)

    df = pd.DataFrame(rows)
    df = df[COLUMNS["sonuc_senaryo.csv"] + [c for c in df.columns if c not in COLUMNS["sonuc_senaryo.csv"]]]
    df.to_csv(OUT / "sonuc_senaryo.csv", index=False)
    (OUT / "ozet.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nHipotez: {summary['hipotez']}")
    print(f"Ciktilar: {OUT}")


if __name__ == "__main__":
    main()
