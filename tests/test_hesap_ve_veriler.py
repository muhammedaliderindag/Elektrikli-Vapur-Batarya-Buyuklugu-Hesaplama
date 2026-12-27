"""Batarya hesabi, degistirilebilir girdiler, tam deneme ve veri katalogu."""
import csv
import gzip
import json
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vapur_opt import ag, batarya, panel, veri_katalogu
from vapur_opt.ag import Girdi
from vapur_opt.check import tum_secenekler
from vapur_opt.instance import toy_instance
from vapur_opt.milp import solve_milp
from vapur_opt.panel import Karar, Secim
from vapur_opt.senaryo import all_scenarios


def halic(batarya_kwh=1000, **girdi) -> Karar:
    return Karar(secim=Secim(ag="HALIC", girdi=girdi), sarj_kw={"USKUDAR": 500}, batarya_kwh={"orta": batarya_kwh})


@pytest.fixture(scope="module")
def tum_ag():
    return ag.build_instance(ag.load(), name="TUM_AG")


def test_yeniden_hesaplanan_enerji_kayitli_dosyayla_ayni(tum_ag):
    # us = 3.0000001 dosyadan okumayi atlatir; kalan fark yalnizca dosyadaki yuvarlamadir.
    yeni = ag.build_instance(ag.load(), name="TUM_AG", girdi=Girdi(us=3.0000001))
    for a, b in zip(tum_ag.vessels, yeni.vessels):
        assert [t.trip_id for t in a.trips] == [t.trip_id for t in b.trips]
        assert [t.energy_kwh for t in a.trips] == pytest.approx([t.energy_kwh for t in b.trips], abs=0.02)


@pytest.mark.parametrize("sarj", [{}, {"KADIKOY": 1, "USKUDAR": 2}])
def test_gereken_kapasite_en_kucuk_yeterli_degerdir(tum_ag, sarj):
    for v in tum_ag.vessels[::9]:
        b = batarya.gereken_kwh(tum_ag, sarj, v)
        eksik = lambda kwh: sum((t := batarya._tek_gemi(tum_ag, sarj, v, kwh))["u"]) + t["gece_u"]
        assert eksik(b) <= 1e-6 < eksik(b - 2 * batarya.HASSASIYET_KWH)


def test_hesap_adimlari_ve_duzey_tablosu_simulasyonla_ayni():
    h = panel.hesap(halic())
    alt, ust = h["soc"]
    s = h["siniflar"]["orta"]
    assert (s["harcanan_kwh"] - s["sarj_kwh"]) / (ust - alt) == pytest.approx(s["gereken_kwh"], abs=0.2)
    b = s["ornek_bacak"]
    assert (b["mekanik_kwh"] / b["verim"] + b["otel_kwh"]) * (1 + b["hava_payi"]) == pytest.approx(b["enerji_kwh"], abs=0.02)
    v = next(v for v in panel._ornek(Secim(ag="HALIC")).vessels if v.vessel_id == s["gemi"])
    t = v.trips[b["sira"]]
    assert b["enerji_kwh"] == t.energy_kwh
    if t.wait_h > 0:       # bekleme = sarj suresi + 1 dk baglanti
        assert b["iskele_kwh"] == pytest.approx(b["otel_kw"] * (t.wait_h + 1 / 60), abs=0.02)
    assert len(s["duzeyler"]) > 3
    for d in s["duzeyler"]:
        g = panel.simule(halic(d["kwh"]))
        assert g["Z_tl"] == pytest.approx(d["Z_tl"]) and g["karsilanamayan_kwh_gun"] == pytest.approx(d["eksik_kwh_gun"], abs=0.1)


