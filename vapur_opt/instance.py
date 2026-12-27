"""Problem ornegi veri yapisi (oneri Ek 2'deki kumeler ve parametreler)."""
from __future__ import annotations

import itertools
import random
from dataclasses import dataclass, field, replace

from .senaryo import BATARYA_OMUR, OMUR_SONU_KAYBI, REEL_FAIZ, yaslanma_yili, yillik


@dataclass
class Trip:
    trip_id: str
    energy_kwh: float     # e_vs: seferin bataryadan cektigi enerji
    wait_h: float         # d_vs: seferden sonraki bekleme suresi (saat)
    wait_pier: str        # i(v,s): bekleme iskelesi
    varis_dk: int | None = None   # varis dakikasi; yalnizca unite paylasiminda gerekir
    otel_kwh: float = 0.0         # iskelede beklerken cekilen enerji; sarj varsa ayni anda karsilanir (oneri Ek 2'de yok)

    @property
    def bekleme(self) -> tuple[int, int]:
        """Iskelede beklenen [varis, kalkis) dakikalari."""
        return self.varis_dk, self.varis_dk + round(60 * self.wait_h)


@dataclass
class Vessel:
    vessel_id: str
    vessel_class: str     # k(v)
    trips: list[Trip]     # gunluk sefer zinciri, sirali
    pay: float = 1.0      # bu gunluk zincirin yilin gunleri icindeki payi (birden cok gun tipi birlikte cozulurken < 1)


@dataclass
class Gece:
    """Bir gun tipinin gecesi: gemi, uniteli iskelelerden yolu en az uzatanda geceler ve orada sarj olur."""
    sabah: dict[str, str]                                # gemi -> ertesi sabah zincirini devraldigi ayni siniftan gemi
    yol: dict[str, dict[str, tuple[float, float]]]       # gemi -> iskele -> (aksam gidis, sabah ilk kalkis iskelesine donus) kWh; yolu en az uzatandan
    saat: float                                          # bir iskelede gece sarja ayrilabilen sure


@dataclass
class Instance:
    piers: list[str]                       # I: aday sarj iskeleleri
    charger_kw: list[float]                # P_j
    charger_cost: list[float]              # c_ij (iskeleden bagimsiz alindi), TL/yil
    classes: list[str]                     # K
    vessels: list[Vessel]                  # V
    battery_levels_kwh: list[float]        # GA ve kesikli MILP icin batarya duzeyleri
    battery_cost_per_kwh: float            # c_B, TL/kWh-yil (yilliklandirilmis)
    elec_price: float                      # p, TL/kWh
    unmet_cost: float                      # c_u, TL/kWh (tam elektrikli: ceza, hibrit: dizel)
    days: int = 365                        # D
    eta_c: float = 0.95                    # sarj verimi
    c_max: float = 1.0                     # en yuksek sarj orani (1/saat)
    soc_min: float = 0.20
    soc_max: float = 0.90
    name: str = "ornek"
    notes: dict = field(default_factory=dict)
    battery_max_kwh: dict | None = None    # sinif basina fiziksel batarya ust siniri (yoksa sinirsiz)
    charger_adet: list[int] | None = None  # j seceneginde kac unite var; None: paylasim modelde yok (oneri Ek 2, kisit 4)
    gece_sarji: bool = False               # gun sonunda SoC_max'a tamamlama elektrigi de amaca girer (oneri Ek 2'de yok)
    filo: dict | None = None               # sinif basina batarya alinacak gemi; None: vessels sayilir (gun tipleri birlikteyken en kalabalik gun)
    gece: list[Gece] = field(default_factory=list)       # gun tipi basina bir gece; bos: her gemi gune dolu baslar (oneri Ek 2, kisit 7)
    gunluk_kwh: dict | None = None         # sinif basina bir geminin yil ortalamasi gunluk tuketimi; None: batarya omru hep BATARYA_OMUR
    faiz: float = REEL_FAIZ                # kisalan batarya omrunun yillik maliyetini hesaplamak icin

    def levels_for(self, k: str) -> list[float]:
        """k sinifi icin izin verilen batarya duzeyleri."""
        cap = (self.battery_max_kwh or {}).get(k)
        return [b for b in self.battery_levels_kwh if cap is None or b <= cap + 1e-9]

    def secenek(self, kw: float, adet: int = 1) -> int:
        """Unite gucu ve adedinin charger_kw icindeki sirasi."""
        return list(zip(self.charger_kw, self.charger_adet or [1] * len(self.charger_kw))).index((kw, adet))

    def n_k(self, k: str) -> int:
        return self.filo[k] if self.filo else sum(1 for v in self.vessels if v.vessel_class == k)

    def batarya_omru(self, k: str, kwh: float) -> float:
        """Bataryanin yenilenecegi yil: en cok BATARYA_OMUR, sinifin ortalama kullanimi yogunsa daha kisa."""
        if not self.gunluk_kwh or kwh <= 0:
            return BATARYA_OMUR
        return min(BATARYA_OMUR, yaslanma_yili(OMUR_SONU_KAYBI, self.gunluk_kwh[k] / kwh, self.days))

    def batarya_tl(self, k: str, kwh: float) -> float:
        """Siniftaki butun gemilerin yillik batarya maliyeti; battery_cost_per_kwh BATARYA_OMUR'a gore yilliklandirilmistir."""
        return self.battery_cost_per_kwh * self.n_k(k) * kwh * yillik(1, self.batarya_omru(k, kwh), self.faiz) / yillik(1, BATARYA_OMUR, self.faiz)

    @property
    def n_trips(self) -> int:
        return sum(len(v.trips) for v in self.vessels)


