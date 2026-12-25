"""Sehir Hatlari kis tarifesi PDF'inin yapilandirilmis sefer tablosuna donusturulmesi (oneri IP1, Ek 4).

Iki adim:
  1. pdf_hucreleri(): PDF'teki her saat ve "-" hucresini sayfa, x, y konumuyla okur
     (pdfplumber; cift basilmis kalin yazilar ve yazi tipi degisimleri temizlenir).
  2. tablolari_coz(): tarife_tanim.TABLOLAR'daki elle yazilmis tablo tanimlarini
     kullanarak hucreleri iskele-iskele seferlere (bacaklara) cevirir.

Varsayimlar (docs/SENTETIK_VERI.md, Bolum 1):
  * Ara iskelede yalnizca KALKIS saati verildiginde varis saati = kalkis - 1 dk.
  * Ara iskelede yalnizca VARIS saati verildiginde kalkis saati = varis + 1 dk.
  * Tarifede varis saati hic olmayan seferlerde (iki iskeleli "cift" tablolar,
    donus bacaklari) sure, ayni iskele ciftinde tarifeden olculen sure varsa onun
    medyanindan, yoksa mesafe / sinif hizi + 4 dk manevra ile SENTETIK uretilir.
  * Saat 04:30'dan once olan saatler onceki hizmet gunune yazilir (+24 saat).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import tarife_tanim as TT

TIME_RE = re.compile(r"^(\()?(\d{1,2})[:.](\d{2})\)?(\(V\))?(\**)$")
DASH_RE = re.compile(r"^[-–]$")
DWELL_MIN = 1
DAY_START_MIN = 4 * 60 + 30
MAX_LEG_GAP_MIN = 120


def _dedup(t: str) -> str:
    if len(t) >= 2 and len(t) % 2 == 0 and all(t[i] == t[i + 1] for i in range(0, len(t), 2)):
        return t[::2]
    return t


def pdf_hucreleri(pdf_path: str | Path) -> dict[int, list[dict]]:
    """PDF'teki saat/tire hucrelerini {sayfa: [{t, x, y}, ...]} olarak dondurur."""
    import pdfplumber

    out: dict[int, list[dict]] = {}
    with pdfplumber.open(str(pdf_path)) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            seen = set()
            cells = []
            words = page.extract_words(extra_attrs=["fontname", "size"])
            ayrac = [(w["x1"], w["top"]) for w in words if w["text"] == "("]      # s.17: parantez saatten ayri bir sozcuk
            for w in words:
                t = _dedup(w["text"])
                if TIME_RE.match(t) and any(0 <= w["x0"] - x < 3 and abs(w["top"] - y) < 2 for x, y in ayrac):
                    t = f"({t})"
                if not (TIME_RE.match(t) or DASH_RE.match(t)):
                    continue
                x, y = round((w["x0"] + w["x1"]) / 2, 1), round((w["top"] + w["bottom"]) / 2, 1)
                key = (t, round(x), round(y))
                if key in seen:          # cift basilmis kalin yazi
                    continue
                seen.add(key)
                cells.append({"t": t, "x": x, "y": y})
            out[n] = cells
    return out


def hucreleri_kaydet(cells: dict[int, list[dict]], path: Path) -> None:
    path.write_text(json.dumps({str(k): v for k, v in cells.items()}, ensure_ascii=False))


def hucreleri_oku(path: Path) -> dict[int, list[dict]]:
    return {int(k): v for k, v in json.loads(path.read_text()).items()}


@dataclass
class Stop:
    pier: str
    minute: int | None      # hizmet gunu basindan (00:00) dakika; None: tarifede yok
    kind: str               # "K" kalkis, "V" varis
    marker: str = ""
    paren: bool = False


@dataclass
class Run:
    """Tarifedeki bir sefer (bir gemi hareketi, birden fazla iskele bacagi icerebilir)."""
    line_id: str
    page: int
    days: tuple[str, ...]
    stops: list[Stop]
    return_to: str | None = None
    source: str = "satir"
    cells_used: int = 0


@dataclass
class ParseReport:
    cells_total: int = 0
    cells_used: int = 0
    cells_excluded: int = 0
    runs: int = 0
    warnings: list[str] = field(default_factory=list)


def parse_time(t: str) -> tuple[int, str, bool] | None:
    m = TIME_RE.match(t)
    if not m:
        return None
    minute = int(m.group(2)) * 60 + int(m.group(3))
    if minute < DAY_START_MIN:
        minute += 24 * 60
    return minute, m.group(5) or "", bool(m.group(1))


