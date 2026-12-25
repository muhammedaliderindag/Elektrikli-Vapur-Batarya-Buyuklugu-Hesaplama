"""SENTETIK veri ureticileri (gercek veri gelene kadar yer tutucu).

IBB'den gemi teknik verisi, gemi-sefer eslesmesi ve AIS hiz kayitlari alinamadigi icin
bu moduldeki her deger varsayimdir. Varsayimlarin gerekceleri ve kaynaklari
docs/SENTETIK_VERI.md dosyasindadir. Gercek veri geldiginde yalnizca bu modulun
yerine olcum tabanli degerler konacak; diger moduller degismeyecektir.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from .energy import trip_energy_kwh


@dataclass(frozen=True)
class VesselClass:
    name: str
    p_ref_kw: float       # v_ref hizindaki sevk gucu (kW, pervane milinde)
    v_ref_kn: float
    v_max_kn: float       # sinifin en yuksek servis hizi
    hotel_kw: float       # otel yuku (aydinlatma, havalandirma, seyir cihazlari)
    accel_ms2: float      # ivmelenme / yavaslama (m/s^2)
    pax: int              # yolcu kapasitesi (yalnizca aciklama icin)


# SENTETIK sinif parametreleri (bkz. docs/SENTETIK_VERI.md, Bolum 4).
SINIFLAR = {
    "buyuk": VesselClass("buyuk", p_ref_kw=590.0, v_ref_kn=12.0, v_max_kn=14.0, hotel_kw=80.0, accel_ms2=0.06, pax=1500),
    "orta": VesselClass("orta", p_ref_kw=380.0, v_ref_kn=11.0, v_max_kn=13.0, hotel_kw=30.0, accel_ms2=0.08, pax=700),
    "kucuk": VesselClass("kucuk", p_ref_kw=210.0, v_ref_kn=10.0, v_max_kn=12.0, hotel_kw=15.0, accel_ms2=0.10, pax=300),
}

DT_S = 10.0              # hiz profili ornekleme araligi (AIS sinif A yayin araligina yakin)
MANEUVER_MIN = 0.5       # kalkis ve yanasmada ayri ayri manevra suresi (dk)
MANEUVER_KN = 3.0        # manevra hizi
KN_TO_MS = 1852.0 / 3600.0


def _profile(v_c: float, n_steps: int, cls: VesselClass) -> np.ndarray:
    """Manevra - ivmelenme - sabit seyir - yavaslama - manevra seklinde trapez hiz profili (knot)."""
    n_man = max(1, int(round(MANEUVER_MIN * 60 / DT_S)))
    n_man = min(n_man, max(1, n_steps // 4))
    core = n_steps - 2 * n_man
    v_lo = min(MANEUVER_KN, v_c)
    ramp_s = abs(v_c - v_lo) * KN_TO_MS / cls.accel_ms2
    n_ramp = min(int(math.ceil(ramp_s / DT_S)), max(0, core // 2))
    v = np.full(n_steps, v_c, dtype=float)
    v[:n_man] = v_lo
    v[n_steps - n_man:] = v_lo
    if n_ramp:
        ramp = np.linspace(v_lo, v_c, n_ramp + 2)[1:-1]
        v[n_man:n_man + n_ramp] = ramp
        v[n_steps - n_man - n_ramp:n_steps - n_man] = ramp[::-1]
    return v


def speed_profile(distance_nm: float, duration_min: float, cls: VesselClass) -> tuple[np.ndarray, bool]:
    """Tarifedeki sure icinde verilen mesafeyi alan hiz profili. (profil, hiz_siniri_asildi)

    Tarifeye yetisilemiyorsa gemi en yuksek hiziyla, gecikerek varir; profil tarifedeki sureden uzundur.
    """
    n = max(2, int(round(duration_min * 60 / DT_S)))
    def dist(vc):
        return _profile(vc, n, cls).sum() * DT_S / 3600.0
    lo, hi = 0.5, cls.v_max_kn
    if dist(hi) < distance_nm:
        while dist(hi) < distance_nm:
            n += 1
        return _profile(hi, n, cls), True
    for _ in range(40):
        mid = (lo + hi) / 2
        if dist(mid) < distance_nm:
            lo = mid
        else:
            hi = mid
    return _profile(hi, n, cls), False


def leg_energy(distance_nm: float, duration_min: float, cls: VesselClass, n_exp: float = 3.0,
               drivetrain_eff: float = 0.90) -> dict:
    """Bir bacagin bataryadan cekilen enerjisi (hava payi olmadan) ve mekanik enerji."""
    v, capped = speed_profile(distance_nm, duration_min, cls)
    e = trip_energy_kwh(v, DT_S, cls.p_ref_kw, cls.v_ref_kn, cls.hotel_kw, n=n_exp, drivetrain_eff=drivetrain_eff)
    mech = sum(cls.p_ref_kw * (x / cls.v_ref_kn) ** n_exp for x in v if x > 0) * DT_S / 3600.0
    return {"energy_kwh": e, "mech_kwh": mech, "hotel_kwh": cls.hotel_kw * len(v) * DT_S / 3600.0,
            "mean_speed_kn": float(v.mean()), "max_speed_kn": float(v.max()), "speed_capped": capped,
            "delay_min": max(0.0, len(v) * DT_S / 60 - duration_min) if capped else 0.0}


# --------------------------------------------------------------------------------------
# Sentetik AIS kayitlari (oneri Ek 4 ais_kayit.csv semasi) ve kalite kontrol denemesi
# --------------------------------------------------------------------------------------

def synthetic_ais(leg: dict, piers: dict, cls: VesselClass, mmsi: int, rng: random.Random,
                  t0_utc: str = "2026-11-02T00:00:00", tz_offset_h: int = 3) -> tuple[list[dict], float]:
    """Bir bacak icin sentetik AIS mesajlari uretir.

    Gercek seyir suresi tarifedeki sureden N(0, max(0,5 dk; %8 x sure)) sapar; konum iki iskele arasinda
    duz cizgi uzerinde, 10 m GPS gurultulu; SOG 0,3 kn gurultulu. Mesajlarin %2'si
    rastgele duser, %0,5'i aykiri hiz (35-60 kn) tasir; bacaklarin %5'inde 6 dk'lik
    yayin boslugu vardir. Iskelede yanasik bekleme icin her iki uca 2'ser dk SOG~0 kaydi eklenir.
    Donus: (kayitlar, gercek_sure_dk)
    """
    import datetime as dt

    a, b = piers[leg["dep_pier_id"]], piers[leg["arr_pier_id"]]
    planned = leg["arr_min"] - leg["dep_min"]
    true_dur = max(1.0, planned + rng.gauss(0.0, max(0.5, 0.08 * planned)))
    v, _ = speed_profile(leg["distance_nm"], true_dur, cls)
    true_dur = max(true_dur, len(v) * DT_S / 60)            # hiz sinirinda gecikerek varir
    base = dt.datetime.fromisoformat(t0_utc) + dt.timedelta(minutes=leg["dep_min"] - 60 * tz_offset_h)
    cum = np.concatenate([[0.0], np.cumsum(v) * DT_S / 3600.0])
    total = cum[-1] if cum[-1] > 0 else 1.0
    gap_start = rng.randint(2, max(3, len(v) - 40)) if rng.random() < 0.05 else None
    brg = math.degrees(math.atan2((b["lon"] - a["lon"]) * math.cos(math.radians(a["lat"])), b["lat"] - a["lat"])) % 360
    recs = []

    def add(t_s, frac, sog):
        lat = a["lat"] + (b["lat"] - a["lat"]) * frac + rng.gauss(0, 10 / 111_000)
        lon = a["lon"] + (b["lon"] - a["lon"]) * frac + rng.gauss(0, 10 / 84_000)
        recs.append({"mmsi": mmsi, "timestamp_utc": (base + dt.timedelta(seconds=t_s)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "lat": round(lat, 6), "lon": round(lon, 6), "sog_kn": round(max(0.0, sog), 2),
                     "cog_deg": round(brg, 1), "nav_status": 0})

    for k in range(12):                                     # kalkistan once yanasik
        add(-120 + k * DT_S, 0.0, abs(rng.gauss(0.1, 0.1)))
    for i, s in enumerate(v):
        if gap_start is not None and gap_start <= i < gap_start + 36:
            continue
        if rng.random() < 0.02:
            continue
        sog = s + rng.gauss(0, 0.3)
        if rng.random() < 0.005:
            sog = rng.uniform(35, 60)
        add(i * DT_S, cum[i] / total, sog)
    for k in range(12):                                     # varistan sonra yanasik
        add(true_dur * 60 + k * DT_S, 1.0, abs(rng.gauss(0.1, 0.1)))
    return recs, true_dur