def test_girdi_butun_hesaplara_uygulanir():
    temel = panel.simule(halic())
    assert panel.simule(halic(batarya_maliyet=2))["kalemler_tl"]["batarya"] == pytest.approx(2 * temel["kalemler_tl"]["batarya"])
    assert panel.hesap(halic(guc=1.2))["siniflar"]["orta"]["gereken_kwh"] > panel.hesap(halic())["siniflar"]["orta"]["gereken_kwh"]
    assert panel.ag_bilgisi(Secim())["referans"] is not None
    assert panel.ag_bilgisi(Secim(girdi={"guc": 1.2}))["referans"] is None


@pytest.mark.parametrize("girdi", [{"guc": 9}, {"us": 1}, {"donus_dk": 0}, {"ceza_tl": -1}, {"guc": "x"}])
def test_gecersiz_girdi_reddedilir(girdi):
    with pytest.raises(ValidationError):       # FastAPI bunu 422 olarak dondurur
        Secim.model_validate({"girdi": girdi})


def test_milp_butun_seceneklerin_en_iyisini_bulur():
    inst = toy_instance(3)
    m, d = solve_milp(inst, max_chargers=2, mip_gap=0.0), tum_secenekler(inst, 2)
    assert m["objective"] == pytest.approx(d["objective"], rel=1e-6)


