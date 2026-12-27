"""Projedeki veri setlerinin katalogu: hangi sutun ne demek, gercek mi sentetik mi (panel "Veriler" sayfasi).

Etiketler docs/SENTETIK_VERI.md ozet tablosuyla aynidir. Setler yalnizca okunur; dosya yollari
bu modulde sabittir, istekten yol alinmaz.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

import pandas as pd

from . import ag, energy, iskele, senaryo, sentetik, tarife_tanim

GERCEK, SENTETIK, KARMA, HESAP = "gercek", "sentetik", "karma", "hesap"
SATIR = 100                       # sayfa basina satir
SONUC = ag.ROOT / "cikti" / "tarife_sentetik" / "sonuc_senaryo.csv"
YAYIN = ag.ROOT / "data" / "ham" / "gemi_yayin_degerleri.csv"
SINIF_AD = {"buyuk": "Büyük", "orta": "Orta", "kucuk": "Küçük"}
GUN_AD = {"hafta_ici": "Hafta içi", "cumartesi": "Cumartesi", "pazar": "Pazar"}
AG_AD = {"TUM_AG": "Tüm ağ", "HALIC": "Haliç", "ADALAR": "Adalar", "MERKEZ": "Merkez"}
VARIS_KAYNAGI = {
    "tarife": "Tarifede yazılı", "tarife_kalkis_eksi_1dk": "Sonraki kalkıştan 1 dk önce (varsayım)",
    "sentetik_od_medyan": "Aynı iskele çiftinin medyanı (sentetik)", "sentetik_mesafe_modeli": "Mesafe modeli (sentetik)",
    "sentetik_bos_seyir": "Boş seyir süresi (sentetik)",
}


@dataclass(frozen=True)
class Sutun:
    ad: str
    baslik: str                   # birim basliktadir
    basamak: int | None = None    # sayi sutununda ondalik basamak; metinde None
    kaynak: str | None = None     # karma setlerde sutunun kendi etiketi


@dataclass(frozen=True)
class VeriSeti:
    kimlik: str
    ad: str
    durum: str
    aciklama: str
    kaynak: str
    sutunlar: tuple[Sutun, ...]
    yukle: Callable[[], pd.DataFrame]


def _oku(ad: str) -> pd.DataFrame:
    return pd.read_csv(ag.DATA / ad)


@lru_cache(maxsize=1)
def _iskele_ad() -> dict[str, str]:
    d = _oku("iskeleler.csv")
    return dict(zip(d.pier_id, d.name))


def _evet(s: pd.Series) -> pd.Series:
    return s.map({True: "Evet", False: "Hayır"})


def _hat_ad(ad: str) -> str:
    """'Kadikoy - Besiktas' -> 'Kadıköy - Beşiktaş' (iskele tablosundaki yazimla)."""
    return " - ".join(re.sub(r"^[^(]+", lambda m: _iskele_ad().get(iskele.pier_id(m[0]), m[0].strip()) + " ", p).strip()
                      for p in ad.split(" - "))


@lru_cache(maxsize=1)
def _model():
    """Panelin acilista gosterdigi ornek: tum ag, hafta ici, temel senaryo."""
    return ag.build_instance(ag.load(), name="TUM_AG")


def _siniflar() -> pd.DataFrame:
    return pd.DataFrame([{
        "sinif": SINIF_AD[k], "gemi": _model().n_k(k), "yolcu": c.pax, "p_ref": c.p_ref_kw, "v_ref": c.v_ref_kn,
        "v_max": c.v_max_kn, "p_max": c.p_ref_kw * (c.v_max_kn / c.v_ref_kn) ** 3, "otel": c.hotel_kw, "ivme": c.accel_ms2,
        "batarya_ust": senaryo.BATTERY_MAX_KWH[k], "duzeyler": ", ".join(f"{b:g}" for b in _model().levels_for(k)),
    } for k, c in sentetik.SINIFLAR.items()])


def _gemiler() -> pd.DataFrame:
    inst, temel = _model(), _sonuc_ham().query("network == 'TUM_AG' and method == 'MILP' and scenario_id == @senaryo.BASE.code")
    batarya = json.loads(temel.iloc[0].battery_kwh_by_class)
    satir = []
    for v in inst.vessels:
        lg = [inst.notes["legs"][t.trip_id] for t in v.trips]
        satir.append({
            "gemi": v.vessel_id, "sinif": SINIF_AD[v.vessel_class], "yolcu": sentetik.SINIFLAR[v.vessel_class].pax,
            "hatlar": ", ".join(sorted({x["line_id"] for x in lg} - {"BOS"})),
            "ilk": _saat(lg[0]["dep_min"]), "son": _saat(lg[-1]["arr_min"]), "bacak": len(lg),
            "bos": sum(x["line_id"] == "BOS" for x in lg), "mil": sum(x["distance_nm"] for x in lg),
            "seyir_saat": sum(x["arr_min"] - x["dep_min"] for x in lg) / 60, "kwh": sum(t.energy_kwh + t.otel_kwh for t in v.trips),
            "batarya": batarya[v.vessel_class]})
    return pd.DataFrame(satir).sort_values("gemi", ignore_index=True)


def _saat(dk: float) -> str:
    return f"{int(dk) // 60 % 24:02d}:{int(dk) % 60:02d}"


def _iskeleler() -> pd.DataFrame:
    d = _oku("iskeleler.csv")
    return d.assign(charge_candidate=_evet(d.charge_candidate))


def _hatlar() -> pd.DataFrame:
    s = _oku("seferler.csv")
    satir = []
    for hat, (ad, sinif) in tarife_tanim.HATLAR.items():
        h = s[s.line_id == hat]
        n = h.groupby("day_type").run_id.nunique()
        satir.append({"hat": hat, "ad": _hat_ad(ad), "sinif": SINIF_AD[sinif],
                      "iskeleler": ", ".join(sorted((_iskele_ad()[i] for i in set(h.dep_pier_id) | set(h.arr_pier_id)), key=_anahtar)),
                      **{g: int(n.get(g, 0)) for g in GUN_AD}, "sayfa": ", ".join(str(x) for x in sorted(h.tariff_page.unique()))})
    return pd.DataFrame(satir)


def _seferler() -> pd.DataFrame:
    d = _oku("seferler.csv")
    return d.assign(line_name=d.line_name.map({a: _hat_ad(a) for a in d.line_name.unique()}), dep_pier_id=d.dep_pier_id.map(_iskele_ad()),
                    arr_pier_id=d.arr_pier_id.map(_iskele_ad()), day_type=d.day_type.map(GUN_AD), vessel_class=d.vessel_class.map(SINIF_AD),
                    arr_time_source=d.arr_time_source.map(VARIS_KAYNAGI))


def _mesafeler() -> pd.DataFrame:
    d = _oku("mesafe_matrisi_nm.csv").set_index("pier_id")
    return pd.DataFrame([{"a": _iskele_ad()[a], "b": _iskele_ad()[b], "nm": d.at[a, b]}
                         for i, a in enumerate(d.index) for b in d.columns[i + 1:]])


def _enerji() -> pd.DataFrame:
    d = _oku("sefer_enerji.csv")
    return d.assign(vessel_class=d.vessel_class.map(SINIF_AD), speed_capped=_evet(d.speed_capped))


def _zincir() -> pd.DataFrame:
    d = _oku("sefer_zinciri.csv")
    return d.assign(vessel_class=d.vessel_class.map(SINIF_AD), wait_pier_id=d.wait_pier_id.map(_iskele_ad()), day_type=d.day_type.map(GUN_AD),
                    source=d.source.map({"sentetik_acgozlu_FIFO": "Tarife seferi", "sentetik_bos_seyir": "Boş seyir"}))


def _bos() -> pd.DataFrame:
    d = _oku("bos_seyirler.csv")
    return d.assign(dep_pier_id=d.dep_pier_id.map(_iskele_ad()), arr_pier_id=d.arr_pier_id.map(_iskele_ad()),
                    vessel_class=d.vessel_class.map(SINIF_AD), day_type=d.day_type.map(GUN_AD))


def _parametreler() -> pd.DataFrame:
    def s(x: float) -> str:
        return f"{x:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",").replace(" ", ".")
    r = [("Şarj", f"{s(p)} kW ünite, yıllık maliyet", s(c), "TL/yıl", "Sentetik", f"Yatırım {senaryo.CHARGER_USD_KW:g} $/kW, {senaryo.CHARGER_OMUR} yıl ömür; Norled 2025 ihalesi ve şebeke payı varsayımı")
         for p, c in zip(senaryo.CHARGER_KW, senaryo.CHARGER_COST_TL_YR)]
    r.append(("Şarj", "Şarj verimi", s(_model().eta_c), "oran", "Sentetik", "Ellen feribotunda ölçülen değer (şebekeden 1739, bataryaya 1600 kWh)"))
    for ad, k in senaryo.KIMYA.items():
        r += [("Batarya, " + ad, "Birim maliyet", s(senaryo.BATTERY_COST_TL_KWH_YR[ad]), "TL/kWh-yıl", "Sentetik", f"Yatırım {k['usd_kwh']:g} $/kWh, en çok {senaryo.BATARYA_OMUR} yıl ömür (yoğun kullanımda daha kısa); Casco Bay Lines fizibilite çalışması, 2025"),
              ("Batarya, " + ad, "En yüksek şarj oranı", s(k["c_max"]), "1/saat", "Sentetik", "Varsayım; duyarlılığı Doğruluk sayfasında"),
              ("Batarya, " + ad, "Kullanılabilir doluluk", f"%{100 * k['soc_min']:g}–{100 * k['soc_max']:g}", "", "Sentetik", "Öneri Bölüm 2.4")]
    r += [("Enerji fiyatı", "Elektrik", s(senaryo.ELEC_PRICE_TL_KWH), "TL/kWh", "Sentetik", "Orta gerilim sanayi tarifesi, Nisan 2026"),
          ("Enerji fiyatı", "Deniz motorini", s(senaryo.DIESEL_PRICE_TL_L), "TL/L", "Sentetik", "Pompa fiyatından ÖTV ve KDV düşülerek hesaplandı, Aralık 2026"),
          ("Enerji fiyatı", "Hibritte karşılanamayan enerji (dizel)", s(senaryo.diesel_cost_per_battery_kwh()), "TL/kWh", "Sentetik", "Motorin fiyatından hesaplanır"),
          ("Enerji fiyatı", "Tam elektriklide karşılanamayan enerji cezası", s(senaryo.PENALTY_TL_KWH), "TL/kWh", "Sentetik", "Model cezası; duyarlılığı Doğruluk sayfasında"),
          ("İşletme", "Yıllık işletme günü", s(senaryo.DAYS), "gün", "Sentetik", "251 hafta içi, 52 cumartesi, 62 pazar ve tatil; bütün yıl kış tarifesi"),
          ("İşletme", "İki sefer arası en kısa bekleme", s(ag.Girdi().donus_dk), "dk", "Sentetik", "Gemi-sefer zinciri varsayımı"),
          ("İşletme", "Şarja bağlanma ve ayrılma süresi", s(ag.Girdi().baglanti_dk), "dk", "Sentetik", "Varsayım; her beklemeden düşülür"),
          ("İşletme", "En uzun boş seyir", s(ag.Girdi().bos_seyir_nm), "deniz mili", "Sentetik", "Gemi-sefer zinciri varsayımı"),
          ("Gece", "Bir iskelede gece şarja ayrılan süre", s(ag.Girdi().gece_saat), "saat", "Sentetik", "Varsayım"),
          ("Gece", "Gece boş seyrinin hızı", s(senaryo.GECE_HIZ_KN), "knot", "Sentetik", "Varsayım"),
          ("Enerji modeli", "Hız üssü n", s(ag.Girdi().us), "", "Sentetik", "Öneri Bölüm 2.3 başlangıç değeri"),
          ("Enerji modeli", "Sevk zinciri verimi", s(senaryo.DRIVETRAIN_EFF), "oran", "Sentetik", "Varsayım"),
          ("Enerji modeli", "Dizel motor verimi", s(senaryo.DIESEL_ENGINE_EFF), "oran", "Sentetik", "Varsayım"),
          ("Emisyon", "Şebeke, dağıtım hattı (2024)", s(energy.GRID_EF_DAGITIM), "kg CO₂/kWh", "Gerçek", "Enerji ve Tabii Kaynaklar Bakanlığı bilgi formu [13]"),
          ("Emisyon", "Şebeke, iletim hattı (2024)", s(energy.GRID_EF_ILETIM), "kg CO₂/kWh", "Gerçek", "Enerji ve Tabii Kaynaklar Bakanlığı bilgi formu [13]"),
          ("Emisyon", "Dizel", s(energy.DIESEL_CO2_T_PER_T), "t CO₂/t yakıt", "Gerçek", "IMO MEPC.364(79) [16]"),
          ("Emisyon", "Dizel alt ısıl değeri", s(energy.DIESEL_LHV_KJ_PER_KG), "kJ/kg", "Gerçek", "IMO MEPC.364(79) [16]")]
    return pd.DataFrame(r, columns=["grup", "ad", "deger", "birim", "durum", "kaynak"])


def _ais_sinama() -> pd.DataFrame:
    d = _oku("ais_dogrulama_sentetik.csv")
    return d.assign(vessel_class=d.vessel_class.map(SINIF_AD), **{c: _evet(d[c]) for c in ("gap_over_5min", "dep_berth_matched", "arr_berth_matched", "duration_suspicious")})


def _hucreler() -> pd.DataFrame:
    d = json.loads((ag.ROOT / "data" / "ara" / "tarife_hucreleri.json").read_text(encoding="utf-8"))
    return pd.DataFrame([{"sayfa": int(s), **h} for s, hs in d.items() for h in hs])


def _kml() -> pd.DataFrame:
    return pd.DataFrame(iskele.read_kml(ag.ROOT / "data" / "ham" / "sehir_hatlari_iskeleleri.kml"))


def _sonuc_ham() -> pd.DataFrame:
    return pd.read_csv(SONUC)


def _sonuclar() -> pd.DataFrame:
    d = _sonuc_ham()
    ad = _iskele_ad()

    def sarj(m) -> str:
        return ", ".join(f"{ad[i]} {kw.removesuffix('kW')}" for i, kw in (p.split(":") for p in str(m).split(";")) ) if isinstance(m, str) else ""
    return d.assign(network=d.network.map(AG_AD), charging_piers=d.charging_piers.map(sarj), cost_tl=d.cost_tl / 1e6,
                    battery_kwh_by_class=d.battery_kwh_by_class.map(lambda b: ", ".join(f"{SINIF_AD[k]} {v}" for k, v in json.loads(b).items())),
                    verified=_evet(d.verified))


S = Sutun
SETLER: dict[str, VeriSeti] = {v.kimlik: v for v in (
    VeriSeti("gemiler", "Gemiler", SENTETIK,
             "Tarifedeki hafta içi seferleri en az gemiyle karşılayan türetilmiş filo. Gerçek gemi adları ve eşleşmeleri değildir; "
             "gerçek filo yaklaşık 30 vapurdur.",
             "Tarifeden gemi-sefer zinciri kuralı (vapur_opt/zincir.py); batarya, temel senaryonun MILP çözümünden",
             (S("gemi", "Gemi"), S("sinif", "Sınıf"), S("yolcu", "Yolcu", 0), S("hatlar", "Hatlar"), S("ilk", "İlk kalkış"), S("son", "Son varış"),
              S("bacak", "Bacak", 0), S("bos", "Boş seyir", 0), S("mil", "Yol, deniz mili/gün", 1), S("seyir_saat", "Seyir, saat/gün", 1),
              S("kwh", "Enerji, kWh/gün", 0), S("batarya", "Batarya, kWh", 0)), _gemiler),
    VeriSeti("siniflar", "Gemi sınıfları", SENTETIK,
             "Üç gemi sınıfının teknik özellikleri. Büyük ve orta sınıfın gücü, Şehir Hatları'nın yayımladığı makine gücünün %85'ine ayarlandı; küçük sınıf ve otel yükü varsayımdır.",
             "vapur_opt/sentetik.py ve vapur_opt/senaryo.py",
             (S("sinif", "Sınıf"), S("gemi", "Gemi sayısı", 0), S("yolcu", "Yolcu", 0), S("p_ref", "Referans güç, kW", 0), S("v_ref", "Referans hız, kn", 0),
              S("v_max", "En yüksek hız, kn", 0), S("p_max", "En yüksek hızda güç, kW", 0), S("otel", "Otel yükü, kW", 0), S("ivme", "İvme, m/s²", 2),
              S("batarya_ust", "Batarya üst sınırı, kWh", 0), S("duzeyler", "Batarya düzeyleri, kWh")), _siniflar),
    VeriSeti("yayin", "Yayımlanan gemi bilgileri", GERCEK,
             "Şehir Hatları sitesindeki gemi sayfaları. Büyük ve orta sınıfın sevk gücü bu değerlere göre ayarlandı. "
             "Toplam güç, birimi yazılmamış değerler beygir sayılarak hesaplandı.",
             "sehirhatlari.istanbul/en/ships, erişim 23 Aralık 2026; data/ham/gemi_yayin_degerleri.csv",
             (S("gemi", "Gemi"), S("yapim_yili", "Yapım yılı"), S("boy_m", "Boy, m", 1), S("en_m", "En, m", 1), S("yolcu_yaz", "Yolcu, yaz", 0),
              S("yolcu_kis", "Yolcu, kış", 0), S("makine", "Makine"), S("guc_yayin", "Güç, sitede yazılan"), S("guc_kw", "Toplam güç, kW", 0),
              S("hiz_yayin", "Hız, sitede yazılan"), S("yakit_yayin", "Yakıt, sitede yazılan")),
             lambda: pd.read_csv(YAYIN)),
    VeriSeti("iskeleler", "İskeleler", GERCEK,
             "Aynı iskelenin yanaşma yerleri birleştirildi, koordinatların ortalaması alındı. Şarj adayı: kış tarifesinde kullanılan iskele.",
             "Şehir Hatları aktif iskeleler KML dosyası; kalkış sayısı kış tarifesinden",
             (S("name", "İskele"), S("group", "Bölge"), S("lat", "Enlem", 6), S("lon", "Boylam", 6), S("n_berths", "Yanaşma yeri", 0),
              S("weekday_departures", "Hafta içi kalkış/gün", 0), S("charge_candidate", "Şarj adayı")), _iskeleler),
    VeriSeti("hatlar", "Hatlar", KARMA, "Kapsamdaki 29 hat. Sefer sayıları tarifeden, gemi sınıfı elle atandı.", "Şehir Hatları kış tarifesi 2026-2027 (PDF)",
             (S("hat", "Hat", kaynak=GERCEK), S("ad", "Ad", kaynak=GERCEK), S("sinif", "Gemi sınıfı", kaynak=SENTETIK), S("iskeleler", "İskeleler", kaynak=GERCEK),
              S("hafta_ici", "Hafta içi sefer", 0, GERCEK), S("cumartesi", "Cumartesi sefer", 0, GERCEK), S("pazar", "Pazar sefer", 0, GERCEK),
              S("sayfa", "Tarife sayfası", kaynak=GERCEK)), _hatlar),
    VeriSeti("seferler", "Seferler", KARMA, "Her satır bir iskeleden diğerine giden bir bacaktır. Varış saatinin nereden geldiği son sütundadır.",
             "Şehir Hatları kış tarifesi 2026-2027 (PDF); data/islenmis/seferler.csv",
             (S("trip_id", "Bacak"), S("line_name", "Hat", kaynak=GERCEK), S("day_type", "Gün", kaynak=GERCEK), S("dep_pier_id", "Kalkış iskelesi", kaynak=GERCEK),
              S("arr_pier_id", "Varış iskelesi", kaynak=GERCEK), S("dep_time", "Kalkış", kaynak=GERCEK), S("arr_time", "Varış", kaynak=KARMA),
              S("distance_nm", "Mesafe, deniz mili", 2, KARMA), S("vessel_class", "Gemi sınıfı", kaynak=SENTETIK),
              S("arr_time_source", "Varış saatinin kaynağı")), _seferler),
    VeriSeti("mesafeler", "İskeleler arası mesafe", KARMA, "İBB'nin yayımladığı deniz ulaşım hattı çizgisi boyunca ölçüldü. Ortak hattı olmayan çiftlerde kuş uçuşu uzaklık 1,05–1,15 kıvrım katsayısıyla çarpıldı.",
             "İBB Açık Veri Portalı, Deniz Ulaşım Hatları Vektör Verisi; vapur_opt/iskele.py, data/islenmis/hat_mesafeleri.csv", (S("a", "İskele"), S("b", "İskele"), S("nm", "Mesafe, deniz mili", 2)), _mesafeler),
    VeriSeti("enerji", "Sefer enerjisi", SENTETIK, "Trapez hız profili ve P = P_ref (v/v_ref)³ ile hesaplandı. Kötü hava payı bu tabloda yoktur, senaryoda eklenir.",
             "vapur_opt/energy.py; data/islenmis/sefer_enerji.csv",
             (S("trip_id", "Bacak"), S("vessel_class", "Gemi sınıfı"), S("duration_min", "Süre, dk", 0), S("mean_speed_kn", "Ortalama hız, kn", 2),
              S("max_speed_kn", "Seyir hızı, kn", 2), S("mech_kwh", "Sevk, kWh", 1), S("hotel_kwh", "Otel yükü, kWh", 1), S("energy_kwh", "Bataryadan, kWh", 1),
              S("speed_capped", "Hız sınırında"), S("delay_min", "Tarifeye gecikme, dk", 2)), _enerji),
    VeriSeti("zincir", "Gemi-sefer zincirleri", SENTETIK,
             "Hangi gemi hangi seferi yapar. Bekleme, tarifedeki süredir; model şarj için bundan bağlanma süresini düşer.",
             "vapur_opt/zincir.py; data/islenmis/sefer_zinciri.csv",
             (S("vessel_id", "Gemi"), S("vessel_class", "Sınıf"), S("day_type", "Gün"), S("seq", "Sıra", 0), S("trip_id", "Bacak"), S("wait_pier_id", "Bekleme iskelesi"),
              S("wait_min", "Bekleme, dk", 0), S("source", "Tür")), _zincir),
    VeriSeti("bos", "Boş seyirler", SENTETIK, "Bir sonraki seferine yetişmek için yolcusuz giden gemiler.", "vapur_opt/zincir.py; data/islenmis/bos_seyirler.csv",
             (S("trip_id", "Bacak"), S("day_type", "Gün"), S("vessel_class", "Sınıf"), S("dep_pier_id", "Kalkış iskelesi"), S("arr_pier_id", "Varış iskelesi"),
              S("dep_time", "Kalkış"), S("arr_time", "Varış"), S("distance_nm", "Mesafe, deniz mili", 2)), _bos),
    VeriSeti("parametreler", "Maliyet ve katsayılar", KARMA, "Maliyetler yayımlanmış örneklerden ve varsayımlardan hesaplandı, teklif fiyatı değildir. Kaynakların ayrıntısı docs/SENTETIK_VERI.md dosyasındadır.",
             "vapur_opt/senaryo.py ve vapur_opt/energy.py",
             (S("grup", "Grup"), S("ad", "Parametre"), S("deger", "Değer"), S("birim", "Birim"), S("durum", "Gerçek / sentetik"), S("kaynak", "Kaynak")), _parametreler),
    VeriSeti("ais", "AIS kayıtları", SENTETIK, "AIS alıcısı kurulamadığı için üretilmiş kayıtlar. MMSI numaraları (990000xxx) gerçek gemilere ait değildir.",
             "vapur_opt/sentetik.py; data/islenmis/ais_kayit_sentetik.csv.gz",
             (S("mmsi", "MMSI"), S("timestamp_utc", "Zaman (UTC)"), S("lat", "Enlem", 6), S("lon", "Boylam", 6), S("sog_kn", "Yer hızı, kn", 2),
              S("cog_deg", "Rota, derece", 1)), lambda: _oku("ais_kayit_sentetik.csv.gz").astype({"mmsi": str})),
    VeriSeti("ais-sinama", "AIS işleme sınaması", SENTETIK, "Üretilen 300 seferin süresi, AIS işleme koduyla geri ölçüldü. Enerji modelinin değil, kodun sınamasıdır.",
             "scripts/veri_hazirla.py; data/islenmis/ais_dogrulama_sentetik.csv",
             (S("trip_id", "Bacak"), S("vessel_class", "Sınıf"), S("planned_min", "Tarife, dk", 0), S("true_min", "Üretilen, dk", 2), S("measured_min", "Ölçülen, dk", 2),
              S("outliers_removed", "Elenen aykırı mesaj", 0), S("gap_over_5min", "5 dk'yı aşan boşluk"), S("dep_berth_matched", "Kalkış iskelesi eşleşti"), S("arr_berth_matched", "Varış iskelesi eşleşti"),
              S("duration_suspicious", "Süre şüpheli")), _ais_sinama),
    VeriSeti("sonuclar", "Model sonuçları", HESAP, "Kayıtlı MILP ve genetik algoritma çözümleri. Girdileri sentetik olduğu için İstanbul için öneri değildir.",
             "scripts/model_calistir.py; cikti/tarife_sentetik/sonuc_senaryo.csv",
             (S("network", "Ağ"), S("scenario_id", "Senaryo"), S("method", "Yöntem"), S("run_id", "Çalıştırma", 0), S("cost_tl", "Maliyet, milyon TL/yıl", 1),
              S("gap_pct", "MILP'e fark, %", 2), S("electric_share_pct", "Elektrikli sefer, %", 2), S("sailing_share_pct", "Elektrikli gemi hareketi, %", 2), S("n_chargers", "Ünite", 0), S("battery_kwh_by_class", "Batarya, kWh"),
              S("co2_t", "CO₂ azaltımı, t/yıl", 0), S("runtime_s", "Süre, sn", 1), S("verified", "Kısıt denetimi geçti"), S("charging_piers", "Şarj iskeleleri, kW")), _sonuclar),
    VeriSeti("yanasma", "Yanaşma yerleri (ham)", GERCEK, "Kaynak dosyadaki 56 noktadan 54'ü; Kuruçeşme bağlama alanının iki noktası iskele olmadığı için okunmaz. Arabalı iskeleler modelde kullanılmaz.",
             "data/ham/sehir_hatlari_iskeleleri.kml", (S("name", "Ad"), S("group", "Grup"), S("lat", "Enlem", 6), S("lon", "Boylam", 6)), _kml),
    VeriSeti("hucreler", "Tarife hücreleri (ham)", GERCEK, "Tarife PDF'inden okunan saat ve boş (-) hücreleri ile sayfadaki konumları.",
             "data/ara/tarife_hucreleri.json", (S("sayfa", "Sayfa", 0), S("t", "Hücre"), S("x", "x, punto", 1), S("y", "y, punto", 1)), _hucreler),
)}


@lru_cache(maxsize=None)
def _tablo(kimlik: str) -> pd.DataFrame:
    v = SETLER[kimlik]
    return v.yukle()[[s.ad for s in v.sutunlar]]


_ASCII = str.maketrans("çğıöşü", "cgiosu")
_SIRA = str.maketrans({"ç": "c~", "ğ": "g~", "ı": "h~", "ö": "o~", "ş": "s~", "ü": "u~"})


def _kucuk(x) -> str:
    return str(x).replace("İ", "i").replace("I", "ı").lower()


def _anahtar(x) -> str:
    """Turk alfabesine gore siralama anahtari."""
    return _kucuk(x).translate(_SIRA)


@lru_cache(maxsize=None)
def _arama_metni(kimlik: str) -> pd.Series:
    d = _tablo(kimlik)
    metin = [s.ad for s in SETLER[kimlik].sutunlar if s.basamak is None]
    return d[metin].fillna("").astype(str).agg(" ".join, axis=1).map(lambda x: _kucuk(x).translate(_ASCII))


def liste() -> list[dict]:
    return [{"id": v.kimlik, "ad": v.ad, "durum": v.durum, "satir": len(_tablo(v.kimlik))} for v in SETLER.values()]


def sayfa(v: VeriSeti, ara: str = "", sirala: str = "", azalan: bool = False, no: int = 0) -> dict:
    d = _tablo(v.kimlik)
    for kelime in _kucuk(ara).translate(_ASCII).split():
        d = d[_arama_metni(v.kimlik).loc[d.index].str.contains(kelime, regex=False)]
    if sirala:
        metin = next(s.basamak is None for s in v.sutunlar if s.ad == sirala)
        d = d.sort_values(sirala, ascending=not azalan, kind="stable", key=(lambda s: s.map(_anahtar)) if metin else None)
    p = d.iloc[no * SATIR:(no + 1) * SATIR]
    return {
        "id": v.kimlik, "ad": v.ad, "durum": v.durum, "aciklama": v.aciklama, "kaynak": v.kaynak,
        "sutunlar": [{"ad": s.ad, "baslik": s.baslik, "basamak": s.basamak, "kaynak": s.kaynak} for s in v.sutunlar],
        "toplam": len(d), "sayfa": no, "sayfa_satir": SATIR,
        "satirlar": json.loads(p.to_json(orient="values", force_ascii=False, double_precision=6)), "sira": [int(i) for i in p.index],
    }


def csv_metni(v: VeriSeti) -> bytes:
    """Turkce Excel'in dogrudan actigi bicim: noktali virgul, ondalik virgul, BOM'lu UTF-8."""
    return _tablo(v.kimlik).round(6).rename(columns={s.ad: s.baslik for s in v.sutunlar}).to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
