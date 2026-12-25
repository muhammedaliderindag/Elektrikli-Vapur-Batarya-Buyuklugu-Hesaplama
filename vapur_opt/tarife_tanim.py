"""Kis tarifesi (7 Eylul 2026 - 27 Haziran 2027) PDF tablolarinin elle yazilmis tanimlari.

Her tablo icin: sayfa, satirlarin y araligi (PDF birimi), sutunlarin x merkezleri ve
bu sutunlarin hangi iskelenin KALKIS (K) ya da VARIS (V) saati oldugu, gecerli gun
tipleri ve dipnot kurallari verilir. Sutun basliklari PDF'te cogunlukla dondurulmus
ya da cift basilmis oldugundan otomatik okunamaz; basliklar sayfa goruntulerinden
tek tek okunup buraya yazilmistir.

Kipler:
  "satir": tablonun her satiri bir seferdir; dolu hucreler sefer boyunca ugranan
           iskelelerdir (orn. Kabatas-Adalar).
  "cift" : iki iskeleli hatlarda her sutun bir iskeleden digerine kalkislari listeler,
           satirlar arasinda iliski yoktur (orn. Kadikoy-Kabatas).
  "elle" : PDF duzeni belirsiz oldugu icin seferler sayfa goruntusunden elle yazilmistir.

Kapsam disi birakilan tablolar KAPSAM_DISI listesindedir.
"""
from __future__ import annotations

HI, CTS, PZR = "hafta_ici", "cumartesi", "pazar"
HER_GUN = (HI, CTS, PZR)

# Dipnot kurallari: "degil" -> bu gunlerde yapilmaz; "sadece" -> yalnizca bu gunlerde yapilir.
PZR_YOK = {"degil": (PZR,)}
CTS_PZR_YOK = {"degil": (CTS, PZR)}
SADECE_PZR = {"sadece": (PZR,)}
SADECE_HS = {"sadece": (CTS, PZR)}
CTS_YOK = {"degil": (CTS,)}

# Hat sinifi (gemi sinifi) ve hat adlari. Sinif atamasi SENTETIKTIR (bkz. docs/SENTETIK_VERI.md).
HATLAR = {
    "H01": ("Kadikoy - Karakoy - Eminonu", "buyuk"),
    "H02": ("Uskudar - Karakoy - Eminonu", "buyuk"),
    "H03": ("Kadikoy - Besiktas", "buyuk"),
    "H04": ("Kadikoy - Karakoy - Besiktas (gece)", "buyuk"),
    "H05": ("Kadikoy - Kabatas", "buyuk"),
    "H06": ("Kadikoy - Uskudar - Ortakoy", "orta"),
    "H07": ("Kadikoy - Sariyer", "buyuk"),
    "H08": ("Beykoz - Sariyer", "kucuk"),
    "H09": ("Kabatas - Adalar", "buyuk"),
    "H10": ("Adalar - Besiktas", "buyuk"),
    "H11": ("Maltepe - Buyukada - Heybeliada - Burgazada - Kinaliada", "buyuk"),
    "H12": ("Bostanci - Adalar Ring", "buyuk"),
    "H13": ("Bostanci - Moda - Karakoy - Kabatas", "buyuk"),
    "H14": ("Buyukada - Sedef Adasi", "kucuk"),
    "H15": ("Bogaz Hatti", "buyuk"),
    "H16": ("Rumeli Kavagi - Eminonu", "buyuk"),
    "H17": ("Ortakoy - Besiktas - Eminonu", "orta"),
    "H18": ("Kucuksu - Besiktas - Kabatas", "kucuk"),
    "H19": ("Kucuksu - Istinye", "kucuk"),
    "H20": ("Uskudar - Asiyan", "kucuk"),
    "H21": ("Asiyan - Anadolu Hisari - Kucuksu Ring", "kucuk"),
    "H22": ("Anadolu Kavagi - Rumeli Kavagi - Sariyer", "kucuk"),
    "H23": ("Anadolu Kavagi - Uskudar", "orta"),
    "H24": ("Uskudar - Halic", "orta"),
    "H25": ("Besiktas - Halic", "orta"),
    "H26": ("Cengelkoy - Kuzguncuk - Besiktas - Kabatas", "orta"),
    "H27": ("Kadikoy - Halic", "orta"),
    "H28": ("Cengelkoy - Istinye Ring", "orta"),
    "H29": ("Bebek - Emirgan", "kucuk"),
}

