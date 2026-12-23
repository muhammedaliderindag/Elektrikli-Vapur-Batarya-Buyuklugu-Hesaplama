"""Yaslanma, unite arizasi, paylasilan unite, iskele yuku ve gece sarji maliyeti."""
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vapur_opt import ag, dayaniklilik as d, panel
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.instance import toy_instance
from vapur_opt.milp import solve_milp
from vapur_opt.panel import Karar, Secim
from vapur_opt.simulate import simulate


@pytest.fixture(scope="module")
def temel():
    inst = ag.build_instance(ag.load(), name="TUM_AG")
    r = panel._referans(Secim())
    return inst, {i: inst.charger_kw.index(kw) for i, kw in r["sarj_kw"].items()}, r["batarya_kwh"]


def test_yaslanma_yeni_bataryada_kayitli_sonuc_ve_pay_kadar_dayanir(temel):
    inst, sarj, bat = temel
    y = d.yaslanma(inst, sarj, bat)
    assert y["kapasite"][0]["Re_pct"] == 100
    eksik = [r["eksik_kwh_gun"] for r in y["kapasite"]]
    assert eksik == sorted(eksik) and eksik[-1] > 0
    pay = min(s["pay_pct"] for s in y["siniflar"].values()) / 100
    for f, yeter in ((1 - pay + 1e-4, True), (1 - pay - 1e-3, False)):
        assert (d._ozet(inst, sarj, {k: f * b for k, b in bat.items()})["yetmeyen_gemi"] == 0) == yeter


def test_yaslanma_yili_formulu_saglar():
    t = d.yaslanma_yili(20, 1.5)
    assert d.OMUR_KAYBI * (1.5 * 365 * t / d.CEVRIM_OMRU) ** 0.5 + d.TAKVIM_KAYBI * t ** 0.5 == pytest.approx(20)


def test_ariza_her_uniteyi_bir_kez_cikarir(temel):
    inst, sarj, bat = temel
    a = d.ariza(inst, sarj, bat)
    assert {r["iskele"] for r in a} == set(sarj) and a[0]["eksik_kwh_gun"] == max(r["eksik_kwh_gun"] for r in a) > 0


@pytest.mark.parametrize("olcek", [1.0, 0.8])
def test_paylasilmayan_unite_simulasyonla_ayni(temel, olcek):
    inst, sarj, bat = temel
    b = {k: olcek * x for k, x in bat.items()}
    p, s = d.paylasimli(inst, sarj, b, ortak=False), d._ozet(inst, sarj, b)
    assert p["eksik_kwh_gun"] == pytest.approx(s["eksik_kwh_gun"], abs=0.1)
    assert p["yetmeyen_gemi"] == s["yetmeyen_gemi"] and p["Re_pct"] == pytest.approx(s["Re_pct"])


def test_paylasilan_unite_yetmez_yeterli_adet_yeter(temel):
    inst, sarj, bat = temel
    k = panel.sonuclar()["dayaniklilik"]["paylasim"]
    tek = d.paylasimli(inst, sarj, bat)
    assert tek["yetmeyen_gemi"] == k["tek_unite"]["yetmeyen_gemi"] > 0
    assert d.paylasimli(inst, sarj, bat, k["adet"])["yetmeyen_gemi"] == 0


def test_iskele_yuku_sarj_enerjisiyle_tutarli(temel):
    inst, sarj, bat = temel
    y = d.iskele_yuku(inst, sarj, bat)
    assert y["toplam"]["tepe_kw"] >= y["iskeleler"][0]["tepe_kw"] == max(i["tepe_kw"] for i in y["iskeleler"])
    for i in y["iskeleler"]:       # tek gemi baglıyken unite gucu asilamaz
        assert i["tepe_kw"] <= i["kw"] * i["ayni_anda"] + 1e-6 and (i["ayni_anda"] > 1 or i["asim_dk"] == 0)
    s = simulate(replace(inst, gece_sarji=True), sarj, bat, "ihtiyac")["objective"] - simulate(inst, sarj, bat, "ihtiyac")["objective"]
    assert s == pytest.approx(inst.days * inst.elec_price * y["gece"]["toplam_kwh"])


def test_gece_sarjli_milp_butun_seceneklerin_en_iyisi():
    inst = replace(toy_instance(3), gece_sarji=True)
    m = solve_milp(inst, max_chargers=2, mip_gap=0.0)
    assert m["objective"] == pytest.approx(tum_secenekler(inst, 2)["objective"], rel=1e-6) and verify(inst, m)["ok"]


def test_gece_sarji_panelde_ayri_kalem_ve_toplama_dahil():
    def g(**girdi):
        return panel.simule(Karar(secim=Secim(ag="HALIC", girdi=girdi), sarj_kw={"USKUDAR": 500}, batarya_kwh={"orta": 1000}))
    a, b = g(), g(gece_sarji=True)
    assert "gece" not in a["kalemler_tl"] and b["kalemler_tl"]["gece"] > 0 and b["dogrulama"]["ok"]
    assert sum(b["kalemler_tl"].values()) == pytest.approx(b["Z_tl"]) == pytest.approx(a["Z_tl"] + b["kalemler_tl"]["gece"])


def test_panel_ozeti_json_ve_unitesiz_yerlesim():
    from fastapi.encoders import jsonable_encoder
    k = Karar(secim=Secim(ag="HALIC"), sarj_kw={}, batarya_kwh={"orta": 1000})
    r = panel.dayaniklilik_ozeti(k)
    jsonable_encoder(r)
    assert r["ariza"] == [] and r["yuk"]["toplam"] is None
    jsonable_encoder(panel.dayaniklilik_ozeti(k.model_copy(update={"sarj_kw": {"USKUDAR": 500}})))
