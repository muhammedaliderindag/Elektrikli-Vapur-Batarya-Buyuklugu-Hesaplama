"""Yaslanma, unite arizasi, paylasilan unite, iskele yuku ve gece sarji maliyeti."""
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vapur_opt import ag, dayaniklilik as d, panel, senaryo
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.instance import Instance, Trip, Vessel, paylasimli_ornek, toy_instance
from vapur_opt.metrics import electric_share
from vapur_opt.milp import solve_milp
from vapur_opt.panel import Karar, Secim
from vapur_opt.senaryo import CHARGER_COST_TL_YR
from vapur_opt.simulate import simulate


@pytest.fixture(scope="module")
def temel():
    inst = ag.build_instance(ag.load(), name="TUM_AG")
    r = panel._referans(Secim())
    return inst, {i: inst.charger_kw.index(kw) for i, kw in r["sarj_kw"].items()}, r["batarya_kwh"]


def test_yaslanma_yeni_bataryada_kayitli_sonuc_ve_pay_kadar_dayanir(temel):
    inst, sarj, _ = temel
    bat = {k: 1.1 * max(d.gereken_kwh(inst, sarj, v) for v in inst.vessels if v.vessel_class == k) for k in inst.classes}      # %10 payli batarya
    y = d.yaslanma(inst, sarj, bat)
    assert y["kapasite"][0]["Re_pct"] == 100
    eksik = [r["eksik_kwh_gun"] for r in y["kapasite"]]
    assert all(a <= b + 1e-6 for a, b in zip(eksik, eksik[1:])) and eksik[-1] > 0
    pay = min(s["pay_pct"] for s in y["siniflar"].values()) / 100
    for f, yeter in ((1 - pay + 1e-4, True), (1 - pay - 1e-3, False)):
        assert (d._ozet(inst, sarj, {k: f * b for k, b in bat.items()})["yetmeyen_gemi"] == 0) == yeter


def test_yaslanma_yili_formulu_saglar():
    t = d.yaslanma_yili(20, 1.5)
    assert senaryo.OMUR_KAYBI * (1.5 * 365 * t / senaryo.CEVRIM_OMRU) ** 0.5 + senaryo.TAKVIM_KAYBI * t ** 0.5 == pytest.approx(20)


def test_ariza_her_uniteyi_bir_kez_cikarir(temel):
    inst, sarj, bat = temel
    a = d.ariza(inst, sarj, bat)
    assert {r["iskele"] for r in a} == set(sarj) and a[0]["eksik_kwh_gun"] == max(r["eksik_kwh_gun"] for r in a) > 0


@pytest.mark.parametrize("olcek", [1.0, 0.8])
def test_bol_uniteyle_paylasim_simulasyonla_ayni(temel, olcek):
    inst, sarj, bat = temel
    b = {k: olcek * x for k, x in bat.items()}
    bol = replace(inst, charger_adet=[99] * len(inst.charger_kw))
    p, s = simulate(bol, sarj, b), simulate(inst, sarj, b, "ihtiyac")
    assert p["objective"] == pytest.approx(s["objective"], rel=1e-6) and verify(bol, p)["ok"]
    assert electric_share(bol, p) == pytest.approx(electric_share(inst, s), abs=0.11)      # LP eksigi baska sefere kaydirabilir


def test_tek_unite_paylasilinca_kayitli_sonuc(temel):
    inst, sarj, bat = temel
    tek = d.paylasimli(inst, sarj, bat)
    assert tek == pytest.approx(panel.sonuclar()["dayaniklilik"]["paylasim"]["tek_unite"], abs=1e-6)
    zayif = {i: 0 for i in sarj}      # butun uniteler 500 kW: paylasim sonucu kotulestirir
    assert d.paylasimli(inst, zayif, bat)["eksik_kwh_gun"] > d._ozet(inst, zayif, bat)["eksik_kwh_gun"] + 1


def es_zamanli(adet: int, gemi: int = 3) -> Instance:
    """Butun gemiler A iskelesinde ayni 10 dakikada bekler."""
    seferler = [Trip(f"s{s}", 100.0, 1 / 6 if s < 7 else 0.0, "AB"[s % 2], 480 + 40 * s) for s in range(8)]
    return paylasimli_ornek(Instance(
        piers=["A", "B"], charger_kw=[500.0, 1000.0], charger_cost=[900_000.0, 1_500_000.0], classes=["k"],
        vessels=[Vessel(f"g{i}", "k", list(seferler)) for i in range(gemi)], battery_levels_kwh=[300, 500, 800, 1200],
        battery_cost_per_kwh=2_000.0, elec_price=3.0, unmet_cost=1_000.0, c_max=2.0, notes={}), adet)


def test_paylasimli_milp_butun_seceneklerin_en_iyisi():
    inst = es_zamanli(3)
    m, t = solve_milp(inst, mip_gap=0.0), tum_secenekler(inst)
    assert m["objective"] == pytest.approx(t["objective"], rel=1e-6) and verify(inst, m)["ok"]
    assert solve_milp(replace(inst, charger_adet=None), mip_gap=0.0)["objective"] < m["objective"] - 1       # paylasim kisiti baglayici


