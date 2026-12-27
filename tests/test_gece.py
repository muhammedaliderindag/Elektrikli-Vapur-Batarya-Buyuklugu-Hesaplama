"""Gece sarjinin yeri ve gucu (kisit 9), kullanima bagli batarya omru."""
import copy
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vapur_opt import ag, cozum, iskele, metrics, senaryo
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.instance import gunluk_kullanim
from vapur_opt.milp import gece_yerleri, solve_milp
from vapur_opt.simulate import simulate

ESKI = replace(ag.Girdi(), gece_yeri=False, batarya_omru=False)
# 8 uniteli eski karar; gece gucu bu yerlesimde yetmez (Bostanci 500 kW)
DAR = {"ANADOLUKAVAGI": 1000, "BOSTANCI": 500, "EMINONU": 2000, "KABATAS": 2000, "KADIKOY": 2000, "MALTEPE": 2000, "SARIYER": 2000, "USKUDAR": 2000}
BAT = {"buyuk": 2000, "orta": 1250, "kucuk": 750}


@pytest.fixture(scope="module")
def d():
    return ag.load()


@pytest.fixture(scope="module")
def yil(d):
    return ag.yillik_ornek(d)


@pytest.fixture(scope="module")
def dar(yil):
    return simulate(yil, {i: yil.secenek(kw) for i, kw in DAR.items()}, BAT, "ihtiyac")


def test_eski_model_kapali_alanlarla_ayni_sonucu_verir(d):
    """Ikinci duzeltmeden onceki temel karar ve maliyeti (776,7 milyon TL)."""
    sarj = {"ANADOLUKAVAGI": 1000, "ASIYAN": 500, "BESIKTAS": 1000, "BEYKOZ": 2000, "BOSTANCI": 1000, "BUYUKADA": 2000, "CENGELKOY": 500, "EMINONU": 2000, "EYUPSULTAN": 500,
            "HEYBELIADA": 500, "ISTINYE": 500, "KABATAS": 1000, "KADIKOY": 1000, "KINALIADA": 500, "MALTEPE": 1000, "RUMELIKAVAGI": 2000, "SARIYER": 2000, "USKUDAR": 1000}
    inst = ag.yillik_ornek(d, girdi=ESKI)
    assert inst.gece == [] and inst.gunluk_kwh is None
    s = simulate(inst, {i: inst.secenek(kw) for i, kw in sarj.items()}, BAT, "ihtiyac")
    assert s["objective"] == pytest.approx(776_746_227, abs=1) and verify(inst, s)["ok"]


def test_gemi_en_az_yol_uzatan_uniteli_iskelede_geceler(d, yil, dar):
    P = {r.pier_id: r._asdict() for r in d["iskeleler"].itertuples()}
    nm = lambda a, b: 0.0 if a == b else iskele.distance_nm(P[a], P[b])
    legs, gemi = yil.notes["legs"], {v.vessel_id: v for v in yil.vessels}
    for g in yil.gece:
        assert set(g.sabah) == set(g.sabah.values())      # her zincir sabah tam bir gemi bulur
        for a, b in g.sabah.items():
            assert gemi[a].vessel_class == gemi[b].vessel_class
            z, bas = gemi[a].trips[-1].wait_pier, legs[gemi[b].trips[0].trip_id]["dep_pier_id"]
            yol = {i: nm(z, i) + nm(i, bas) for i in DAR}
            i = dar["gece"][a]["iskele"]
            assert i in DAR and yol[i] == pytest.approx(min(yol.values()))
    tasinan = [sum(gemi[a].trips[-1].wait_pier != legs[gemi[b].trips[0].trip_id]["dep_pier_id"] for a, b in g.sabah.items()) for g in yil.gece]
    kendi = [sum(gemi[a].trips[-1].wait_pier != legs[gemi[a].trips[0].trip_id]["dep_pier_id"] for a in g.sabah) for g in yil.gece]
    assert all(t < k for t, k in zip(tasinan, kendi)) and tasinan[0] == 8 and kendi[0] == 51


