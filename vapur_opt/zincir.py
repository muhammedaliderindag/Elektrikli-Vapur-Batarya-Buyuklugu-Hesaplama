"""Sefer zincirlerinin (hangi gemi hangi seferi yapar) tarifeden turetilmesi (oneri Bolum 2.2, IP2).

Hangi seferi hangi geminin yaptigi kamuya acik degildir. Zincirler en az gemi sayisini
hedefleyen acgozlu bir arac cizelgeleme kuraliyla kurulur:
  * Seferler (bir gemi hareketi, birden fazla bacak) kalkis saatine gore islenir.
  * Kalkis iskelesinde en az MIN_TURN_MIN dakikadir bekleyen ayni siniftan bir gemi varsa
    en uzun suredir bekleyen gemi secilir (ilk gelen ilk cikar, FIFO).
  * Yoksa ve izin verildiyse, en cok BOS_SEYIR_MAX_NM uzaktaki bir iskelede bos bekleyen
    gemi bos seyirle (yolcusuz) getirilir; bos seyir de enerji tuketen bir bacak olarak
    zincire eklenir.
  * O da yoksa filoya yeni bir gemi eklenir.
Siniflar arasi gemi paylasimi yapilmaz. Bu tek gunluk (tasarim gunu) bir zincirdir;
gun sonunda gemi bulundugu iskelede gece sarjiyla doldurulur (oneri Ek 2, kisit 7).
Gercek AIS gozlemleri geldiginde zincirler AIS'ten gozlenen eslesmelerle degistirilecektir.
"""
from __future__ import annotations

from collections import defaultdict

MIN_TURN_MIN = 3
BOS_SEYIR_MAX_NM = 5.0


def build_chains(legs: list[dict], vessel_class: dict[str, str], dist_nm, duration_fn,
                 allow_deadhead: bool = True, day_prefix: str = "", min_turn_min: float = MIN_TURN_MIN,
                 max_deadhead_nm: float = BOS_SEYIR_MAX_NM) -> tuple[list[dict], list[dict]]:
    """legs: tek gun tipinin bacaklari (run_id, line_id, dep/arr_pier_id, dep/arr_min ...).

    vessel_class: line_id -> sinif. dist_nm(a, b) ve duration_fn(cls, a, b) bos seyir icin.
    Donus: (zincir satirlari, bos seyir bacaklari)
    """
    runs: dict[str, list[dict]] = defaultdict(list)
    for lg in legs:
        runs[lg["run_id"]].append(lg)
    run_list = sorted((sorted(v, key=lambda x: x["leg_seq"]) for v in runs.values()),
                      key=lambda r: (r[0]["dep_min"], r[0]["run_id"]))
    # idle[cls][pier] = [(available_from, vessel_id), ...]
    idle: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    seq: dict[str, list[dict]] = {}
    vcls: dict[str, str] = {}
    counter: dict[str, int] = defaultdict(int)
    deadheads: list[dict] = []
    for run in run_list:
        cls = vessel_class[run[0]["line_id"]]
        p0, t0 = run[0]["dep_pier_id"], run[0]["dep_min"]
        cands = [(t, v) for t, v in idle[cls][p0] if t + min_turn_min <= t0]
        chosen = None
        if cands:
            chosen = min(cands)
            idle[cls][p0].remove(chosen)
            vid = chosen[1]
        elif allow_deadhead:
            best = None
            for q, lst in idle[cls].items():
                if q == p0 or not lst:
                    continue
                d = dist_nm(q, p0)
                if d > max_deadhead_nm:
                    continue
                dur = duration_fn(cls, q, p0)
                for t, v in lst:
                    if t + min_turn_min + dur + min_turn_min <= t0:
                        key = (d, t)
                        if best is None or key < best[0]:
                            best = (key, q, t, v, dur, d)
            if best:
                _, q, t, vid, dur, d = best
                idle[cls][q].remove((t, vid))
                dep = t0 - min_turn_min - dur
                dh_id = f"{day_prefix}BOS-{len(deadheads) + 1:03d}"
                dh = {"trip_id": dh_id, "run_id": dh_id, "line_id": "BOS", "leg_seq": 1,
                      "dep_pier_id": q, "arr_pier_id": p0, "dep_min": dep, "arr_min": dep + dur,
                      "arr_time_source": "sentetik_bos_seyir", "distance_nm": d, "deadhead": True}
                deadheads.append(dh)
                seq[vid].append(dh)
                chosen = True
        if chosen is None:
            counter[cls] += 1
            vid = f"{cls.upper()[:1]}{counter[cls]:02d}"
            seq[vid] = []
            vcls[vid] = cls
        seq[vid].extend(run)
        idle[cls][run[-1]["arr_pier_id"]].append((run[-1]["arr_min"], vid))

    rows = []
    for vid, lst in seq.items():
        for s, lg in enumerate(lst):
            nxt = lst[s + 1] if s + 1 < len(lst) else None
            wait = (nxt["dep_min"] - lg["arr_min"]) if nxt else 0
            rows.append({"vessel_id": vid, "vessel_class": vcls[vid], "seq": s + 1, "trip_id": lg["trip_id"],
                         "wait_min": wait, "wait_pier_id": lg["arr_pier_id"],
                         "source": "sentetik_bos_seyir" if lg.get("deadhead") else "sentetik_acgozlu_FIFO"})
            if wait < 0:
                raise ValueError(f"{vid}: negatif bekleme {lg['trip_id']}")
    return rows, deadheads
