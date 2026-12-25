"""Tarife yapilandirma, iskele, zincir ve sentetik enerji testleri (kayitli PDF hucreleriyle)."""
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vapur_opt import ag, energy, iskele, metrics, senaryo, sentetik, tarife, zincir
from vapur_opt import tarife_tanim as TT
from vapur_opt.check import tum_secenekler, verify
from vapur_opt.ga import run_ga
from vapur_opt.instance import toy_instance
from vapur_opt.milp import solve_milp
from vapur_opt.simulate import simulate

CELLS = ROOT / "data" / "ara" / "tarife_hucreleri.json"
KML = ROOT / "data" / "ham" / "sehir_hatlari_iskeleleri.kml"


@pytest.fixture(scope="module")
def parsed():
    return tarife.tablolari_coz(tarife.hucreleri_oku(CELLS))


def test_saat_okuma():
    assert tarife.parse_time("07:10") == (430, "", False)
    assert tarife.parse_time("06:30**") == (390, "**", False)
    assert tarife.parse_time("(08:15)") == (495, "", True)
    assert tarife.parse_time("00:30")[0] == 24 * 60 + 30          # onceki hizmet gunune yazilir
    assert tarife.parse_time("18.10")[0] == 18 * 60 + 10
    assert tarife.parse_time("-") is None


def test_dipnot_gun_kurallari():
    assert tarife._days_for({"*"}, TT.HER_GUN, {"*": TT.CTS_PZR_YOK}) == ("hafta_ici",)
    assert tarife._days_for({"**"}, TT.HER_GUN, {"**": TT.SADECE_PZR}) == ("pazar",)
    assert tarife._days_for(set(), TT.HER_GUN, {"*": TT.PZR_YOK}) == TT.HER_GUN


def test_tarife_kapsami_ve_uyari_yok(parsed):
    runs, rep = parsed
    assert rep.cells_used / rep.cells_total >= 0.95          # oneri hedef 1
    assert not rep.warnings


def test_kadikoy_kabatas_hafta_ici_sefer_sayisi(parsed):
    runs, _ = parsed
    hi = [r for r in runs if r.line_id == "H05" and "hafta_ici" in r.days]
    c = Counter(r.stops[0].pier for r in hi)
    assert c == {"KADIKOY": 28, "KABATAS": 28}                  # s.7: 07:10-20:40 her 30 dk


def test_kabatas_adalar_ilk_sefer(parsed):
    runs, _ = parsed
    r = next(r for r in runs if r.line_id == "H09" and r.stops[0].pier == "KABATAS")
    assert [s.pier for s in r.stops] == ["KABATAS", "KADIKOY", "KINALIADA", "BURGAZADA", "HEYBELIADA",
                                         "BUYUKADA", "BOSTANCI"]
    assert tarife.fmt(r.stops[-1].minute) == "09:05"


def test_bacaklar_zaman_tutarli(parsed):
    runs, _ = parsed
    legs = tarife.bacaklara_ayir(runs, lambda l, a, b: (10, "sentetik"))
    assert all(lg["arr_min"] > lg["dep_min"] for lg in legs)
    by_run = {}
    for lg in legs:
        by_run.setdefault(lg["run_id"], []).append(lg)
    for lst in by_run.values():
        lst.sort(key=lambda x: x["leg_seq"])
        for a, b in zip(lst, lst[1:]):
            assert a["arr_pier_id"] == b["dep_pier_id"] and a["arr_min"] <= b["dep_min"]


def test_iskeleler_ve_mesafe():
    piers = {p["pier_id"]: p for p in iskele.piers_from_kml(KML)}
    assert "KADIKOY" in piers and piers["EMINONU"]["n_berths"] == 4
    assert not any("ARABALI" in p for p in piers)
    d = iskele.distance_nm(piers["KADIKOY"], piers["KARAKOY"])
    assert 2.5 < d < 3.6                                         # ~3 deniz mili
    used = {c[-2] for t in TT.TABLOLAR for g in t.get("gruplar", []) for c in g}
    assert used <= set(piers)


