import json
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vapur_opt import ag, panel
from vapur_opt.metrics import electric_share
from vapur_opt.milp import solve_milp
from vapur_opt.panel import CozumIstegi, Karar, Secim
from vapur_opt.simulate import eksik_kwh, simulate


def referans_karari(s: Secim, **degisen) -> Karar:
    r = panel.ag_bilgisi(s)["referans"]
    return Karar(**{"secim": s, "sarj_kw": r["sarj_kw"], "batarya_kwh": r["batarya_kwh"]} | degisen)


def ozet(net: str) -> dict:
    return json.loads((panel.CIKTI / "ozet.json").read_text(encoding="utf-8"))["aglar"][net]["milp"]


def ozet_iskele(net: str) -> int:
    return json.loads((panel.CIKTI / "ozet.json").read_text(encoding="utf-8"))["aglar"][net]["iskele"]


@pytest.mark.parametrize("net", ["TUM_AG", "MERKEZ", "ADALAR", "HALIC"])
def test_kayitli_cozum_panelde_ayni_sonucu_verir(net):
    k = ozet(net)
    for gun in ("hafta_ici", "pazar"):
        g = panel.simule(referans_karari(Secim(ag=net, gun=gun)))
        assert g["dogrulama"]["ok"] and len(panel.ag_bilgisi(Secim(ag=net, gun=gun))["iskeleler"]) == ozet_iskele(net) and g["Ri_pct"] == pytest.approx(k["Ri_pct"], abs=0.01)
        assert g["yillik"]["Z_tl"] == pytest.approx(k["Z_tl"], rel=1e-5)
        assert g["yillik"]["Re_pct"] == pytest.approx(k["Re_pct"], abs=0.01)
        assert g["yillik"]["co2_t"] == pytest.approx(k["co2"]["reduction_t"], abs=0.1)


@pytest.mark.parametrize("sevk", ["E", "H"])
def test_maliyet_kalemleri_toplami_amaca_esit(sevk):
    g = panel.simule(referans_karari(Secim(sevk=sevk), sarj_kw={}))
    assert g["kalemler_tl"]["karsilanamayan"] > 0 and g["karsilanamayan_kwh_gun"] > 0
    assert sum(g["kalemler_tl"].values()) == pytest.approx(g["Z_tl"])


def test_bacaklar_saatli_ve_gemi_icinde_kesintisiz():
    for v in panel.ag_bilgisi(Secim())["gemiler"]:
        for a, b in zip(v["bacaklar"], v["bacaklar"][1:]):
            assert a["t0"] < a["t1"] <= b["t0"] and a["varis"] == b["kalkis"]


@pytest.mark.parametrize("degisen", [
    {"sarj_kw": {"YOK": 500}}, {"sarj_kw": {"KADIKOY": 750}},
    {"batarya_kwh": {"orta": 5000}}, {"batarya_kwh": {}},
])
def test_gecersiz_karar_reddedilir(degisen):
    with pytest.raises(HTTPException) as e:
        panel.simule(referans_karari(Secim(ag="HALIC"), **degisen))
    assert e.value.status_code == 422


def test_coz_halic_ve_es_zamanli_istek():
    s = Secim(ag="HALIC")
    en_iyi = panel.coz(CozumIstegi(secim=s))                     # yalnizca hafta ici: kayitli ortak karardan pahali olamaz
    assert en_iyi["Z_tl"] <= panel.simule(referans_karari(s))["Z_tl"] * (1 + 1e-6)
    g = panel.coz(CozumIstegi(secim=s, en_fazla_unite=1))
    assert len(g["sarj_kw"]) == 1
    # Cozum oldugu gibi simulasyona geri verilebilir ve ayni maliyeti verir.
    assert panel.simule(Karar(secim=s, sarj_kw=g["sarj_kw"], batarya_kwh=g["batarya_kwh"]))["Z_tl"] == pytest.approx(g["Z_tl"])
    with panel._cozucu:
        with pytest.raises(HTTPException) as e:
            panel.coz(CozumIstegi(secim=s))
    assert e.value.status_code == 409