def gunluk_kullanim(inst: Instance) -> dict[str, float]:
    """Sinif basina bir geminin gunluk enerjisi (kWh), gun tiplerinin payiyla; gemiler donusumlu calisir, kullanim filoya esit dagilir."""
    return {k: float(sum(v.pay * sum(t.energy_kwh + t.otel_kwh for t in v.trips) for v in inst.vessels if v.vessel_class == k) / inst.n_k(k)) for k in inst.classes}


def paylasimli_ornek(inst: Instance, en_fazla_adet: int) -> Instance:
    """Bir iskeledeki gemilerin unitelerin toplam gucunu paylastigi ornek.

    Her j secenegi (unite gucu, adet) ciftidir. charger_kw gemi basina sinir olarak kalir; iskelenin toplam gucu charger_kw * charger_adet.
    """
    ciftler = list(itertools.product(range(len(inst.charger_kw)), range(1, en_fazla_adet + 1)))
    return replace(inst, charger_kw=[inst.charger_kw[j] for j, _ in ciftler], charger_cost=[n * inst.charger_cost[j] for j, n in ciftler],
                   charger_adet=[n for _, n in ciftler])


def toy_instance(seed: int = 7) -> Instance:
    """Yazilimi sinamak icin SENTETIK kucuk ag.

    Gercek veri degildir: 8 aday iskele, 2 gemi sinifi, 6 gemi. Gemiler iki
    iskele arasinda mekik seklinde calisir; iki aktarma iskelesi (A, B) birden
    fazla hatta ortaktir. Sefer enerjileri, 400 kW ortalama guc ve 20 dakika
    sefer suresi civarinda uretilmistir (oneri Ek 5 ornek hesabi).
    """
    rng = random.Random(seed)
    piers = ["A", "B", "C", "D", "E", "F", "G", "H"]
    # (hat, iskele1, iskele2, gemi sinifi, sefer suresi dk, gemi sayisi)
    lines = [
        ("H1", "A", "C", "buyuk", 20, 1),
        ("H2", "A", "D", "buyuk", 25, 1),
        ("H3", "B", "E", "buyuk", 18, 1),
        ("H4", "B", "F", "kucuk", 12, 1),
        ("H5", "A", "G", "kucuk", 15, 1),
        ("H6", "B", "H", "kucuk", 10, 1),
    ]
    mean_kw = {"buyuk": 400.0, "kucuk": 220.0}
    vessels: list[Vessel] = []
    for line, p1, p2, cls, dur_min, nv in lines:
        for vi in range(nv):
            trips = []
            n_trips = 14
            for s in range(n_trips):
                dep, arr = (p1, p2) if s % 2 == 0 else (p2, p1)
                dur_h = dur_min * rng.uniform(0.95, 1.10) / 60.0
                e = mean_kw[cls] * dur_h / 0.90            # suruş zinciri verimi 0.90
                # aktarma iskelelerinde (A, B) bekleme daha uzun
                wait_min = rng.uniform(12, 20) if arr in ("A", "B") else rng.uniform(5, 10)
                if s == n_trips - 1:
                    wait_min = 0.0                         # gunun son seferi
                trips.append(Trip(f"{line}-{vi}-{s:02d}", round(e, 2), wait_min / 60.0, arr))
            vessels.append(Vessel(f"{line}-v{vi}", cls, trips))
    return Instance(
        piers=piers,
        charger_kw=[500.0, 1000.0],
        charger_cost=[900_000.0, 1_500_000.0],
        classes=["buyuk", "kucuk"],
        vessels=vessels,
        battery_levels_kwh=[400, 600, 800, 1000, 1200, 1500, 1800, 2200, 2600, 3000],
        battery_cost_per_kwh=2_000.0,
        elec_price=3.0,
        unmet_cost=1_000.0,
        name="sentetik_8iskele_6gemi",
        notes={"uyari": "Maliyet ve enerji degerleri yer tutucudur, gercek veri degildir."},
    )
