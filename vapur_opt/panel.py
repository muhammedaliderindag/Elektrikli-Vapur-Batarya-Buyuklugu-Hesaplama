"""Kontrol paneli: modelin web arayuzu (docker compose up -d --build, http://localhost:8000).

Panel yeni bir hesap yontemi icermez; simulate, solve_milp, metrics, batarya, dayaniklilik ve verify'i cagirir.
"""
from __future__ import annotations

import csv
import json
import threading
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ag, batarya, dayaniklilik, metrics, veri_katalogu
from .ag import GIRDI_SINIR, Girdi
from .check import verify
from .instance import Instance
from .milp import solve_milp
from .senaryo import BASE, GUN_SAYISI, Scenario
from .simulate import simulate

CIKTI = ag.ROOT / "cikti" / "tarife_sentetik"
WEB = Path(__file__).parent / "panel_web"
COZUM_SURE_SINIRI_S = 270      # tarayici 300 sn yanit gelmeyen istegi keser

app = FastAPI(title="vapur-opt paneli")
app.add_middleware(GZipMiddleware, minimum_size=2000)
_cozucu = threading.Lock()


class Secim(BaseModel):
    """Hangi problem ornegi: ag, gun tipi ve senaryo."""
    model_config = {"frozen": True}
    ag: Literal["TUM_AG", "HALIC", "ADALAR", "MERKEZ"] = "TUM_AG"
    gun: Literal["hafta_ici", "cumartesi", "pazar"] = "hafta_ici"
    sevk: Literal["E", "H"] = "E"
    kimya: Literal["LFP", "NMC"] = "LFP"
    hava: Literal[10, 20] = 10
    maliyet: Literal["M0", "M+", "M-"] = "M0"
    girdi: Girdi = Girdi()

    @property
    def senaryo(self) -> Scenario:
        return Scenario(self.sevk, self.kimya, self.hava, self.maliyet)


class Karar(BaseModel):
    secim: Secim
    sarj_kw: dict[str, int]          # iskele -> kW
    batarya_kwh: dict[str, float]    # sinif -> kWh
    adet: dict[str, int] = {}        # iskele -> unite sayisi (yazilmayan 1); 1'den cogu yalnizca girdi.paylasim ile
    kural: Literal["ihtiyac", "maks"] = "ihtiyac"


class CozumIstegi(BaseModel):
    secim: Secim
    en_fazla_unite: int | None = Field(None, ge=0)


@lru_cache(maxsize=1)
def _veri() -> dict:
    return ag.load()


@lru_cache(maxsize=32)
def _ornek(s: Secim) -> Instance:
    hatlar, sef = ag.ALT_AGLAR.get(s.ag), _veri()["seferler"]
    if hatlar:
        sef = sef[sef.line_id.isin(hatlar)]
    # karar uc gun tipinde ortaktir: o gun ugranmayan iskele de adaydir
    return replace(ag.build_instance(_veri(), hatlar, day=s.gun, scenario=s.senaryo, name=s.ag, girdi=s.girdi),
                   piers=sorted(set(sef.dep_pier_id) | set(sef.arr_pier_id)))


