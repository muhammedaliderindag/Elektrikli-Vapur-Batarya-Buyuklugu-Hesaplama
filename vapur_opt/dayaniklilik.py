"""Secilen kararin dayanikliligi: batarya yaslanmasi, sarj unitesi arizasi, birlikte degisen girdiler, iskele yuku.

Hicbiri karari yeniden eniyilemez; unite ve batarya secimi sabittir, yalnizca kosullar degisir.
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import replace

from . import metrics
from .ag import GIRDI_SINIR, Girdi
from .batarya import HASSASIYET_KWH, gereken_kwh
from .instance import Instance, paylasimli_ornek
from .senaryo import OMUR_SONU_KAYBI, yaslanma_yili
from .simulate import eksik_kwh, simulate

KAPASITELER = [1.0, 0.98, 0.96, 0.94, 0.92, 0.90, 0.85, 0.80]
# Birlikte degisen girdiler, duyarlilik.py'deki tekil araliklarla ayni. Dagilim bilinmedigi icin duzgun alinir.
RASTGELE = {"guc": (0.8, 1.2), "otel": (0.7, 1.3), "us": (2.5, 3.5)}


def _ozet(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    s = simulate(inst, sarj, batarya, "ihtiyac")
    u = eksik_kwh(s).values()
    return {"Re_pct": metrics.electric_share(inst, s), "yetmeyen_gemi": sum(bool(x > metrics.EPS) for x in u), "eksik_kwh_gun": float(sum(u))}


def yaslanma(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bataryalar kapasite kaybettikce ne olur; sinif basina pay ve %80'e inme suresi."""
    siniflar = {}
    for k in inst.classes:
        B, gemiler = batarya[k], [v for v in inst.vessels if v.vessel_class == k]
        b = max(gereken_kwh(inst, sarj, v) for v in gemiler)
        cevrim = max(sum(t.energy_kwh + (0 if t.wait_pier in sarj else t.otel_kwh) for t in v.trips) for v in gemiler) / B      # en cok calisan gemi; uniteli iskelede otel yukunu unite karsilar
        siniflar[k] = {"gereken_kwh": b, "secili_kwh": B, "pay_pct": 100 * (B - b) / B, "cevrim_gun": cevrim, "yil_80": yaslanma_yili(OMUR_SONU_KAYBI, cevrim, inst.days),
                       "model_omru": inst.batarya_omru(k, B), "model_cevrim": (inst.gunluk_kwh or {}).get(k, 0.0) / B or None,      # maliyette: sinifin ortalama gemisi, en cok BATARYA_OMUR
                       # omur sonunda (%80) yetecek yeni batarya; sinifin en buyuk duzeyi yetmiyorsa None
                       "omur_sonu_duzey": next((d for d in inst.levels_for(k) if 0.8 * d >= b - HASSASIYET_KWH), None)}
    return {"siniflar": siniflar, "kapasite": [
        {"kapasite_pct": round(100 * f), **_ozet(inst, sarj, {k: f * b for k, b in batarya.items()})} for f in KAPASITELER]}


def omur_sonu_ornegi(inst: Instance, f: float) -> Instance:
    """Kapasitesi f oranina dusmus bataryayla calisan, yeni batarya fiyati odenen ornek (yaslanmaya dayanikli tasarim)."""
    return replace(inst, battery_levels_kwh=[f * b for b in inst.battery_levels_kwh], battery_cost_per_kwh=inst.battery_cost_per_kwh / f,
                   gunluk_kwh=inst.gunluk_kwh and {k: f * x for k, x in inst.gunluk_kwh.items()},      # cevrim, yeni bataryanin kapasitesine gore sayilir
                   battery_max_kwh=inst.battery_max_kwh and {k: f * b for k, b in inst.battery_max_kwh.items()})