KAPSAM_DISI = [
    {"sayfa": 18, "hat": "Tuzla - Pendik - Buyukada",
     "neden": "Tuzla ve Pendik iskeleleri aktif iskele listesinde (KML) yok; seferler IDO iskelelerinden yapilir."},
    {"sayfa": 35, "hat": "Bogaz Turlari",
     "neden": "Turistik tur seferleri; duzenli yolcu tasimaciligi degil."},
    {"sayfa": 37, "hat": "Istinye - Cubuklu",
     "neden": "Arabali vapur (feribot) hatti; feribotlar proje kapsami disinda."},
]


def _c(x, pier, kind="K"):
    return (x, pier, kind)


BOGAZ_GIDIS_20 = ["EMINONU", "KABATAS", "BESIKTAS", "ORTAKOY", "USKUDAR", "KUZGUNCUK", "BEYLERBEYI",
                  "CENGELKOY", "BEBEK", "KANDILLI", "KUCUKSU"]
BOGAZ_GIDIS_21 = ["ANADOLUHISARI", "KANLICA", "EMIRGAN", "ISTINYE", "CUBUKLU", "PASABAHCE", "BEYKOZ", "SARIYER"]
BOGAZ_GELIS_20 = ["SARIYER", "BEYKOZ", "PASABAHCE", "CUBUKLU", "ISTINYE", "EMIRGAN", "KANLICA", "ANADOLUHISARI",
                  "KUCUKSU", "KANDILLI", "BEBEK"]
BOGAZ_GELIS_21 = ["CENGELKOY", "BEYLERBEYI", "KUZGUNCUK", "USKUDAR", "ORTAKOY", "BESIKTAS", "KABATAS", "EMINONU"]
X20 = [60, 76, 92, 108, 124, 140, 156, 172, 188, 204, 224]
X21 = [24, 40, 56, 72, 88, 108, 124, 140]


def _bogaz(ys, gidis, days):
    p20 = BOGAZ_GIDIS_20 if gidis else BOGAZ_GELIS_20
    p21 = BOGAZ_GIDIS_21 if gidis else BOGAZ_GELIS_21
    return {"hat": "H15", "kip": "satir", "sayfalar": [20, 21], "y": ys, "gunler": days,
            "gruplar": [[(20, x, p, "K") for x, p in zip(X20, p20)] + [(21, x, p, "K") for x, p in zip(X21, p21)]]}


ADA_GIDIS = ["KABATAS", "EMINONU", "KADIKOY", "KINALIADA", "BURGAZADA", "HEYBELIADA", "BUYUKADA"]
ADA_DONUS = ["BOSTANCI", "BUYUKADA", "HEYBELIADA", "BURGAZADA", "KINALIADA"]