def test_gece_gucu_asilmaz_ve_denetim_bozulani_yakalar(yil, dar):
    v = verify(yil, dar)
    assert v["ok"], v["errors"]
    yuk = {}
    for a, n in dar["gece"].items():
        yuk[a.split(":")[0], n["iskele"]] = yuk.get((a.split(":")[0], n["iskele"]), 0) + n["q"]
    sinir = {i: yil.eta_c * senaryo.GECE_SAAT * kw for i, kw in DAR.items()}
    assert max(x / sinir[i] for (_, i), x in yuk.items()) == pytest.approx(1, abs=1e-3)      # kisit baglayici
    a = next(a for a, n in dar["gece"].items() if n["iskele"] == "BOSTANCI" and n["q"] > 0)
    for alan, deger, hata in (("q", dar["gece"][a]["q"] + 500, "gece enerjisi"), ("iskele", "SARIYER", "gece yeri"), ("q", 0.0, "sabah dolulugu")):
        bozuk = copy.deepcopy(dar)
        bozuk["gece"][a][alan] = deger
        assert any(hata in e for e in verify(yil, bozuk)["errors"]), hata


def test_unite_yoksa_gece_sarji_da_yok(yil):
    s = simulate(yil, {}, BAT, "ihtiyac")
    assert verify(yil, s)["ok"] and all(n["iskele"] is None and n["q"] == 0 for n in s["gece"].values()) and metrics.electric_share(yil, s) == 0


def test_hizli_hesap_kesin_hesaba_yakin(d):
    yil, rng = ag.yillik_ornek(d, ag.ALT_AGLAR["ADALAR"], girdi=ag.Girdi(gece_saat=3.0)), np.random.default_rng(3)
    dar_gece = 0
    for _ in range(12):
        sarj = {i: int(rng.integers(len(yil.charger_kw))) for i in yil.piers if rng.random() < 0.3}
        bat = {k: float(rng.choice(yil.levels_for(k)[2:])) for k in yil.classes}
        lp = solve_milp(yil, sabit=(sarj, bat))["objective"]
        kesin, hizli = (simulate(yil, sarj, bat, "ihtiyac", hizli=h)["objective"] for h in (False, True))
        assert kesin == pytest.approx(lp, rel=1e-6)
        assert hizli == pytest.approx(kesin, rel=2e-2)
        dar_gece += abs(hizli - kesin) > 1
        assert simulate(yil, sarj, bat, "maks")["objective"] == pytest.approx(kesin, rel=1e-6)      # enerji dengesi: kural maliyeti degistirmez
    assert dar_gece      # en az bir yerlesimde gece gucu yetmemis olmali, yoksa sinama bos


@pytest.mark.parametrize("ag_adi, saat", [("HALIC", 8.0), ("MERKEZ", 1.0)])
def test_gece_modelli_milp_butun_seceneklerin_en_iyisi(d, ag_adi, saat):
    inst = ag.yillik_ornek(d, ag.ALT_AGLAR[ag_adi], girdi=ag.Girdi(gece_saat=saat))
    m, t = cozum.coz(inst, max_chargers=2), tum_secenekler(inst, 2)
    assert verify(inst, m)["ok"] and m["objective"] == pytest.approx(t["objective"], rel=1e-4)
    assert m["gevsek_alt_sinir"] <= t["objective"] * (1 + 1e-6) and m["alt_sinir"] <= t["objective"] * (1 + 1e-6)


def test_sure_yetmezse_sifir_maliyet_degil_baslangic_karari_doner(yil):
    assert solve_milp(yil, time_limit_s=1, max_chargers=8)["objective"] is None
    s = cozum.coz(yil, 3, 8, ({i: yil.secenek(kw) for i, kw in DAR.items()}, BAT))
    assert verify(yil, s)["ok"] and s["status"] == "Feasible" and 0 <= s["alt_sinir"] < s["objective"]


def test_batarya_omru_kullanimla_kisalir_ve_on_yili_gecmez(yil):
    k = "buyuk"
    omur = [yil.batarya_omru(k, b) for b in (250, 1000, 2000, 3000, 50_000)]
    assert omur == sorted(omur) and omur[0] < 5 and omur[-1] == senaryo.BATARYA_OMUR
    assert senaryo.yaslanma_yili(20, yil.gunluk_kwh[k] / 1000) == pytest.approx(yil.batarya_omru(k, 1000))
    sabit = replace(yil, gunluk_kwh=None)
    assert sabit.batarya_tl(k, 2000) == pytest.approx(yil.battery_cost_per_kwh * yil.filo[k] * 2000) and sabit.batarya_tl(k, 2000) < yil.batarya_tl(k, 2000)
    maliyet = [yil.batarya_tl(k, b) for b in yil.levels_for(k)]
    assert maliyet == sorted(maliyet)      # buyuk batarya, uzayan omre ragmen daha ucuza gelmez
    assert yil.gunluk_kwh == pytest.approx(gunluk_kullanim(yil))
