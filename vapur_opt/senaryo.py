"""Senaryo matrisi (oneri Ek 3) ve maliyet/batarya parametreleri.

Tum sayisal degerler SENTETIK yer tutucudur; kaynaklari ve gerekceleri
docs/SENTETIK_VERI.md Bolum 5'te verilmistir. Gercek teklif/maliyet verisi geldiginde
yalnizca bu dosya guncellenecektir.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from .energy import DIESEL_LHV_KJ_PER_KG

ELEC_PRICE_TL_KWH = 4.0            # sarj elektrigi birim fiyati (TL/kWh), yer tutucu
DIESEL_PRICE_TL_L = 55.0           # deniz motorini (TL/L), yer tutucu
DIESEL_DENSITY_KG_L = 0.84
DIESEL_ENGINE_EFF = 0.40
DRIVETRAIN_EFF = 0.90
PENALTY_TL_KWH = 1_000.0           # tam elektrikli senaryoda karsilanamayan enerji cezasi
CHARGER_KW = [500.0, 1000.0, 2000.0]
CHARGER_COST_TL_YR = [900_000.0, 1_500_000.0, 2_600_000.0]   # yilliklandirilmis (kurulum + sebeke baglantisi)
BATTERY_LEVELS_KWH = [250, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000]
# Sinif basina fiziksel batarya ust siniri (agirlik/hacim): yer tutucu, gemi teknik verisiyle guncellenecek
BATTERY_MAX_KWH = {"buyuk": 3000, "orta": 1500, "kucuk": 750}
DAYS = 365
# Yilda gun tipi sayisi (varsayim): 52 hafta sonu; pazar satirina 10 resmi tatil gunu eklenir. Toplami DAYS
GUN_SAYISI = {"hafta_ici": 251, "cumartesi": 52, "pazar": 62}

KIMYA = {
    # c_max: en yuksek sarj orani (1/saat); soc: kullanilabilir aralik; maliyet: TL/kWh-yil (yilliklandirilmis)
    "LFP": {"c_max": 1.0, "soc_min": 0.10, "soc_max": 0.90, "battery_cost": 2_000.0},
    "NMC": {"c_max": 1.5, "soc_min": 0.20, "soc_max": 0.90, "battery_cost": 2_400.0},
}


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
            "battery_cost_per_kwh": k["battery_cost"] * self.cost_mult,
            "elec_price": ELEC_PRICE_TL_KWH,
            "unmet_cost": PENALTY_TL_KWH if self.sevk == "E" else diesel_cost_per_battery_kwh(),
            "days": DAYS, "eta_c": 0.95, "c_max": k["c_max"], "soc_min": k["soc_min"], "soc_max": k["soc_max"],
            "weather_margin": self.hava / 100.0,
        }


BASE = Scenario()


def all_scenarios() -> list[Scenario]:
    """Ek 3: dort faktorun iki duzeyinin tum birlesimleri (16 senaryo)."""
    return [Scenario(s, k, h, m) for s, k, h, m in itertools.product("EH", ("LFP", "NMC"), (10, 20), ("M0", "M+"))]