TABLOLAR = [
    # s.4 Kadikoy-Karakoy-Eminonu: iki alt sutun grubu; Eminonu'den kalkan gemi Kadikoy'e doner.
    {"hat": "H01", "kip": "satir", "sayfa": 4, "y": (55, 320), "gunler": HER_GUN, "donus": "KADIKOY",
     "dipnot": {"*": CTS_PZR_YOK, "**": PZR_YOK},
     "gruplar": [[_c(56, "KADIKOY"), _c(108, "KARAKOY"), _c(160, "EMINONU")],
                 [_c(80, "KADIKOY"), _c(132, "KARAKOY"), _c(188, "EMINONU")]]},
    {"hat": "H02", "kip": "satir", "sayfa": 5, "y": (70, 315), "gunler": HER_GUN, "donus": "USKUDAR",
     "dipnot": {"*": PZR_YOK},
     "gruplar": [[_c(50, "USKUDAR"), _c(108, "KARAKOY"), _c(164, "EMINONU")],
                 [_c(80, "USKUDAR"), _c(136, "KARAKOY"), _c(192, "EMINONU")]]},
    {"hat": "H03", "kip": "cift", "sayfa": 6, "y": (70, 195), "gunler": HER_GUN,
     "dipnot": {"*": CTS_PZR_YOK, "**": PZR_YOK},
     "sutunlar": [(48, "KADIKOY", "BESIKTAS"), (76, "KADIKOY", "BESIKTAS"), (104, "KADIKOY", "BESIKTAS"),
                  (132, "BESIKTAS", "KADIKOY"), (160, "BESIKTAS", "KADIKOY"), (184, "BESIKTAS", "KADIKOY")]},
    # Gece seferleri: Cuma->Cumartesi ve Cumartesi->Pazar geceleri; onceki gunun hizmet gunune yazilir.
    # Cumayi cumartesiye ve cumartesiyi pazara baglayan geceler. Cuma gecesi, 251 hafta ici gununun hepsine
    # yazilmasin diye pazar tipinde tutulur (yilda 104 yerine 114 gece). Besiktas sutunu kalkistir; gemi Kadikoy'e doner.
    {"hat": "H04", "kip": "satir", "sayfa": 6, "y": (255, 315), "gunler": (CTS, PZR), "gece": True, "donus": "KADIKOY",
     "gruplar": [[_c(64, "KADIKOY"), _c(116, "KARAKOY"), _c(172, "BESIKTAS")]]},
    {"hat": "H05", "kip": "cift", "sayfa": 7, "y": (120, 270),
     "sutunlar": [(52, "KADIKOY", "KABATAS", (HI,)), (76, "KABATAS", "KADIKOY", (HI,)),
                  (108, "KADIKOY", "KABATAS", (CTS,)), (136, "KABATAS", "KADIKOY", (CTS,)),
                  (164, "KADIKOY", "KABATAS", (PZR,)), (192, "KABATAS", "KADIKOY", (PZR,))]},
    {"hat": "H06", "kip": "satir", "sayfa": 8, "y": (100, 175), "gunler": (HI,),
     "gruplar": [[_c(64, "KADIKOY"), _c(124, "USKUDAR"), _c(176, "ORTAKOY", "V")]]},
    {"hat": "H06", "kip": "satir", "sayfa": 8, "y": (220, 285), "gunler": (CTS, PZR),
     "gruplar": [[_c(64, "KADIKOY"), _c(124, "USKUDAR"), _c(176, "ORTAKOY", "V")]]},
    {"hat": "H06", "kip": "satir", "sayfa": 9, "y": (100, 175), "gunler": (HI,),
     "gruplar": [[_c(64, "ORTAKOY"), _c(124, "USKUDAR"), _c(176, "KADIKOY", "V")]]},
    {"hat": "H06", "kip": "satir", "sayfa": 9, "y": (220, 285), "gunler": (CTS, PZR),
     "gruplar": [[_c(64, "ORTAKOY"), _c(124, "USKUDAR"), _c(176, "KADIKOY", "V")]]},
    {"hat": "H07", "kip": "satir", "sayfa": 10, "y": (70, 80), "gunler": (HI,),
     "gruplar": [[_c(52, "KADIKOY"), _c(96, "BESIKTAS"), _c(140, "ISTINYE", "V"), _c(184, "SARIYER", "V")]]},
    {"hat": "H07", "kip": "satir", "sayfa": 10, "y": (94, 104), "gunler": (HI,),
     "gruplar": [[_c(52, "SARIYER"), _c(96, "ISTINYE"), _c(140, "BESIKTAS", "V"), _c(184, "KADIKOY", "V")]]},
    {"hat": "H08", "kip": "cift", "sayfa": 10, "y": (155, 320), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "sutunlar": [(76, "BEYKOZ", "SARIYER"), (160, "SARIYER", "BEYKOZ")]},
    {"hat": "H09", "kip": "satir", "sayfa": 12, "y": (85, 185), "gunler": (HI, CTS),
     "gruplar": [[_c(x, p) for x, p in zip([44, 66, 88, 112, 134, 156, 178], ADA_GIDIS)] + [_c(200, "BOSTANCI", "V")]]},
    {"hat": "H09", "kip": "satir", "sayfa": 12, "y": (215, 315), "gunler": (HI, CTS),
     "gruplar": [[_c(x, p) for x, p in zip([44, 66, 88, 110, 133], ADA_DONUS)]
                 + [_c(155, "KADIKOY", "V"), _c(176, "EMINONU", "V"), _c(199, "KABATAS", "V")]]},
    {"hat": "H09", "kip": "satir", "sayfa": 13, "y": (88, 185), "gunler": (PZR,),
     "gruplar": [[_c(x, p) for x, p in zip([47, 68, 90, 112, 133, 154, 174], ADA_GIDIS)] + [_c(196, "BOSTANCI", "V")]]},
    {"hat": "H09", "kip": "satir", "sayfa": 13, "y": (218, 315), "gunler": (PZR,),
     "gruplar": [[_c(x, p) for x, p in zip([48, 68, 90, 111, 132], ADA_DONUS)]
                 + [_c(153, "KADIKOY", "V"), _c(174, "EMINONU", "V"), _c(195, "KABATAS", "V")]]},
]

