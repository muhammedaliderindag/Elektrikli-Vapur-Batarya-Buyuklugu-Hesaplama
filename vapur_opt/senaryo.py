"""Senaryo matrisi (oneri Ek 3) ve maliyet/batarya parametreleri.

Degerler yayin, hesap ya da varsayimdir; hangisinin ne oldugu, kaynagi ve tarihi docs/SENTETIK_VERI.md Bolum 5'tedir.
Gercek teklif/maliyet verisi geldiginde yalnizca bu dosya guncellenecektir.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from .energy import DIESEL_LHV_KJ_PER_KG

USD_TL = 51.5                      # TCMB doviz satis, 25 Aralik 2026
REEL_FAIZ = 0.08                   # varsayim
ELEC_PRICE_TL_KWH = 4.09           # orta gerilim sanayi, tek terim: enerji 2,91 + dagitim 1,18 (4 Nisan 2026)
DIESEL_PRICE_TL_L = 58.0           # pompa 89,10 / 1,20 KDV - 16,02 OTV (25 Aralik 2026); kabotajda OTV alinmaz
DIESEL_DENSITY_KG_L = 0.84
DIESEL_ENGINE_EFF = 0.40
DRIVETRAIN_EFF = 0.90
PENALTY_TL_KWH = 1_000.0           # tam elektrikli senaryoda karsilanamayan enerji cezasi
CHARGER_KW = [500.0, 1000.0, 2000.0]
CHARGER_USD_KW, CHARGER_OMUR = 430.0, 20      # unite ~330 (Norled ihalesi) + sebeke baglantisi 100 (varsayim)
BATARYA_OMUR = 10
BATTERY_LEVELS_KWH = [250, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000]
# Sinif basina fiziksel batarya ust siniri (agirlik/hacim): yer tutucu, gemi teknik verisiyle guncellenecek
BATTERY_MAX_KWH = {"buyuk": 3000, "orta": 1500, "kucuk": 750}
DAYS = 365
ETA_C = 0.92                       # sebekeden bataryaya; Ellen feribotunda 1739 kWh sebeke -> 1600 kWh batarya
# Yilda gun tipi sayisi (varsayim): 52 hafta sonu; pazar satirina 10 resmi tatil gunu eklenir. Toplami DAYS
GUN_SAYISI = {"hafta_ici": 251, "cumartesi": 52, "pazar": 62}

KIMYA = {
    # c_max: en yuksek sarj orani (1/saat); soc: kullanilabilir aralik; yatirim: USD/kWh
    "LFP": {"c_max": 1.0, "soc_min": 0.20, "soc_max": 0.90, "usd_kwh": 500.0},
    "NMC": {"c_max": 1.5, "soc_min": 0.20, "soc_max": 0.90, "usd_kwh": 750.0},
}


def yillik(yatirim: float, omur: int, faiz: float = REEL_FAIZ) -> float:
    """Yatirimin esit yillik odemesi (sermaye geri kazanim katsayisi)."""
    return yatirim * faiz / (1 - (1 + faiz) ** -omur)


CHARGER_COST_TL_YR = [yillik(kw * CHARGER_USD_KW * USD_TL, CHARGER_OMUR) for kw in CHARGER_KW]
BATTERY_COST_TL_KWH_YR = {k: yillik(v["usd_kwh"] * USD_TL, BATARYA_OMUR) for k, v in KIMYA.items()}


def diesel_cost_per_battery_kwh() -> float:
    """Hibrit senaryoda bataryadan karsilanamayan 1 kWh'in dizel yardimci guçle maliyeti (TL)."""
    mech = DRIVETRAIN_EFF                                 # 1 kWh elektrik ~ 0,9 kWh mekanik
    fuel_kg = mech * 3600.0 / (DIESEL_ENGINE_EFF * DIESEL_LHV_KJ_PER_KG)
    return fuel_kg / DIESEL_DENSITY_KG_L * DIESEL_PRICE_TL_L


@dataclass(frozen=True)
class Scenario:
    sevk: str = "E"          # E: tam elektrikli, H: hibrit
    kimya: str = "LFP"
    hava: int = 10           # kotu hava payi (%)
    maliyet: str = "M0"      # M0 temel, M+ +%20, M- -%20 (duyarlilik)

    @property
    def code(self) -> str:
        return f"{self.sevk}-{self.kimya}-H{self.hava}-{self.maliyet}"

    @property
    def cost_mult(self) -> float:
        return {"M0": 1.0, "M+": 1.2, "M-": 0.8}[self.maliyet]

    def params(self) -> dict:
        k = KIMYA[self.kimya]
        return {
            "charger_kw": list(CHARGER_KW),
            "charger_cost": [c * self.cost_mult for c in CHARGER_COST_TL_YR],
            "battery_levels_kwh": list(BATTERY_LEVELS_KWH),
            "battery_max_kwh": dict(BATTERY_MAX_KWH),
            "battery_cost_per_kwh": BATTERY_COST_TL_KWH_YR[self.kimya] * self.cost_mult,
            "elec_price": ELEC_PRICE_TL_KWH,
            "unmet_cost": PENALTY_TL_KWH if self.sevk == "E" else diesel_cost_per_battery_kwh(),
            "days": DAYS, "eta_c": ETA_C, "c_max": k["c_max"], "soc_min": k["soc_min"], "soc_max": k["soc_max"],
            "weather_margin": self.hava / 100.0,
        }


BASE = Scenario()


def all_scenarios() -> list[Scenario]:
    """Ek 3: dort faktorun iki duzeyinin tum birlesimleri (16 senaryo)."""
    return [Scenario(s, k, h, m) for s, k, h, m in itertools.product("EH", ("LFP", "NMC"), (10, 20), ("M0", "M+"))]