def fmt(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _rows(cells: list[dict], y0: float, y1: float, tol: float = 2.2) -> list[list[dict]]:
    sel = sorted((c for c in cells if y0 <= c["y"] <= y1), key=lambda c: (c["y"], c["x"]))
    rows: list[list[dict]] = []
    for c in sel:
        if rows and abs(rows[-1][0]["y"] - c["y"]) < tol:
            rows[-1].append(c)
        else:
            rows.append([c])
    return rows


def _nearest(x: float, cols: list[float], tol: float = 10.0) -> int | None:
    best = min(range(len(cols)), key=lambda i: abs(cols[i] - x))
    return best if abs(cols[best] - x) <= tol else None


def _days_for(markers: set[str], base: tuple[str, ...], notes: dict) -> tuple[str, ...]:
    days = list(base)
    for mk in markers:
        rule = notes.get(mk)
        if not rule:
            continue
        if "degil" in rule:
            days = [d for d in days if d not in rule["degil"]]
        if "sadece" in rule:
            days = [d for d in days if d in rule["sadece"]]
    return tuple(days)


def _trim_parens(stops: list[Stop]) -> list[Stop]:
    """Parantezli saatler bagli seferin saatini tekrarlar: bastaki parantezli bloktan yalnizca
    sonuncusu, sondaki parantezli bloktan yalnizca ilki tutulur (cift sayilmayi onler)."""
    while len(stops) >= 2 and stops[0].paren and stops[1].paren:
        stops = stops[1:]
    while len(stops) >= 2 and stops[-1].paren and stops[-2].paren:
        stops = stops[:-1]
    return stops


def _split_runs(stops: list[Stop]) -> list[list[Stop]]:
    """Satirdaki duraklari saate gore siralar; 120 dk'dan uzun bosluklarda ayri seferlere boler."""
    stops = _trim_parens(sorted(stops, key=lambda s: s.minute))
    parts: list[list[Stop]] = [[]]
    for s in stops:
        if parts[-1] and s.minute - parts[-1][-1].minute > MAX_LEG_GAP_MIN:
            parts.append([])
        parts[-1].append(s)
    return [p for p in parts if len(p) >= 2]


def tablolari_coz(cells: dict[int, list[dict]]) -> tuple[list[Run], ParseReport]:
    rep = ParseReport()
    used_keys: set[tuple] = set()
    runs: list[Run] = []
    for spec in TT.TABLOLAR:
        kip = spec["kip"]
        notes = spec.get("dipnot", {})
        if kip == "elle":
            for trip in spec["seferler"]:
                stops = []
                for pier, t, kind in trip:
                    minute = parse_time(t)[0] if t else None
                    stops.append(Stop(pier, minute, kind))
                runs.append(Run(spec["hat"], spec["sayfa"], spec["gunler"], stops, source="elle"))
            rep.cells_used += spec.get("kaynak_saat", 0)
            continue

        pages = spec.get("sayfalar", [spec.get("sayfa")])
        y0, y1 = spec["y"]
        if kip == "cift":
            page = spec["sayfa"]
            xs = [c[0] for c in spec["sutunlar"]]
            for row in _rows(cells[page], y0, y1):
                for c in row:
                    pt = parse_time(c["t"])
                    if pt is None:
                        continue
                    i = _nearest(c["x"], xs)
                    if i is None:
                        rep.warnings.append(f"s.{page} y={c['y']} x={c['x']}: sutun eslesmedi ({c['t']})")
                        continue
                    col = spec["sutunlar"][i]
                    base_days = col[3] if len(col) > 3 else spec["gunler"]
                    days = _days_for({pt[1]} if pt[1] else set(), base_days, notes)
                    used_keys.add((page, c["x"], c["y"]))
                    if days:
                        runs.append(Run(spec["hat"], page, days,
                                        [Stop(col[1], pt[0], "K", pt[1]), Stop(col[2], None, "V")],
                                        source="cift", cells_used=1))
            continue

        # kip == "satir"
        if len(pages) == 1:
            page_rows = {pages[0]: _rows(cells[pages[0]], y0, y1)}
        else:
            page_rows = {p: _rows(cells[p], y0, y1) for p in pages}
            counts = {len(v) for v in page_rows.values()}
            if len(counts) != 1:
                rep.warnings.append(f"s.{pages}: sayfalar arasi satir sayisi farkli {counts}")
        n_rows = min(len(v) for v in page_rows.values())
        for gi, group in enumerate(spec["gruplar"]):
            for r in range(n_rows):
                stops: list[Stop] = []
                markers: set[str] = set()
                for col in group:
                    if len(col) == 4:
                        page, x, pier, kind = col
                    else:
                        page, (x, pier, kind) = pages[0], col
                    cands = [c for c in page_rows[page][r] if abs(c["x"] - x) <= 10]
                    if not cands:
                        continue
                    c = min(cands, key=lambda c: abs(c["x"] - x))
                    pt = parse_time(c["t"])
                    if pt is None:
                        continue
                    used_keys.add((page, c["x"], c["y"]))
                    if spec.get("gece") and pt[0] < 12 * 60:      # 04:55 de bir onceki gecenin seferidir
                        pt = (pt[0] + 24 * 60, *pt[1:])
                    if pt[1]:
                        markers.add(pt[1])
                    stops.append(Stop(pier, pt[0], "V" if "(V)" in c["t"] else kind, pt[1], pt[2]))
                # Ilk sutundan once kalkan parantezli saat karsi yondeki seferin bilgisidir (s.33 Emirgan)
                stops = [s for s in stops if not (s.paren and s.minute < stops[0].minute)]
                if len(stops) == 1 and spec.get("donus"):
                    stops_list = [stops]
                elif len(stops) == 2 and stops[0].minute == stops[1].minute:
                    # Iki iskeleden ayni saatte kalkis: karsilikli iki ayri sefer (orn. s.4 aksam seferleri)
                    a, b = stops
                    stops_list = [[a, Stop(b.pier, None, "V")], [b, Stop(a.pier, None, "V")]]
                else:
                    stops_list = _split_runs(stops)
                    if len(stops) >= 2 and sum(len(p) for p in stops_list) < len(_trim_parens(sorted(stops, key=lambda s: s.minute))):
                        rep.warnings.append(f"s.{pages} {spec['hat']} satir {r}: tek duraklik parca atildi")
                days = _days_for(markers, spec["gunler"], notes)
                if not days:
                    continue
                for part in stops_list:
                    runs.append(Run(spec["hat"], pages[0], days, part, return_to=spec.get("donus"),
                                    cells_used=len(part)))
    # kapsam hesabi
    for page, cl in cells.items():
        for c in cl:
            if parse_time(c["t"]) is None:
                continue
            excluded = any(page == p and yr[0] <= c["y"] <= yr[1] for p, yr in TT.KAPSAM_DISI_ALANLAR)
            if excluded:
                rep.cells_excluded += 1
            else:
                rep.cells_total += 1
    rep.cells_used += len(used_keys)
    rep.runs = len(runs)
    return runs, rep


def _dedupe_runs(runs: list[Run]) -> list[Run]:
    seen, out = set(), []
    for r in runs:
        key = (r.line_id, r.days, tuple((s.pier, s.minute) for s in r.stops))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def bacaklara_ayir(runs: list[Run], duration_fn) -> list[dict]:
    """Seferleri iskele-iskele bacaklara (seferler.csv satirlari) cevirir.

    duration_fn(line_id, dep_pier, arr_pier) -> (dakika, kaynak): tarifede olmayan
    sureler icin kullanilir.
    """
    legs: list[dict] = []
    run_no: dict[str, int] = defaultdict(int)
    for run in _dedupe_runs(runs):
        stops = list(run.stops)
        if run.return_to and stops[-1].pier != run.return_to and stops[-1].kind == "K":
            stops.append(Stop(run.return_to, None, "V"))
        elif not run.return_to:
            stops[-1] = Stop(stops[-1].pier, stops[-1].minute, "V", stops[-1].marker)
        run_no[run.line_id] += 1
        rid = f"{run.line_id}-{run_no[run.line_id]:03d}"
        # kalkis/varis zamanlari
        dep_prev = None
        for i in range(len(stops) - 1):
            a, b = stops[i], stops[i + 1]
            if i == 0:
                dep = a.minute if a.kind == "K" or a.minute is None else a.minute + DWELL_MIN
            else:
                dep = dep_prev
            if dep is None:
                raise ValueError(f"{rid}: kalkis saati bilinmiyor")
            if b.minute is None:
                dur, src = duration_fn(run.line_id, a.pier, b.pier)
                arr = dep + dur
                next_dep = arr + DWELL_MIN
            elif b.kind == "V" or i + 1 == len(stops) - 1:
                arr, src = b.minute, "tarife"
                next_dep = b.minute + DWELL_MIN
            else:
                arr = max(b.minute - DWELL_MIN, dep + 1)
                src = "tarife_kalkis_eksi_1dk"
                next_dep = b.minute
            if arr <= dep:
                arr, src = dep + 1, "duzeltildi"
            legs.append({"run_id": rid, "line_id": run.line_id, "leg_seq": i + 1, "dep_pier_id": a.pier,
                         "arr_pier_id": b.pier, "dep_min": dep, "arr_min": arr, "arr_time_source": src,
                         "days": run.days, "tariff_page": run.page, "run_source": run.source})
            dep_prev = next_dep
    return legs