_ADA_BES_1 = [[_c(48, "BUYUKADA"), _c(76, "HEYBELIADA"), _c(108, "BURGAZADA"), _c(136, "KINALIADA"),
               _c(166, "KADIKOY", "V"), _c(196, "BESIKTAS", "V")]]
_ADA_BES_2 = [[_c(48, "BESIKTAS"), _c(88, "KINALIADA"), _c(120, "BURGAZADA"), _c(156, "HEYBELIADA"),
               _c(192, "BUYUKADA", "V")]]
_MAL_1 = [[_c(52, "MALTEPE"), _c(88, "BUYUKADA"), _c(124, "HEYBELIADA"), _c(156, "BURGAZADA"),
           _c(192, "KINALIADA", "V")]]
_MAL_2 = [[_c(52, "KINALIADA"), _c(88, "BURGAZADA"), _c(124, "HEYBELIADA"), _c(156, "BUYUKADA"),
           _c(192, "MALTEPE", "V")]]
_BOS_1 = [[_c(44, "BOSTANCI"), _c(76, "KINALIADA"), _c(104, "BURGAZADA"), _c(136, "HEYBELIADA"),
           _c(168, "BUYUKADA"), _c(200, "BOSTANCI", "V")]]
_BOS_2 = [[_c(44, "BOSTANCI"), _c(76, "BUYUKADA"), _c(104, "HEYBELIADA"), _c(136, "BURGAZADA"),
           _c(168, "KINALIADA"), _c(200, "BOSTANCI", "V")]]

