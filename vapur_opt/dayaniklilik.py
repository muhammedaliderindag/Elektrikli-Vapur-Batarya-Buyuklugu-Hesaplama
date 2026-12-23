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
from .instance import Instance
from .simulate import simulate

KAPASITELER = [1.0, 0.98, 0.96, 0.94, 0.92, 0.90, 0.85, 0.80]
# Yaslanma varsayimi: kayip (%) = OMUR_KAYBI * sqrt(tam cevrim / CEVRIM_OMRU) + TAKVIM_KAYBI * sqrt(yil).
# Baditz (2026), Aalborg Universitesi yuksek lisans tezi, Bolum 3.3; olcum degil, genel lityum iyon varsayimi.
OMUR_KAYBI, CEVRIM_OMRU, TAKVIM_KAYBI = 20.0, 6000.0, 1.2
# Birlikte degisen girdiler, duyarlilik.py'deki tekil araliklarla ayni. Dagilim bilinmedigi icin duzgun alinir.
RASTGELE = {"guc": (0.8, 1.2), "otel": (0.8, 1.2), "us": (2.5, 3.5)}


def _ozet(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    s = simulate(inst, sarj, batarya, "ihtiyac")
    u = [sum(t["u"]) for t in s["trajectories"].values()]
    return {"Re_pct": metrics.electric_share(inst, s), "yetmeyen_gemi": sum(bool(x > metrics.EPS) for x in u), "eksik_kwh_gun": float(sum(u))}


def yaslanma_yili(kayip_pct: float, cevrim_gun: float, gun: int = 365) -> float:
    """Kapasite kaybinin kayip_pct'ye ulastigi yil (yukaridaki varsayimla)."""
    return (kayip_pct / (OMUR_KAYBI * (cevrim_gun * gun / CEVRIM_OMRU) ** 0.5 + TAKVIM_KAYBI)) ** 2


def yaslanma(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bataryalar kapasite kaybettikce ne olur; sinif basina pay ve %80'e inme suresi."""
    siniflar = {}
    for k in inst.classes:
        B, gemiler = batarya[k], [v for v in inst.vessels if v.vessel_class == k]
        b = max(gereken_kwh(inst, sarj, v) for v in gemiler)
        cevrim = max(sum(t.energy_kwh for t in v.trips) for v in gemiler) / B      # en cok calisan gemi
        siniflar[k] = {"gereken_kwh": b, "secili_kwh": B, "pay_pct": 100 * (B - b) / B, "cevrim_gun": cevrim, "yil_80": yaslanma_yili(20.0, cevrim, inst.days),
                       # omur sonunda (%80) yetecek yeni batarya; sinifin en buyuk duzeyi yetmiyorsa None
                       "omur_sonu_duzey": next((d for d in inst.levels_for(k) if 0.8 * d >= b - HASSASIYET_KWH), None)}
    return {"siniflar": siniflar, "kapasite": [
        {"kapasite_pct": round(100 * f), **_ozet(inst, sarj, {k: f * b for k, b in batarya.items()})} for f in KAPASITELER]}


def omur_sonu_ornegi(inst: Instance, f: float) -> Instance:
    """Kapasitesi f oranina dusmus bataryayla calisan, yeni batarya fiyati odenen ornek (yaslanmaya dayanikli tasarim)."""
    return replace(inst, battery_levels_kwh=[f * b for b in inst.battery_levels_kwh], battery_cost_per_kwh=inst.battery_cost_per_kwh / f,
                   battery_max_kwh=inst.battery_max_kwh and {k: f * b for k, b in inst.battery_max_kwh.items()})


def ariza(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> list[dict]:
    """Her uniteyi tek tek butun gun devre disi birakir; en agir sonuc basta."""
    out = [{"iskele": i, "kw": int(inst.charger_kw[j]), **_ozet(inst, {a: b for a, b in sarj.items() if a != i}, batarya)} for i, j in sarj.items()]
    return sorted(out, key=lambda r: (-r["eksik_kwh_gun"], r["iskele"]))


def rastgele_girdiler(n: int, tohum: int = 2026) -> list[Girdi]:
    r = random.Random(tohum)
    assert all(GIRDI_SINIR[a][0] <= alt and ust <= GIRDI_SINIR[a][1] for a, (alt, ust) in RASTGELE.items())
    return [Girdi(**{a: r.uniform(*sinir) for a, sinir in RASTGELE.items()}) for _ in range(n)]


def deneme(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Bir rastgele girdi icin karar sabitken sonuc ve sinif basina gereken batarya."""
    return _ozet(inst, sarj, batarya) | {"gereken_kwh": {
        k: max(gereken_kwh(inst, sarj, v) for v in inst.vessels if v.vessel_class == k) for k in inst.classes}}


def _beklemeler(inst: Instance, v) -> list[tuple[int, int]]:
    L = inst.notes["legs"]
    return [(int(L[a.trip_id]["arr_min"]), int(L[b.trip_id]["dep_min"])) for a, b in zip(v.trips, v.trips[1:])]


def paylasimli(inst: Instance, sarj: dict[str, int], batarya: dict[str, float], adet: dict[str, int] | None = None, ortak: bool = True) -> dict:
    """Dakika dakika simulasyon: bir iskeledeki butun gemiler oradaki unitelerin (adet, yoksa 1) gucunu paylasir, once kalkacak olan once sarj olur.

    Model (kisit 4) gucu gemi basina sinirlar; ortak=False ayni kurali bu simulasyonda uygular ve simulate ile ayni sonucu verir.
    """
    E = {v.vessel_id: inst.soc_max * batarya[v.vessel_class] for v in inst.vessels}
    u = {v.vessel_id: [] for v in inst.vessels}
    varis, bekleyen = defaultdict(list), defaultdict(list)
    for v in inst.vessels:
        bek = _beklemeler(inst, v) + [(int(inst.notes["legs"][v.trips[-1].trip_id]["arr_min"]),) * 2]
        kalan = sum(t.energy_kwh for t in v.trips)
        for t, (a, b) in zip(v.trips, bek):
            kalan -= t.energy_kwh
            varis[a].append((v, t, b, kalan))
    for dk in range(min(varis), max(varis) + 1):
        for v, t, b, kalan in varis[dk]:
            B = batarya[v.vessel_class]
            E[v.vessel_id] -= t.energy_kwh
            eksik = max(0.0, inst.soc_min * B - E[v.vessel_id])
            E[v.vessel_id] += eksik
            u[v.vessel_id].append(eksik)
            if t.wait_pier in sarj and b > dk:
                bekleyen[t.wait_pier].append((b, v.vessel_id, B, min(inst.soc_max * B, inst.soc_min * B + kalan)))
        for i, liste in bekleyen.items():
            liste[:] = sorted(g for g in liste if g[0] > dk)
            guc = inst.eta_c * inst.charger_kw[sarj[i]] / 60          # bataryaya giren, kWh/dk
            bos = guc * (adet or {}).get(i, 1)
            for _, gemi, B, hedef in liste:
                q = max(0.0, min(guc, bos if ortak else guc, inst.c_max * B / 60, hedef - E[gemi]))
                E[gemi] += q
                bos -= q
    tum = [x for xs in u.values() for x in xs]
    return {"Re_pct": 100 * sum(bool(x <= metrics.EPS) for x in tum) / inst.n_trips, "eksik_kwh_gun": float(sum(tum)),
            "yetmeyen_gemi": sum(bool(sum(xs) > metrics.EPS) for xs in u.values())}


def yeterli_adet(inst: Instance, sarj: dict[str, int], batarya: dict[str, float], bagli: dict[str, int]) -> dict[str, int]:
    """Ortak kullanimda da kararin sonucunu koruyan unite adetleri; ayni anda bagli gemi sayisindan birer birer eksiltilir.

    shortcut: acgozlu eksiltme, tek unite daha cikarilamaz ama en az toplam kanitli degildir; gerekirse MILP'e adet degiskeni eklenir.
    """
    adet = {i: max(1, bagli[i]) for i in sarj}
    sinir = paylasimli(inst, sarj, batarya, ortak=False)["eksik_kwh_gun"] + metrics.EPS
    for i in sorted(adet, key=lambda i: (-inst.charger_cost[sarj[i]], i)):
        while adet[i] > 1 and paylasimli(inst, sarj, batarya, {**adet, i: adet[i] - 1})["eksik_kwh_gun"] <= sinir:
            adet[i] -= 1
    return adet


def iskele_yuku(inst: Instance, sarj: dict[str, int], batarya: dict[str, float]) -> dict:
    """Iskelelerin sebekeden cektigi guc, saat saat. Sarj beklemeye esit yayilir; gercek tepe bundan yuksek olabilir."""
    yor = simulate(inst, sarj, batarya, "ihtiyac")["trajectories"]
    kw, bagli = {i: defaultdict(float) for i in sarj}, {i: defaultdict(int) for i in sarj}
    gece = defaultdict(float)
    for v in inst.vessels:
        t = yor[v.vessel_id]
        for trip, (a, b), q in zip(v.trips, _beklemeler(inst, v), t["q"]):
            if q > metrics.EPS:
                for dk in range(a, b):
                    kw[trip.wait_pier][dk] += 60 * q / inst.eta_c / (b - a)
                    bagli[trip.wait_pier][dk] += 1
        gece[v.trips[-1].wait_pier] += (inst.soc_max * batarya[v.vessel_class] - t["E"][-1]) / inst.eta_c
    toplam = defaultdict(float)
    for d in kw.values():
        for dk, p in d.items():
            toplam[dk] += p
    if not toplam:
        return {"saatler": [], "iskeleler": [], "toplam": None, "gece": _gece(gece, sarj), "paylasimli": None}
    saatler = list(range(min(toplam) // 60, max(toplam) // 60 + 1))

    def satir(d: dict) -> dict:
        tepe = max(d, key=d.get, default=None)
        return {"saatlik_kw": [round(max((d.get(60 * s + m, 0.0) for m in range(60)))) for s in saatler],
                "tepe_kw": float(d[tepe]) if d else 0.0, "tepe_dk": tepe}
    isk = [{"iskele": i, "kw": int(inst.charger_kw[j]), **satir(kw[i]), "ayni_anda": max(bagli[i].values(), default=0),
            "asim_dk": sum(bool(p > inst.charger_kw[j] + 1) for p in kw[i].values()), "ek_unite_tl": inst.charger_cost[j]} for i, j in sarj.items()]
    return {"saatler": saatler, "iskeleler": sorted(isk, key=lambda r: (-r["tepe_kw"], r["iskele"])), "toplam": satir(toplam),
            "gece": _gece(gece, sarj), "paylasimli": paylasimli(inst, sarj, batarya)}


def _gece(gece: dict[str, float], sarj: dict[str, int]) -> dict:
    return {"toplam_kwh": float(sum(gece.values())), "iskele": len(gece), "unitesiz_iskele": sum(i not in sarj for i in gece),
            "unitesiz_kwh": float(sum(x for i, x in gece.items() if i not in sarj))}