def test_hiz_profili_mesafeyi_karsilar():
    cls = sentetik.SINIFLAR["buyuk"]
    v, capped = sentetik.speed_profile(3.0, 20, cls)
    assert not capped
    assert v.sum() * sentetik.DT_S / 3600 == pytest.approx(3.0, rel=0.02)
    e = sentetik.leg_energy(3.0, 20, cls)
    assert e["delay_min"] == 0
    # 9 knotta sabit hizla seyrin enerjisinden biraz fazla: hizlanma ve manevra payi
    sabit = (energy.propulsion_power_kw(9, cls.p_ref_kw, cls.v_ref_kn) / senaryo.DRIVETRAIN_EFF + cls.hotel_kw) / 3
    assert sabit < e["energy_kwh"] < 1.8 * sabit


def test_yetisemeyen_bacak_mesafeyi_en_yuksek_hizla_tamamlar():
    """1 deniz mili 3 dakikada alinamaz: enerji eksik sayilmaz, gecikme yazilir."""
    cls = sentetik.SINIFLAR["buyuk"]
    v, capped = sentetik.speed_profile(1.0, 3, cls)
    e = sentetik.leg_energy(1.0, 3, cls)
    assert capped and v.max() == pytest.approx(cls.v_max_kn) and v.sum() * sentetik.DT_S / 3600 == pytest.approx(1.0, abs=cls.v_max_kn * sentetik.DT_S / 3600)      # en cok bir adim
    assert e["delay_min"] == pytest.approx(len(v) * sentetik.DT_S / 60 - 3, abs=0.2) and e["delay_min"] > 1


def test_sinif_gucu_yayimlanan_makine_gucunun_yuzde_85i():
    for k, kn, kw in (("buyuk", 14, 1103), ("orta", 13, 736)):
        c = sentetik.SINIFLAR[k]
        assert energy.propulsion_power_kw(kn, c.p_ref_kw, c.v_ref_kn) == pytest.approx(0.85 * kw, rel=0.01)


def test_mesafe_ibb_hat_cizgisinden_ve_kus_ucusundan_kisa_degil():
    piers = {p["pier_id"]: p for p in iskele.piers_from_kml(KML)}
    d = pd.read_csv(ag.DATA / "hat_mesafeleri.csv")
    sef = ag.load()["seferler"]
    cift = {tuple(sorted(c)) for c in zip(sef.dep_pier_id, sef.arr_pier_id)}
    assert cift <= {tuple(sorted(c)) for c in zip(d.a, d.b)}                     # tarifedeki her cift hatta bulundu
    for r in d.itertuples():
        assert r.nm >= 0.999 * iskele.haversine_m(piers[r.a]["lat"], piers[r.a]["lon"], piers[r.b]["lat"], piers[r.b]["lon"]) / 1852


def test_ayri_basilmis_parantez_ve_gece_seferi(parsed):
    """Rapor 2'deki uc okuma hatasi: H04 gece yarisindan sonra ve donusleri var, H13/H28'de ayri basilmis parantezler."""
    runs, _ = parsed
    h04 = [r for r in runs if r.line_id == "H04"]
    assert any(r.stops[-1].minute > 28 * 60 for r in h04)                        # 04:55 ertesi gune yazilir
    s = ag.load()["seferler"].query("line_id == 'H04' and day_type == 'pazar'")
    assert (s.dep_pier_id == "BESIKTAS").sum() == (s.arr_pier_id == "BESIKTAS").sum() == len(h04)      # her gidisin donusu var
    for r in runs:
        dk = [s.minute for s in r.stops if s.minute is not None]
        assert dk == sorted(dk), r.run_id


def test_zincir_her_seferi_bir_kez_kapsar():
    d = ag.load()
    sef = d["seferler"]
    hi = sef[(sef.day_type == "hafta_ici") & sef.line_id.isin(ag.ALT_AGLAR["HALIC"])]
    P = {p["pier_id"]: p for p in iskele.piers_from_kml(KML)}
    rows, dh = zincir.build_chains(hi.to_dict("records"), dict(zip(hi.line_id, hi.vessel_class)),
                                   lambda a, b: iskele.distance_nm(P[a], P[b]), lambda c, a, b: 10)
    tids = [r["trip_id"] for r in rows if not r["trip_id"].startswith("BOS")]
    assert sorted(tids) == sorted(hi.trip_id)
    assert all(r["wait_min"] >= 0 for r in rows)