def _satir(yol: Path) -> int:
    with (gzip.open if yol.suffix == ".gz" else open)(yol, "rt", encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1


@pytest.mark.parametrize("kimlik, dosya", [
    ("iskeleler", "iskeleler.csv"), ("seferler", "seferler.csv"), ("enerji", "sefer_enerji.csv"), ("zincir", "sefer_zinciri.csv"),
    ("bos", "bos_seyirler.csv"), ("ais", "ais_kayit_sentetik.csv.gz"), ("ais-sinama", "ais_dogrulama_sentetik.csv")])
def test_veri_seti_kaynak_dosyayla_ayni_sayida_satir(kimlik, dosya):
    assert panel.veri(kimlik)["toplam"] == _satir(ag.DATA / dosya)


def test_her_veri_seti_etiketli_ve_dolu():
    setler = panel.veriler()
    assert {s["id"] for s in setler} == set(veri_katalogu.SETLER)
    for s in setler:
        assert s["satir"] > 0 and s["durum"] in ("gercek", "sentetik", "karma", "hesap")
        v = panel.veri(s["id"])
        assert v["aciklama"] and v["kaynak"] and len(v["satirlar"][0]) == len(v["sutunlar"])
    assert next(s for s in setler if s["id"] == "gemiler")["durum"] == "sentetik"


def test_veri_arama_siralama_sayfalama():
    assert panel.veri("seferler", ara="BEŞİKTAŞ")["toplam"] == panel.veri("seferler", ara="besiktas")["toplam"] > 0
    sayfalar = [panel.veri("seferler", sirala="distance_nm", azalan=True, sayfa=n) for n in (0, 1)]
    i = [s["ad"] for s in sayfalar[0]["sutunlar"]].index("distance_nm")
    nm = [r[i] for s in sayfalar for r in s["satirlar"]]
    assert len(nm) == 200 and nm == sorted(nm, reverse=True)
    assert panel.veri("seferler", ara="yokboyleyer")["satirlar"] == []


@pytest.mark.parametrize("istek, kod", [
    (lambda: panel.veri("yok"), 404), (lambda: panel.veri_csv("../../README.md"), 404), (lambda: panel.veri("gemiler", sirala="yok"), 422)])
def test_veri_istegi_yalnizca_katalogu_okur(istek, kod):
    with pytest.raises(HTTPException) as e:
        istek()
    assert e.value.status_code == kod


def test_csv_turkce_excel_bicimi():
    satirlar = panel.veri_csv("gemiler").body.decode("utf-8-sig").splitlines()
    assert satirlar[0].startswith("Gemi;Sınıf;Yolcu") and len(satirlar) == 1 + 69
    assert "," in satirlar[1].split(";")[8]    # ondalik virgul


def test_kayitli_dogrulama_ve_duyarlilik_panelle_tutarli():
    s = panel.sonuclar()
    assert all(abs(e["fark_pct"]) < 1e-3 and e["kisit_ok"] for e in s["dogrulama"]["en_iyilik"])
    temel, kayit = s["duyarlilik"][0], json.loads((panel.CIKTI / "ozet.json").read_text(encoding="utf-8"))["aglar"]["TUM_AG"]["milp"]
    assert temel["Z_tl"] == pytest.approx(kayit["Z_tl"], rel=1e-4 + max(float(temel["kanit_farki_pct"]), kayit["kanit_farki_pct"]) / 100)      # iki ayri cozum
    assert s["dogrulama"]["kisit_denetimi"]["gecen"] == s["dogrulama"]["kisit_denetimi"]["cozum"] > 0
    for r in s["duyarlilik"]:
        girdi = json.loads(r["girdi"])
        if set(girdi) <= set(Girdi.__dataclass_fields__):       # digerleri panelde girilemez; onlari dogrulama.py yeniden hesaplar
            g = panel.simule(Karar(secim=Secim(girdi=girdi), sarj_kw=r["sarj_kw"], batarya_kwh=r["batarya_kwh"]))
            assert g["yillik"]["Z_tl"] == pytest.approx(r["Z_tl"], rel=1e-5), r["durum"]


def test_kayitli_gun_tipleri_panelle_tutarli():
    s = panel.sonuclar()
    k = panel._referans(Secim())
    for g in s["dogrulama"]["gun_tipleri"]["gunler"]:
        p = panel.simule(Karar(secim=Secim(gun=g["gun"]), sarj_kw=k["sarj_kw"], batarya_kwh=k["batarya_kwh"]))
        assert (p["Re_pct"], p["co2"]["reduction_t"]) == pytest.approx((g["Re_pct"], g["azaltim_t_365_gun"]))


def test_kayitli_hafta_sonu_kararlari_panelle_tutarli():
    d = json.loads((panel.CIKTI / "hafta_sonu.json").read_text(encoding="utf-8"))
    for ad in ("hafta_ici_karari", "ortak_karar", "yuzde20_unite"):
        for gun, g in d[ad]["gunler"].items():
            p = panel.simule(Karar(secim=Secim(gun=gun), sarj_kw=d[ad]["sarj_kw"], batarya_kwh=d[ad]["batarya_kwh"]))
            assert p["Re_pct"] == pytest.approx(g["Re_pct"]) and p["dogrulama"]["ok"]
    assert d["ortak_karar"]["Z_tl"] <= min(d["yuzde20_unite"]["Z_tl"], d["hafta_ici_karari"]["Z_tl"])


def test_kayitli_yillik_senaryolar_tam_ve_hipotezle_tutarli():
    r = panel._csv("senaryolar_yillik.csv")
    ortak = json.loads((panel.CIKTI / "hafta_sonu.json").read_text(encoding="utf-8"))
    kod = {s.code for s in all_scenarios()}
    egri = json.loads((panel.CIKTI / "ozet.json").read_text(encoding="utf-8"))["odunlesim"]
    kanit = {"": egri[-1]["kanit_farki_pct"], "8": next(c["kanit_farki_pct"] for c in egri if c["en_fazla_unite"] == 8)}
    for sinir, ad in (("", "ortak_karar"), ("8", "yuzde20_unite")):
        g = {x["scenario_id"]: x for x in r if x["en_fazla_unite"] == sinir}
        assert set(g) == kod and all(x["verified"] == "True" for x in g.values())
        assert float(g["E-LFP-H10-M0"]["cost_tl"]) == pytest.approx(ortak[ad]["Z_tl"], rel=1e-4 + max(float(g["E-LFP-H10-M0"]["kanit_farki_pct"]), kanit[sinir]) / 100)      # ayni problem iki kez cozuldu: fark en cok kanit farki kadar
    assert len(r) == 32