def test_denetim_asilan_iskele_gucunu_yakalar():
    inst = es_zamanli(3)
    s = simulate(inst, {"A": inst.secenek(500, 3), "B": inst.secenek(500, 3)}, {"k": 500})
    assert verify(inst, s)["ok"]
    dar = replace(inst, charger_adet=[1] * len(inst.charger_kw))
    assert any("toplam gucu" in e for e in verify(dar, s)["errors"])


def test_unite_adedi_yalnizca_paylasim_acikken():
    k = dict(sarj_kw={"USKUDAR": 500}, batarya_kwh={"orta": 1000}, adet={"USKUDAR": 2})
    with pytest.raises(HTTPException):
        panel.simule(Karar(secim=Secim(ag="HALIC"), **k))
    g = panel.simule(Karar(secim=Secim(ag="HALIC", girdi={"paylasim": True}), **k))
    assert g["adet"] == {"USKUDAR": 2} and g["kalemler_tl"]["sarj"] == pytest.approx(2 * CHARGER_COST_TL_YR[0]) and g["dogrulama"]["ok"]


def test_kayitli_paylasimli_cozum_panelde_ayni():
    s = Secim(girdi={"paylasim": True})
    r = panel._referans(s)
    g = panel.simule(Karar(secim=s, sarj_kw=r["sarj_kw"], adet=r["adet"], batarya_kwh=r["batarya_kwh"]))
    assert g["Z_tl"] == pytest.approx(r["Z_tl"], rel=1e-6) and g["dogrulama"]["ok"]
    assert g["Z_tl"] >= panel.sonuclar()["dayaniklilik"]["paylasim"]["paylasimsiz"]["alt_sinir_tl"] - 1        # paylasim kisiti maliyeti dusuremez


def test_iskele_yuku_sarj_enerjisiyle_tutarli(temel):
    inst, sarj, bat = temel
    y = d.iskele_yuku(inst, sarj, bat)
    assert y["toplam"]["tepe_kw"] >= y["iskeleler"][0]["tepe_kw"] == max(i["tepe_kw"] for i in y["iskeleler"])
    for i in y["iskeleler"]:       # tek gemi baglıyken unite gucu asilamaz
        assert i["tepe_kw"] <= i["kw"] * i["ayni_anda"] + 1e-6 and (i["ayni_anda"] > 1 or i["asim_dk"] == 0)
    s = simulate(inst, sarj, bat, "ihtiyac")
    assert y["gece"]["toplam_kwh"] == pytest.approx(sum(n["q"] for n in s["gece"].values()) / inst.eta_c) == pytest.approx(sum(i["kwh"] for i in y["gece"]["iskeleler"]))
    assert y["gece"]["unitesiz_iskele"] == 0 and max(i["saat"] for i in y["gece"]["iskeleler"]) <= y["gece"]["saat_sinir"] * (1 + 1e-4)
    eski = replace(inst, gece=[])      # gece yeri modellenmezse gemi son iskelesinde dolar
    fark = simulate(eski, sarj, bat, "ihtiyac")["objective"] - simulate(replace(eski, gece_sarji=False), sarj, bat, "ihtiyac")["objective"]
    assert fark == pytest.approx(inst.days * inst.elec_price * d.iskele_yuku(eski, sarj, bat)["gece"]["toplam_kwh"])


def test_gece_sarjli_milp_butun_seceneklerin_en_iyisi():
    inst = replace(toy_instance(3), gece_sarji=True)
    m = solve_milp(inst, max_chargers=2, mip_gap=0.0)
    assert m["objective"] == pytest.approx(tum_secenekler(inst, 2)["objective"], rel=1e-6) and verify(inst, m)["ok"]


def test_gece_sarji_panelde_ayri_kalem_ve_toplama_dahil():
    def g(**girdi):
        return panel.simule(Karar(secim=Secim(ag="HALIC", girdi=girdi), sarj_kw={"USKUDAR": 500}, batarya_kwh={"orta": 1000}))
    a, b, yer = g(gece_sarji=False), g(gece_yeri=False), g()
    assert "gece" not in a["kalemler_tl"] and b["kalemler_tl"]["gece"] > 0 and b["dogrulama"]["ok"]
    assert sum(b["kalemler_tl"].values()) == pytest.approx(b["Z_tl"]) == pytest.approx(a["Z_tl"] + b["kalemler_tl"]["gece"])
    assert sum(yer["kalemler_tl"].values()) == pytest.approx(yer["Z_tl"]) and yer["Z_tl"] > b["Z_tl"] and yer["dogrulama"]["ok"]


def test_panel_ozeti_json_ve_unitesiz_yerlesim():
    from fastapi.encoders import jsonable_encoder
    k = Karar(secim=Secim(ag="HALIC"), sarj_kw={}, batarya_kwh={"orta": 1000})
    r = panel.dayaniklilik_ozeti(k)
    jsonable_encoder(r)
    assert r["ariza"] == [] and r["yuk"]["toplam"] is None
    jsonable_encoder(panel.dayaniklilik_ozeti(k.model_copy(update={"sarj_kw": {"USKUDAR": 500}})))