def test_halic_alt_agi_milp_dogrulanir():
    inst = ag.build_instance(ag.load(), ag.ALT_AGLAR["HALIC"])
    sol = solve_milp(inst, time_limit_s=120)
    assert sol["status"] == "Optimal"
    assert verify(inst, sol)["ok"]


def test_batarya_ust_siniri_uygulanir():
    inst = ag.build_instance(ag.load(), ag.ALT_AGLAR["HALIC"])
    assert max(inst.levels_for("orta")) == inst.battery_max_kwh["orta"]
    sol = simulate(inst, {}, {"orta": 5000.0})
    assert not verify(inst, sol)["ok"]


@pytest.mark.parametrize("gun", ["hafta_ici", "cumartesi", "pazar"])
def test_kayitli_zincir_modelin_zinciriyle_ayni(gun):
    z = pd.read_csv(ag.DATA / "sefer_zinciri.csv").query("day_type == @gun")
    kayitli = {v: [(t.split("-", 1)[1] if "BOS" in t else t, w) for t, w in zip(g.trip_id, g.wait_min)] for v, g in z.groupby("vessel_id")}
    model = {v.vessel_id: [(t.trip_id, round(60 * t.wait_h)) for t in v.trips] for v in ag.build_instance(ag.load(), day=gun, girdi=ag.Girdi(baglanti_dk=0)).vessels}
    assert kayitli == model


def test_ga_varsayilan_kurali_ihtiyac():
    assert run_ga(toy_instance(), seed=1, pop_size=4, generations=1)["method"] == "GA-ihtiyac"


def test_gun_paylari_bolununce_sonuc_degismez():
    """Ayni gun iki gun tipine bolunurse (%70 + %30) karar ve maliyet tek gunluk modelle ayni kalir."""
    inst = toy_instance(3)
    bol = replace(inst, filo={k: inst.n_k(k) for k in inst.classes},
                  vessels=[replace(v, vessel_id=f"{g}:{v.vessel_id}", pay=p) for g, p in (("a", 0.7), ("b", 0.3)) for v in inst.vessels])
    for gece in (False, True):
        a, b = (solve_milp(replace(i, gece_sarji=gece), mip_gap=0.0) for i in (inst, bol))
        assert b["objective"] == pytest.approx(a["objective"]) and verify(replace(bol, gece_sarji=gece), b)["ok"]


def test_yillik_ornek_butun_gunleri_ve_en_iyi_karari_icerir():
    d, hat = ag.load(), ag.ALT_AGLAR["HALIC"]
    gun = {g: ag.build_instance(d, hat, g) for g in senaryo.GUN_SAYISI}
    yil = ag.yillik_ornek(d, hat)
    assert yil.n_trips == sum(i.n_trips for i in gun.values()) == len({t.trip_id for v in yil.vessels for t in v.trips})
    assert yil.filo == {"orta": max(i.n_k("orta") for i in gun.values())} and sum(senaryo.GUN_SAYISI.values()) == senaryo.DAYS
    m, t = solve_milp(yil, max_chargers=2, mip_gap=0.0), tum_secenekler(yil, 2)
    assert verify(yil, m)["ok"] and m["objective"] == pytest.approx(t["objective"])
    s = {g: simulate(i, m["chargers"], m["battery_kwh"], "ihtiyac") for g, i in gun.items()}      # ayni karar, gunler ayri ayri
    azaltim = sum(senaryo.GUN_SAYISI[g] / 365 * metrics.co2_t_per_year(gun[g], s[g])["reduction_t"] for g in gun)
    assert metrics.co2_t_per_year(yil, m)["reduction_t"] == pytest.approx(azaltim)
    with pytest.raises(ValueError):
        ag.yillik_ornek(d, hat, girdi=ag.Girdi(paylasim=True))