def test_referans_yalnizca_kayitli_kosullarda():
    assert panel.ag_bilgisi(Secim(gun="pazar"))["referans"] == panel.ag_bilgisi(Secim())["referans"] is not None
    assert panel.ag_bilgisi(Secim(girdi={"baglanti_dk": 0}))["referans"] is None
    assert panel.ag_bilgisi(Secim(ag="HALIC", kimya="NMC"))["referans"] is None
    assert panel.ag_bilgisi(Secim(kimya="NMC", maliyet="M+"))["referans"] is not None


def test_iskele_adlari_turkce():
    ad = {i["id"]: i["ad"] for i in panel.ag_bilgisi(Secim())["iskeleler"]}
    assert (ad["KADIKOY"], ad["BESIKTAS"], ad["ISTINYE"]) == ("Kadıköy", "Beşiktaş", "İstinye")


def test_sonuclar_okunur():
    r = panel.sonuclar()
    assert len(r["ga"]) == 120 and r["odunlesim"]
    # Kayitli Re, panelin ayni karar icin gosterdigi Re ile ayni olmali.
    for n in r["odunlesim"]:
        g = panel.simule(Karar(secim=Secim(), sarj_kw=n["sarj"], batarya_kwh=n["batarya_kwh"]))
        assert g["yillik"]["Re_pct"] == pytest.approx(n["Re_pct"], abs=0.01) and g["yillik"]["Z_tl"] == pytest.approx(n["Z_tl"], rel=1e-5)


def test_re_eksik_enerjinin_dagilimina_bagli_degil():
    inst = panel._ornek(Secim(ag="HALIC"))
    milp = solve_milp(inst, max_chargers=0)
    sim = simulate(inst, milp["chargers"], milp["battery_kwh"], "ihtiyac")
    maks = simulate(inst, milp["chargers"], milp["battery_kwh"], "maks")
    assert milp["objective"] == pytest.approx(sim["objective"])
    beklenen = 100 * np.mean([u <= 1e-3 for v in inst.vessels for t, u in zip(v.trips, sim["trajectories"][v.vessel_id]["u"]) if not t.trip_id.startswith("BOS")])
    assert beklenen < 100
    assert [electric_share(inst, s) for s in (milp, sim, maks)] == pytest.approx([beklenen] * 3)


def test_yillik_senaryolar_modelle_tutarli():
    """Panelin maliyet kalemleri ve gun oranlari, ayni karar yeniden simule edilince cikan degerlerdir."""
    y = panel.sonuclar()["yillik"]
    assert len(y) == 32 and {s["en_fazla_unite"] for s in y} == {None, 8}
    for s in (s for s in y if s["kod"] in ("E-LFP-H10-M0", "H-NMC-H20-M+")):
        sc = Secim(**s["secim"]).senaryo
        inst = ag.yillik_ornek(panel._veri(), scenario=sc)
        sol = simulate(inst, {i: inst.secenek(kw) for i, kw in s["sarj_kw"].items()}, s["batarya_kwh"], "ihtiyac")
        g = panel._gosterge(inst, sol)
        assert (sc.code, len(g["sarj_kw"])) == (s["kod"], s["unite"])
        assert g["Z_tl"] == pytest.approx(s["Z_tl"], rel=1e-4) and g["Re_pct"] == pytest.approx(s["Re_pct"], abs=0.01)
        for k in ("sarj", "batarya"):
            assert g["kalemler_tl"][k] == pytest.approx(s["kalemler_tl"][k])
        eksik = eksik_kwh(sol)
        eksik = sum(v.pay * eksik[v.vessel_id] for v in inst.vessels) * inst.days * inst.unmet_cost
        assert eksik == pytest.approx(s["kalemler_tl"]["karsilanamayan"], rel=1e-3) and s["kalemler_tl"]["elektrik"] > 0
        assert panel.simule(Karar(secim=Secim(**s["secim"], gun="pazar"), sarj_kw=s["sarj_kw"], batarya_kwh=s["batarya_kwh"]))["Re_pct"] == pytest.approx(s["Re_gun_pct"]["pazar"], abs=0.01)