TABLOLAR += [
    {"hat": "H10", "kip": "satir", "sayfa": 14, "y": (105, 135), "gunler": (HI, CTS), "gruplar": _ADA_BES_1},
    {"hat": "H10", "kip": "satir", "sayfa": 14, "y": (150, 178), "gunler": (HI, CTS), "gruplar": _ADA_BES_2},
    {"hat": "H10", "kip": "satir", "sayfa": 14, "y": (220, 248), "gunler": (PZR,), "gruplar": _ADA_BES_1},
    {"hat": "H10", "kip": "satir", "sayfa": 14, "y": (264, 292), "gunler": (PZR,), "gruplar": _ADA_BES_2},
    {"hat": "H11", "kip": "satir", "sayfa": 15, "y": (100, 192), "gunler": HER_GUN, "dipnot": {"*": PZR_YOK},
     "gruplar": _MAL_1},
    {"hat": "H11", "kip": "satir", "sayfa": 15, "y": (203, 295), "gunler": HER_GUN, "dipnot": {"*": PZR_YOK},
     "gruplar": _MAL_2},
    {"hat": "H12", "kip": "satir", "sayfa": 16, "y": (80, 125), "gunler": (HI, CTS), "gruplar": _BOS_1},
    {"hat": "H12", "kip": "satir", "sayfa": 16, "y": (138, 178), "gunler": (HI, CTS), "gruplar": _BOS_2},
    {"hat": "H12", "kip": "satir", "sayfa": 16, "y": (223, 268), "gunler": (PZR,), "gruplar": _BOS_1},
    {"hat": "H12", "kip": "satir", "sayfa": 16, "y": (280, 320), "gunler": (PZR,), "gruplar": _BOS_2},
    {"hat": "H13", "kip": "satir", "sayfa": 17, "y": (90, 140), "gunler": (HI,),
     "gruplar": [[_c(56, "BOSTANCI"), _c(100, "MODA"), _c(144, "KARAKOY"), _c(184, "KABATAS", "V")]]},
    {"hat": "H13", "kip": "satir", "sayfa": 17, "y": (150, 200), "gunler": (HI,),
     "gruplar": [[_c(56, "KABATAS"), _c(100, "KARAKOY"), _c(144, "MODA"), _c(184, "BOSTANCI", "V")]]},
    {"hat": "H13", "kip": "satir", "sayfa": 17, "y": (238, 266), "gunler": (CTS, PZR),
     "gruplar": [[_c(64, "BOSTANCI"), _c(120, "MODA"), _c(180, "KABATAS", "V")]]},
    {"hat": "H13", "kip": "satir", "sayfa": 17, "y": (276, 304), "gunler": (CTS, PZR),
     "gruplar": [[_c(64, "KABATAS"), _c(120, "MODA"), _c(180, "BOSTANCI", "V")]]},
    {"hat": "H14", "kip": "satir", "sayfa": 18, "y": (86, 96), "gunler": (HI, CTS),
     "gruplar": [[_c(77, "SEDEFADASI"), _c(164, "BUYUKADA", "V")]]},
    {"hat": "H14", "kip": "satir", "sayfa": 18, "y": (109, 119), "gunler": (HI, CTS),
     "gruplar": [[_c(77, "BUYUKADA"), _c(164, "SEDEFADASI", "V")]]},
    {"hat": "H14", "kip": "satir", "sayfa": 18, "y": (164, 174), "gunler": (PZR,),
     "gruplar": [[_c(77, "SEDEFADASI"), _c(164, "BUYUKADA", "V")]]},
    {"hat": "H14", "kip": "satir", "sayfa": 18, "y": (187, 197), "gunler": (PZR,),
     "gruplar": [[_c(77, "BUYUKADA"), _c(164, "SEDEFADASI", "V")]]},
    # Bogaz Hatti: sayfa 20 ve 21 ayni satirlarin devamidir (yan yana iki sayfa).
    _bogaz((82, 153), True, (HI,)), _bogaz((153, 165), True, (CTS,)), _bogaz((165, 172), True, (PZR,)),
    _bogaz((204, 275), False, (HI,)), _bogaz((275, 292), False, (CTS,)), _bogaz((292, 300), False, (PZR,)),
    {"hat": "H16", "kip": "satir", "sayfa": 22, "y": (100, 176), "gunler": HER_GUN,
     "gruplar": [[_c(x, p) for x, p in zip([48, 68, 84, 104, 120, 140, 160, 176],
                                           ["RUMELIKAVAGI", "SARIYER", "BUYUKDERE", "ISTINYE", "EMIRGAN", "BEBEK",
                                            "ORTAKOY", "BESIKTAS"])] + [_c(196, "EMINONU", "V")]]},
    {"hat": "H16", "kip": "satir", "sayfa": 22, "y": (236, 312), "gunler": HER_GUN,
     "gruplar": [[_c(x, p) for x, p in zip([48, 68, 84, 104, 122, 140, 160, 176],
                                           ["EMINONU", "BESIKTAS", "ORTAKOY", "BEBEK", "EMIRGAN", "ISTINYE",
                                            "BUYUKDERE", "SARIYER"])] + [_c(196, "RUMELIKAVAGI", "V")]]},
    {"hat": "H17", "kip": "satir", "sayfa": 23, "y": (110, 175), "gunler": HER_GUN, "dipnot": {"*": SADECE_HS},
     "gruplar": [[_c(64, "ORTAKOY"), _c(120, "BESIKTAS"), _c(180, "EMINONU", "V")]]},
    {"hat": "H17", "kip": "satir", "sayfa": 23, "y": (213, 278), "gunler": HER_GUN, "dipnot": {"*": SADECE_HS},
     "gruplar": [[_c(64, "EMINONU"), _c(120, "BESIKTAS"), _c(180, "ORTAKOY", "V")]]},
    # s.24 Kucuksu-Besiktas-Kabatas: sutun sirasi ile saat sirasi uyusmuyor; seferler elle yazildi.
    {"hat": "H18", "kip": "elle", "sayfa": 24, "gunler": (HI,), "seferler": [
        [("KANLICA", "07:20", "K"), ("KUCUKSU", "07:30", "K"), ("BESIKTAS", "07:55", "K"), ("KABATAS", "08:00", "V")],
        [("KUCUKSU", "08:35", "K"), ("BESIKTAS", None, "K"), ("KABATAS", None, "V")],
        [("KABATAS", "18:30", "K"), ("BESIKTAS", "18:40", "K"), ("KUCUKSU", None, "V")],
        [("KUCUKSU", "19:10", "K"), ("BESIKTAS", None, "K"), ("KABATAS", None, "V")],
        [("KABATAS", "19:45", "K"), ("BESIKTAS", "19:55", "K"), ("KUCUKSU", None, "V")],
    ], "kaynak_saat": 11},
    {"hat": "H19", "kip": "cift", "sayfa": 24, "y": (105, 168), "gunler": (HI,),
     "sutunlar": [(84, "KUCUKSU", "ISTINYE"), (156, "ISTINYE", "KUCUKSU")]},
    {"hat": "H20", "kip": "cift", "sayfa": 24, "y": (212, 340),
     "sutunlar": [(68, "USKUDAR", "ASIYAN", (HI, CTS)), (104, "ASIYAN", "USKUDAR", (HI, CTS)),
                  (140, "USKUDAR", "ASIYAN", (PZR,)), (176, "ASIYAN", "USKUDAR", (PZR,))]},
    {"hat": "H21", "kip": "satir", "sayfa": 25, "y": (72, 320), "gunler": HER_GUN,
     "gruplar": [[_c(52, "ASIYAN"), _c(100, "ANADOLUHISARI"), _c(144, "KUCUKSU"), _c(188, "ASIYAN", "V")]]},
    {"hat": "H22", "kip": "satir", "sayfa": 26, "y": (78, 194), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(76, "ANADOLUKAVAGI"), _c(120, "RUMELIKAVAGI"), _c(168, "SARIYER", "V")]]},
    {"hat": "H22", "kip": "satir", "sayfa": 26, "y": (200, 310), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(76, "SARIYER"), _c(120, "RUMELIKAVAGI"), _c(168, "ANADOLUKAVAGI", "V")]]},
    {"hat": "H23", "kip": "satir", "sayfa": 28, "y": (137, 195), "gunler": HER_GUN,
     "gruplar": [[_c(x, p) for x, p in zip([32, 56, 76, 100, 120, 144, 164, 188],
                                           ["ANADOLUKAVAGI", "BEYKOZ", "PASABAHCE", "CUBUKLU", "KANLICA",
                                            "ANADOLUHISARI", "CENGELKOY", "BEYLERBEYI"])] + [_c(208, "USKUDAR", "V")]]},
    {"hat": "H23", "kip": "satir", "sayfa": 28, "y": (237, 293), "gunler": HER_GUN,
     "gruplar": [[_c(x, p) for x, p in zip([32, 56, 76, 100, 120, 144, 164, 188],
                                           ["USKUDAR", "BEYLERBEYI", "CENGELKOY", "ANADOLUHISARI", "KANLICA",
                                            "CUBUKLU", "PASABAHCE", "BEYKOZ"])] + [_c(208, "ANADOLUKAVAGI", "V")]]},
    {"hat": "H24", "kip": "satir", "sayfa": 29, "y": (105, 312), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([41, 62, 81, 102, 121, 141, 161, 181],
                                           ["EYUPSULTAN", "SUTLUCE", "AYVANSARAY", "HASKOY", "BALAT", "FENER",
                                            "KASIMPASA", "KARAKOY"])] + [_c(201, "USKUDAR", "V")]]},
    {"hat": "H24", "kip": "satir", "sayfa": 30, "y": (105, 312), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([41, 62, 81, 102, 121, 141, 161, 181],
                                           ["USKUDAR", "KARAKOY", "KASIMPASA", "FENER", "BALAT", "HASKOY",
                                            "AYVANSARAY", "SUTLUCE"])] + [_c(201, "EYUPSULTAN", "V")]]},
    {"hat": "H25", "kip": "satir", "sayfa": 31, "y": (90, 136), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([44, 68, 96, 120, 148, 172],
                                           ["BESIKTAS", "KABATAS", "KARAKOY", "KASIMPASA", "HASKOY", "SUTLUCE"])]
                 + [_c(200, "EYUPSULTAN", "V")]]},
    {"hat": "H25", "kip": "satir", "sayfa": 31, "y": (140, 182), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([44, 68, 96, 120, 148, 172],
                                           ["EYUPSULTAN", "SUTLUCE", "HASKOY", "KASIMPASA", "KARAKOY", "KABATAS"])]
                 + [_c(200, "BESIKTAS", "V")]]},
    {"hat": "H26", "kip": "satir", "sayfa": 31, "y": (228, 262), "gunler": HER_GUN, "dipnot": {"*": PZR_YOK},
     "gruplar": [[_c(44, "CENGELKOY"), _c(88, "KUZGUNCUK"), _c(132, "BESIKTAS"), _c(180, "KABATAS", "V")],
                 [_c(64, "CENGELKOY"), _c(108, "KUZGUNCUK"), _c(153, "BESIKTAS"), _c(200, "KABATAS", "V")]]},
    {"hat": "H26", "kip": "satir", "sayfa": 31, "y": (268, 304), "gunler": HER_GUN, "dipnot": {"*": PZR_YOK},
     "gruplar": [[_c(44, "KABATAS"), _c(88, "BESIKTAS"), _c(132, "KUZGUNCUK"), _c(180, "CENGELKOY", "V")],
                 [_c(64, "KABATAS"), _c(108, "BESIKTAS"), _c(153, "KUZGUNCUK"), _c(200, "CENGELKOY", "V")]]},
    {"hat": "H27", "kip": "satir", "sayfa": 32, "y": (60, 190), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([48, 77, 107, 136, 165],
                                           ["KADIKOY", "KASIMPASA", "FENER", "HASKOY", "SUTLUCE"])]
                 + [_c(194, "EYUPSULTAN", "V")]]},
    {"hat": "H27", "kip": "satir", "sayfa": 32, "y": (200, 322), "gunler": HER_GUN,
     "dipnot": {"*": PZR_YOK, "**": SADECE_PZR},
     "gruplar": [[_c(x, p) for x, p in zip([48, 77, 107, 136, 165],
                                           ["EYUPSULTAN", "SUTLUCE", "HASKOY", "FENER", "KASIMPASA"])]
                 + [_c(194, "KADIKOY", "V")]]},
    {"hat": "H28", "kip": "satir", "sayfa": 33, "y": (115, 172), "gunler": (HI, CTS), "dipnot": {"*": CTS_YOK},
     "gruplar": [[_c(x, p) for x, p in zip([56, 79, 100, 123, 144, 165],
                                           ["CENGELKOY", "BEBEK", "KANDILLI", "ANADOLUHISARI", "KANLICA", "EMIRGAN"])]
                 + [_c(188, "ISTINYE", "V")]]},
    {"hat": "H28", "kip": "satir", "sayfa": 33, "y": (247, 304), "gunler": (HI, CTS), "dipnot": {"*": CTS_YOK},
     "gruplar": [[_c(x, p) for x, p in zip([56, 77, 100, 121, 144, 164],
                                           ["ISTINYE", "EMIRGAN", "KANLICA", "ANADOLUHISARI", "KANDILLI", "BEBEK"])]
                 + [_c(187, "CENGELKOY", "V")]]},
    {"hat": "H29", "kip": "satir", "sayfa": 34, "y": (85, 170), "gunler": (PZR,),
     "gruplar": [[_c(57, "BEBEK"), _c(100, "ANADOLUHISARI"), _c(143, "KANLICA"), _c(185, "EMIRGAN", "V")]]},
    {"hat": "H29", "kip": "satir", "sayfa": 34, "y": (216, 312), "gunler": (PZR,),
     "gruplar": [[_c(57, "EMIRGAN"), _c(100, "KANLICA"), _c(141, "ANADOLUHISARI"), _c(185, "BEBEK", "V")]]},
]

# Tarife kapsami hesabi icin: kapsam disi tablolarin saat hucresi iceren y araliklari.
KAPSAM_DISI_ALANLAR = [(18, (250, 285)), (35, (130, 265)), (37, (60, 320))]
