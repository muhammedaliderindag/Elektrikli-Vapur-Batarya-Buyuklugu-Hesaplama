"""Temel modele eklenen duzeltmeler ve bagimsiz karsilastirmalar: ONERI on ayari, baglanti suresi, iskelede otel yuku, LP, ikinci cozucu, CO2."""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scripts")]

from vapur_opt import ag, metrics
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.ga import run_ga
from vapur_opt.instance import Instance, Trip, Vessel, toy_instance
from vapur_opt.milp import solve_milp
from vapur_opt.senaryo import Scenario, diesel_cost_per_battery_kwh
from vapur_opt.simulate import simulate


@pytest.fixture(scope="module")
def d():
    return ag.load()


def test_baglanti_ve_bekleme_oteli_oneri_modeline_eklenir(d):
    """Uc duzeltme kapaliyken (ONERI) enerji yalnizca seyir; aciliken fark, her beklemede otel yuku ve 1 dk'dir."""
    o, t = (ag.build_instance(d, ag.ALT_AGLAR["HALIC"], girdi=g) for g in (ag.ONERI, ag.Girdi()))
    assert (o.gece_sarji, t.gece_sarji) == (False, True)
    otel = t.notes["siniflar"]["orta"].hotel_kw
    for a, b in zip(o.vessels, t.vessels):
        for x, y in zip(a.trips, b.trips):
            assert x.trip_id == y.trip_id
            assert y.wait_h == pytest.approx(max(0, x.wait_h - 1 / 60), abs=1e-9)
            assert y.energy_kwh == x.energy_kwh and x.otel_kwh == 0 and y.otel_kwh == pytest.approx(otel * x.wait_h, abs=1e-3)


def test_bekleme_oteli_uniteli_iskelede_sarj_sirasinda_karsilanir():
    """10 saatlik beklemenin 500 kWh otel yuku, unite varsa bataryayi zorlamaz; yoksa bataryadan ya da eksikten karsilanir."""
    v = Vessel("g", "k", [Trip("a", 60.0, 10.0, "A", 480, otel_kwh=500.0), Trip("b", 60.0, 0.0, "B", 1200)])
    inst = Instance(piers=["A", "B"], charger_kw=[500.0], charger_cost=[1e6], classes=["k"], vessels=[v], battery_levels_kwh=[100, 1000],
                    battery_cost_per_kwh=2_000.0, elec_price=3.0, unmet_cost=1_000.0, gece_sarji=True)
    for sarj, eksik in (({"A": 0}, 0.0), ({}, 60 + 500 + 60 - 70)):
        s = simulate(inst, sarj, {"k": 100.0}, "ihtiyac")
        assert verify(inst, s)["ok"] and sum(s["trajectories"]["g"]["u"]) == pytest.approx(eksik)
        assert s["objective"] == pytest.approx(solve_milp(inst, sabit=(sarj, {"k": 100.0}))["objective"])
    m = solve_milp(inst, mip_gap=0.0)
    assert m["objective"] == pytest.approx(tum_secenekler(inst)["objective"]) and m["battery_kwh"] == {"k": 100}


def test_sarj_kurali_en_iyi_dagitimla_ayni(d):
    """Rastgele yerlesim ve bataryalarda 'ihtiyac' kurali, sarji serbestce dagitan LP kadar iyidir."""
    inst, rng = ag.build_instance(d, ag.ALT_AGLAR["HALIC"]), np.random.default_rng(7)
    for _ in range(25):
        sarj = {i: int(rng.integers(len(inst.charger_kw))) for i in inst.piers if rng.random() < 0.3}
        bat = {k: float(rng.choice(inst.levels_for(k))) for k in inst.classes}
        lp = solve_milp(inst, sabit=(sarj, bat))
        assert simulate(inst, sarj, bat, "ihtiyac")["objective"] == pytest.approx(lp["objective"], rel=1e-6)


def test_ikinci_cozucu_ayni_sonucu_bulur():
    inst = toy_instance(4)
    a, b = (solve_milp(inst, max_chargers=2, mip_gap=0.0, cbc=c) for c in (False, True))
    assert a["objective"] == pytest.approx(b["objective"], rel=1e-6) and verify(inst, b)["ok"]


def test_ga_alt_agda_yuzde_5_altinda(d):
    inst = ag.yillik_ornek(d, ag.ALT_AGLAR["HALIC"])
    g, m = run_ga(inst, seed=1), solve_milp(inst)
    assert verify(inst, g)["ok"] and -1e-6 <= metrics.optimality_gap(g["objective"], m["objective"]) < 5