def _csv(ad: str) -> list[dict]:
    with open(CIKTI / ad, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _satir_karari(r: dict) -> dict:
    """sonuc_senaryo.csv satirindaki sarj ve batarya sutunlarini cozer."""
    ciftler = (p.split(":") for p in r["charging_piers"].split(";") if p)
    return {"sarj_kw": {i: int(kw.removesuffix("kW")) for i, kw in ciftler},
            "batarya_kwh": json.loads(r["battery_kwh_by_class"]), "Z_tl": float(r["cost_tl"])}


def _dayaniklilik_kaydi() -> dict | None:
    yol = CIKTI / "dayaniklilik.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None


def _referans(s: Secim) -> dict | None:
    """Bu ag ve senaryo icin uc gun tipi birlikte cozulmus kayitli karar (her gun tipinde ayni); yoksa None."""
    if s == Secim(girdi=Girdi(paylasim=True)) and (kayit := _dayaniklilik_kaydi()):
        return {a: kayit["paylasim"]["tasarim"][a] for a in ("sarj_kw", "adet", "batarya_kwh", "Z_tl")}
    if s.girdi != Girdi():
        return None
    if s.senaryo == BASE:
        return next((_satir_karari(r) for r in _csv("sonuc_senaryo.csv") if r["method"] == "MILP" and r["network"] == s.ag), None)
    if s.ag != "TUM_AG" or not (CIKTI / "senaryolar_yillik.csv").exists():
        return None
    return next((_satir_karari(r) for r in _csv("senaryolar_yillik.csv") if r["scenario_id"] == s.senaryo.code and not r["en_fazla_unite"]), None)


@lru_cache(maxsize=32)
def _yillik_ornek(s: Secim) -> Instance:
    return ag.yillik_ornek(_veri(), ag.ALT_AGLAR.get(s.ag), scenario=s.senaryo, name=s.ag, girdi=s.girdi)


def _yillik(k: Karar) -> dict | None:
    """Ayni kararin uc gun tipi birlikteyken verdigi sonuc; yalnizca bir gun tipinin gostergeleri kayitli Z ile karsilastirilamaz."""
    if k.secim.girdi.paylasim:
        return None
    inst = _yillik_ornek(k.secim.model_copy(update={"gun": "hafta_ici"}))
    if any(b not in inst.levels_for(s) for s, b in k.batarya_kwh.items()):
        return None
    s = simulate(inst, {i: inst.secenek(kw) for i, kw in k.sarj_kw.items()}, k.batarya_kwh, k.kural)
    return {"Z_tl": s["objective"], "Re_pct": metrics.electric_share(inst, s), "co2_t": metrics.co2_t_per_year(inst, s)["reduction_t"]}


def _gosterge(inst: Instance, sol: dict) -> dict:
    tr = sol["trajectories"].values()
    kontrol = verify(inst, sol)
    return {
        "Z_tl": sol["objective"],
        "kalemler_tl": {
            "sarj": sum(inst.charger_cost[j] for j in sol["chargers"].values()),
            "batarya": sum(inst.battery_cost_per_kwh * inst.n_k(k) * sol["battery_kwh"][k] for k in inst.classes),
            "elektrik": inst.days * inst.elec_price * sum(sum(t["q"]) for t in tr) / inst.eta_c,
            "karsilanamayan": inst.days * inst.unmet_cost * sum(sum(t["u"]) for t in tr),
        } | ({"gece": inst.days * inst.elec_price / inst.eta_c * sum(
            inst.soc_max * sol["battery_kwh"][v.vessel_class] - sol["trajectories"][v.vessel_id]["E"][-1] for v in inst.vessels)} if inst.gece_sarji else {}),
        "Re_pct": metrics.electric_share(inst, sol), "Ri_pct": metrics.charger_share(inst, sol),
        "karsilanamayan_kwh_gun": sum(sum(t["u"]) for t in tr),
        "co2": metrics.co2_t_per_year(inst, sol),
        "yapilamayan": metrics.yapilamayan_seferler(inst, sol),
        "dogrulama": {"ok": kontrol["ok"], "hatalar": kontrol["errors"][:5]},
        "sarj_kw": {i: int(inst.charger_kw[j]) for i, j in sol["chargers"].items()},
        "adet": {i: inst.charger_adet[j] for i, j in sol["chargers"].items() if inst.charger_adet[j] > 1} if inst.charger_adet else {},
        "batarya_kwh": sol["battery_kwh"],
        "yorunge": {v: {k: [round(x, 2) for x in xs] for k, xs in t.items()} for v, t in sol["trajectories"].items()},
    }


@app.post("/api/ag")
def ag_bilgisi(s: Secim) -> dict:
    inst = _ornek(s)
    isk = _veri()["iskeleler"].set_index("pier_id")
    legs = inst.notes["legs"]
    return {
        "iskeleler": [{"id": i, "ad": isk.at[i, "name"], "lat": float(isk.at[i, "lat"]),
                       "lon": float(isk.at[i, "lon"])} for i in inst.piers],
        "siniflar": [{"id": k, "gemi": inst.n_k(k), "duzeyler": inst.levels_for(k)} for k in inst.classes],
        "guc_kw": sorted({int(p) for p in inst.charger_kw}), "en_fazla_adet": max(inst.charger_adet or [1]),
        "soc": [inst.soc_min, inst.soc_max],
        "gemiler": [{"id": v.vessel_id, "sinif": v.vessel_class, "bacaklar": [
            {"id": t.trip_id, "hat": legs[t.trip_id]["line_id"],
             "kalkis": legs[t.trip_id]["dep_pier_id"], "varis": legs[t.trip_id]["arr_pier_id"],
             "t0": int(legs[t.trip_id]["dep_min"]), "t1": int(legs[t.trip_id]["arr_min"]),
             "kwh": t.energy_kwh} for t in v.trips]} for v in inst.vessels],
        "bacak": inst.n_trips, "senaryo": s.senaryo.code, "referans": _referans(s),
    }


def _karari_kur(k: Karar) -> tuple[Instance, dict[str, int]]:
    """Karari dogrular; ornegi ve {iskele: guc duzeyi sirasi} sozlugunu dondurur."""
    inst = _ornek(k.secim)
    if yabanci := set(k.sarj_kw) - set(inst.piers):
        raise HTTPException(422, f"Bu ağda aday olmayan iskele: {', '.join(sorted(yabanci))}")
    if gecersiz := set(k.sarj_kw.values()) - set(inst.charger_kw):
        raise HTTPException(422, f"Geçersiz şarj gücü (kW): {sorted(gecersiz)}")
    if set(k.adet) - set(k.sarj_kw) or not set(k.adet.values()) <= set(inst.charger_adet or [1]):
        raise HTTPException(422, "Geçersiz ünite sayısı: " + ", ".join(f"{i} {n}" for i, n in k.adet.items()))
    if set(k.batarya_kwh) != set(inst.classes):
        raise HTTPException(422, f"Batarya şu sınıflar için verilmeli: {', '.join(inst.classes)}")
    for sinif, b in k.batarya_kwh.items():
        if b not in inst.levels_for(sinif):
            raise HTTPException(422, f"{sinif} sınıfı için geçersiz batarya düzeyi: {b:g} kWh")
    return inst, {i: inst.secenek(kw, k.adet.get(i, 1)) for i, kw in k.sarj_kw.items()}


@app.post("/api/simule")
def simule(k: Karar) -> dict:
    inst, sarj = _karari_kur(k)
    return _gosterge(inst, simulate(inst, sarj, k.batarya_kwh, k.kural)) | {"yillik": _yillik(k)}


@app.post("/api/hesap")
def hesap(k: Karar) -> dict:
    """Secili sarj yerlesiminde her sinifin bataryasini neyin belirledigi."""
    inst, sarj = _karari_kur(k)
    return {"soc": [inst.soc_min, inst.soc_max], "siniflar": {
        s: batarya.sinif_hesabi(inst, sarj, s) | {"duzeyler": batarya.duzey_tablosu(inst, sarj, k.batarya_kwh, s, k.kural)}
        for s in inst.classes}}


@app.post("/api/dayaniklilik")
def dayaniklilik_ozeti(k: Karar) -> dict:
    """Secili karar sabitken yaslanma, unite arizasi ve iskelelerin saatlik yuku."""
    inst, sarj = _karari_kur(k)
    return {"yaslanma": dayaniklilik.yaslanma(inst, sarj, k.batarya_kwh), "ariza": dayaniklilik.ariza(inst, sarj, k.batarya_kwh),
            "yuk": dayaniklilik.iskele_yuku(inst, sarj, k.batarya_kwh)}


@app.post("/api/coz")
def coz(c: CozumIstegi) -> dict:
    if not _cozucu.acquire(blocking=False):
        raise HTTPException(409, "Başka bir çözüm sürüyor. Bitince yeniden deneyin.")
    try:
        inst = _ornek(c.secim)
        try:
            sol = solve_milp(inst, time_limit_s=COZUM_SURE_SINIRI_S, max_chargers=c.en_fazla_unite)
        except TypeError:   # HiGHS uygun cozum bulamadan durdu: degisken degerleri None
            sol = None
        if sol is None or sol["objective"] is None:
            raise HTTPException(504, f"{COZUM_SURE_SINIRI_S} saniyede uygun çözüm bulunamadı. "
                                     "Daha küçük bir ağ seçin veya ünite sınırını kaldırın.")
        # Cozucu toleransi (1499,9999...) yuvarlanir ki sonuc /api/simule'ye geri verilebilsin.
        sol["battery_kwh"] = {k: min(inst.levels_for(k), key=lambda d: abs(d - b)) for k, b in sol["battery_kwh"].items()}
        return _gosterge(inst, sol) | {"durum": sol["status"], "alt_sinir_tl": sol["alt_sinir"], "sure_s": sol["runtime_s"]}
    finally:
        _cozucu.release()


def _yillik_senaryolar() -> list[dict] | None:
    """hafta_sonu.py --senaryolar ciktisi: uc gun tipi birlikte cozulen 16 senaryo, degisen girdileri ve maliyet kalemleriyle."""
    if not all((CIKTI / a).exists() for a in ("senaryolar_yillik.csv", "hafta_sonu.json")):
        return None
    filo = json.loads((CIKTI / "hafta_sonu.json").read_text(encoding="utf-8"))["filo"]
    out = []
    for r in _csv("senaryolar_yillik.csv"):
        karar = _satir_karari(r)
        sevk, kimya, hava, maliyet = r["scenario_id"].split("-", 3)
        secim = {"ag": "TUM_AG", "sevk": sevk, "kimya": kimya, "hava": int(hava[1:]), "maliyet": maliyet}
        p = Scenario(sevk, kimya, secim["hava"], maliyet).params()
        kalem = {"sarj": sum(p["charger_cost"][p["charger_kw"].index(kw)] for kw in karar["sarj_kw"].values()),
                 "batarya": sum(p["battery_cost_per_kwh"] * filo[k] * b for k, b in karar["batarya_kwh"].items()),
                 "karsilanamayan": float(r["karsilanamayan_tl"])}
        out.append(karar | {
            "kod": r["scenario_id"], "secim": secim, "en_fazla_unite": int(r["en_fazla_unite"]) if r["en_fazla_unite"] else None,
            "unite": int(r["n_chargers"]), "Re_pct": float(r["electric_share_pct"]), "Re_gun_pct": {g: float(r[f"Re_{g}_pct"]) for g in GUN_SAYISI},
            "co2_t": float(r["co2_t"]), "durum": r["durum"], "kanit_farki_pct": float(r["kanit_farki_pct"]),
            "kalemler_tl": kalem | {"elektrik": karar["Z_tl"] - sum(kalem.values())},
            "girdi": {"karsilanamayan_tl_kwh": p["unmet_cost"], "batarya_tl_kwh": p["battery_cost_per_kwh"], "unite_tl": p["charger_cost"],
                      "soc_min": p["soc_min"], "soc_max": p["soc_max"], "c_max": p["c_max"], "hava_payi": p["weather_margin"]}})
    return out


@app.get("/api/sonuclar")
def sonuclar() -> dict:
    ozet = json.loads((CIKTI / "ozet.json").read_text(encoding="utf-8"))
    ga = [{"ag": r["network"], "yontem": r["method"], "fark_pct": float(r["gap_pct"])}
          for r in _csv("sonuc_senaryo.csv") if r["method"].startswith("GA")]
    dogrulama = CIKTI / "dogrulama.json"
    duyarlilik = [r | {"sarj_kw": json.loads(r["sarj_kw"]), "batarya_kwh": json.loads(r["batarya_kwh"])}
                  | {a: float(r[a]) for a in ("Z_tl", "Re_pct", "Re_temel_karar_pct", "eksik_temel_karar_kwh_gun")}
                  | {a: int(r[a]) for a in ("gemi", "unite")}
                  for r in (_csv("duyarlilik.csv") if (CIKTI / "duyarlilik.csv").exists() else [])]
    return {"dogrulama": json.loads(dogrulama.read_text(encoding="utf-8")) if dogrulama.exists() else None,
            "dayaniklilik": _dayaniklilik_kaydi(),
            "duyarlilik": duyarlilik, "iskele_ad": dict(zip(_veri()["iskeleler"].pier_id, _veri()["iskeleler"]["name"])),
            "girdiler": {a: [getattr(Girdi(), a), *sinir] for a, sinir in GIRDI_SINIR.items()}, "gun_sayisi": GUN_SAYISI,
            "temel_senaryo": BASE.code, "odunlesim": ozet["odunlesim"], "hipotez": ozet["hipotez"],
            "ga": ga, "yillik": _yillik_senaryolar()}


@app.get("/api/harita")
def harita() -> dict:
    return json.loads((ag.DATA / "harita.json").read_text(encoding="utf-8"))


@app.get("/api/veriler")
def veriler() -> list[dict]:
    return veri_katalogu.liste()


def _veri_seti(kimlik: str) -> veri_katalogu.VeriSeti:
    if kimlik not in veri_katalogu.SETLER:
        raise HTTPException(404, f"Böyle bir veri seti yok: {kimlik}")
    return veri_katalogu.SETLER[kimlik]


@app.get("/api/veri/{kimlik}/csv")
def veri_csv(kimlik: str) -> Response:
    return Response(veri_katalogu.csv_metni(_veri_seti(kimlik)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{kimlik}.csv"'})


@app.get("/api/veri/{kimlik}")
def veri(kimlik: str, ara: str = "", sirala: str = "", azalan: bool = False, sayfa: int = 0) -> dict:
    v = _veri_seti(kimlik)
    if sirala and sirala not in {s.ad for s in v.sutunlar}:
        raise HTTPException(422, f"Bu veri setinde olmayan sütun: {sirala}")
    return veri_katalogu.sayfa(v, ara, sirala, azalan, max(0, sayfa))


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
