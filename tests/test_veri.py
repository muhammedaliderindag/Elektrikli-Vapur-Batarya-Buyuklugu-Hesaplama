"""Tarife yapilandirma, iskele, zincir ve sentetik enerji testleri (kayitli PDF hucreleriyle)."""
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vapur_opt import ag, iskele, sentetik, tarife, zincir
from vapur_opt import tarife_tanim as TT
from vapur_opt.check import verify
from vapur_opt.milp import solve_milp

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
    assert 150 < e["energy_kwh"] < 400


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
    from vapur_opt.simulate import simulate
    sol = simulate(inst, {}, {"orta": 5000.0})
    assert not verify(inst, sol)["ok"]