def ariza(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> list[dict]:
    """Her iskelenin unitelerini tek tek butun gun devre disi birakir; en agir sonuc basta."""
    out = [{"iskele": i, "kw": int(inst.charger_kw[j] * (inst.charger_adet[j] if inst.charger_adet else 1)), **_ozet(inst, {a: b for a, b in sarj.items() if a != i}, batarya)} for i, j in sarj.items()]
    return sorted(out, key=lambda r: (-r["eksik_kwh_gun"], r["iskele"]))


def rastgele_girdiler(n: int, tohum: int = 2026) -> list[Girdi]:
    r = random.Random(tohum)
    assert all(GIRDI_SINIR[a][0] <= alt and ust <= GIRDI_SINIR[a][1] for a, (alt, ust) in RASTGELE.items())
    return [Girdi(**{a: r.uniform(*sinir) for a, sinir in RASTGELE.items()}) for _ in range(n)]


def deneme(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bir rastgele girdi icin karar sabitken sonuc ve sinif basina gereken batarya."""
    return _ozet(inst, sarj, batarya) | {"gereken_kwh": {
        k: max(gereken_kwh(inst, sarj, v) for v in inst.vessels if v.vessel_class == k) for k in inst.classes}}


def paylasimli(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Ayni karar, ama her iskeledeki tek unitenin gucu gemiler arasinda en iyi bicimde paylasilinca."""
    p = paylasimli_ornek(inst, 1)
    return _ozet(p, sarj, batarya)


def iskele_yuku(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Iskelelerin sebekeden cektigi guc, saat saat. Paylasim yoksa sarj beklemeye esit yayilir; gercek tepe bundan yuksek olabilir."""
    sol = simulate(inst, sarj, batarya, "ihtiyac")
    yor, adet = sol["trajectories"], inst.charger_adet or [1] * len(inst.charger_kw)
    kw, bagli = {i: defaultdict(float) for i in sarj}, {i: defaultdict(int) for i in sarj}
    gece = defaultdict(float)
    for v in inst.vessels:
        t = yor[v.vessel_id]
        for s, (trip, q) in enumerate(zip(v.trips, t["q"])):
            if q > metrics.EPS:
                for a, b, p in sol["cizelge"][v.vessel_id, s] if inst.charger_adet else [(*trip.bekleme, q)]:
                    for dk in range(a, b):
                        kw[trip.wait_pier][dk] += 60 * p / inst.eta_c / (b - a)
                        bagli[trip.wait_pier][dk] += p > metrics.EPS
        yer, kwh = (sol["gece"][v.vessel_id]["iskele"], sol["gece"][v.vessel_id]["q"]) if inst.gece else (v.trips[-1].wait_pier, inst.soc_max * batarya[v.vessel_class] - t["E"][-1])
        gece[yer] += kwh / inst.eta_c
    toplam = defaultdict(float)
    for d in kw.values():
        for dk, p in d.items():
            toplam[dk] += p
    if not toplam:
        return {"saatler": [], "iskeleler": [], "toplam": None, "gece": _gece(inst, gece, sarj), "paylasimli": None}
    saatler = list(range(min(toplam) // 60, max(toplam) // 60 + 1))

    def satir(d: dict) -> dict:
        tepe = max(d, key=d.get, default=None)
        return {"saatlik_kw": [round(max((d.get(60 * s + m, 0.0) for m in range(60)))) for s in saatler],
                "tepe_kw": float(d[tepe]) if d else 0.0, "tepe_dk": tepe}
    isk = [{"iskele": i, "kw": int(inst.charger_kw[j] * adet[j]), **satir(kw[i]), "ayni_anda": int(max(bagli[i].values(), default=0)),
            "asim_dk": sum(bool(p > inst.charger_kw[j] * adet[j] + 1) for p in kw[i].values())} for i, j in sarj.items()]
    return {"saatler": saatler, "iskeleler": sorted(isk, key=lambda r: (-r["tepe_kw"], r["iskele"])), "toplam": satir(toplam),
            "gece": _gece(inst, gece, sarj), "paylasimli": None if inst.charger_adet else paylasimli(inst, sarj, batarya)}


def _gece(inst: Instance, gece: dict[str, float], sarj: dict[str, int]) -> dict:
    kw = {i: inst.charger_kw[j] * (inst.charger_adet[j] if inst.charger_adet else 1) for i, j in sarj.items()}
    return {"saat_sinir": inst.gece[0].saat if inst.gece else None,      # None: gece yeri modellenmedi, gemi son iskelesinde dolar
            "iskeleler": [{"iskele": i, "kwh": float(x), "saat": x / kw[i]} for i, x in sorted(gece.items(), key=lambda g: -g[1]) if i in kw],
            "toplam_kwh": float(sum(gece.values())), "iskele": len(gece), "unitesiz_iskele": sum(i not in sarj for i in gece),
            "unitesiz_kwh": float(sum(x for i, x in gece.items() if i not in sarj))}