def test_re_bos_seyri_saymaz_gemi_hareketi_butun_bacaklarini_ister():
    inst = toy_instance(3)
    s = simulate(inst, {}, {k: max(inst.levels_for(k)) for k in inst.classes})
    yetmeyen = [t.trip_id for v in inst.vessels for t, u in zip(v.trips, s["trajectories"][v.vessel_id]["u"]) if u > 1e-3]
    bos = replace(inst, notes={"legs": {t: {"line_id": "BOS"} for t in yetmeyen}})      # bataryasi yetmeyen bacaklar bos seyir olsaydi
    assert metrics.electric_share(inst, s) < 100 and metrics.electric_share(bos, s) == 100
    # Bir geminin butun bacaklari tek hareket sayilirsa, tek yetmeyen bacak hareketi dusurur
    tek = replace(inst, notes={"legs": {t.trip_id: {"line_id": "H", "run_id": "R"} for v in inst.vessels for t in v.trips}})
    eksik = {v.vessel_id for v in inst.vessels for t in v.trips if t.trip_id in yetmeyen}
    assert metrics.sailing_share(tek, s) == pytest.approx(100 * (1 - len(eksik) / len(inst.vessels))) and metrics.electric_share(tek, s) == metrics.electric_share(inst, s)


def test_temel_hipotez_gece_sarji_varsayimina_dayanmiyor():
    """Kisit (7) unitesiz iskelede de gece sarji sayar; o gemiler hic sarj olmazsa da 8 uniteyle Re >= %80."""
    import dogrulama
    g, kayit = dogrulama.gece_sarji(), dogrulama.OUT / "dogrulama.json"
    for x, y in zip(g, json.loads(kayit.read_text(encoding="utf-8"))["gece_sarji"], strict=True):
        assert x == pytest.approx(y)
        assert x["Re_sarjsiz_pct"] <= x["Re_pct"] + 0.01 and x["Re_yer_degistirerek_pct"] <= x["Re_pct"] + 0.01
    assert min(x["Re_sarjsiz_pct"] for x in g if x["en_fazla_unite"] == 8) >= 80


def test_yapilamayan_seferler_re_ile_tutar_ve_nedeni_giderince_yapilir(d):
    import csv
    out = ag.ROOT / "cikti" / "tarife_sentetik"
    kararlar = json.loads((out / "hafta_sonu.json").read_text(encoding="utf-8"))
    kayit = list(csv.DictReader((out / "yapilamayan_seferler.csv").open(encoding="utf-8")))
    inst = ag.yillik_ornek(d)
    for ad in ("ortak_karar", "yuzde20_unite"):
        k = kararlar[ad]
        sarj = {i: inst.secenek(kw) for i, kw in k["sarj_kw"].items()}
        s = simulate(inst, sarj, k["batarya_kwh"], "ihtiyac")
        r = metrics.yapilamayan_seferler(inst, s)
        assert len(r) == sum(not ok for *_, ok in metrics._tamamlanan(inst, s)) > 0
        assert [(x["hat"], round(x["eksik_kwh"], 1)) for x in r] == [(x["hat"], float(x["eksik_kwh"])) for x in kayit if x["karar"] == ad]
        en_buyuk = simulate(inst, sarj, {c: max(inst.levels_for(c)) for c in inst.classes}, "ihtiyac")
        hala = {x["sefer"] for x in metrics.yapilamayan_seferler(inst, en_buyuk)}
        assert all(("Batarya küçük" in x["nedenler"]) == (x["sefer"] not in hala) for x in r)
    bos = simulate(inst, {}, {c: 0.0 for c in inst.classes}, "ihtiyac")      # bataryasiz: hicbir bacak yapilamaz
    assert len(metrics.yapilamayan_seferler(inst, bos)) == len(metrics._tamamlanan(inst, bos))


def test_hibritte_eksik_enerji_dizel_yakar(d):
    hat = ag.ALT_AGLAR["HALIC"]
    h = ag.build_instance(d, hat, scenario=Scenario("H", "LFP", 10, "M0"))
    assert h.unmet_cost == pytest.approx(diesel_cost_per_battery_kwh())
    en_az, en_cok = ({k: float(f(h.levels_for(k))) for k in h.classes} for f in (min, max))
    az, cok = simulate(h, {}, en_az), simulate(h, {i: len(h.charger_kw) - 1 for i in h.piers}, en_cok)
    a, c = metrics.co2_t_per_year(h, az), metrics.co2_t_per_year(h, cok)
    assert sum(sum(t["u"]) for t in az["trajectories"].values()) > 0
    assert 0 <= a["reduction_t"] < c["reduction_t"]


def test_dusuk_maliyet_senaryosu(d):
    m0, eksi = (ag.build_instance(d, ag.ALT_AGLAR["HALIC"], scenario=Scenario("E", "LFP", 10, m)) for m in ("M0", "M-"))
    assert eksi.battery_cost_per_kwh == pytest.approx(0.8 * m0.battery_cost_per_kwh)
    assert eksi.charger_cost == pytest.approx([0.8 * c for c in m0.charger_cost])
