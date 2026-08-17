"""Contract Cairnbook mill."""

from __future__ import annotations

import csv
import json
import math
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any

QUANT = Decimal("0.000001")
SCORECARD_KEYS = {"candidates", "fit_match", "profile", "slice_mix"}
CANDIDATE_KEYS = {
    "composite",
    "drop_reason",
    "floor_ok",
    "id",
    "mapped_rank",
    "mapped_screen",
    "mapped_trust",
    "rank_n_queries",
    "rank_ndcg",
    "screen_ap",
    "screen_n",
    "trust_ece",
    "trust_n",
}
RANKING_KEYS = {"drop_reasons", "dropped", "order", "tie_break"}
TIE_BREAK = "screen_ap_then_id"
FLOOR_ORDER = ("screen", "rank", "trust")


def q6(value: float) -> float:
    d = Decimal(str(value)).quantize(QUANT, rounding=ROUND_HALF_EVEN)
    return float(d)


def write_json(path: str | Path, obj: Any) -> None:
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_protocol(path: str | Path) -> dict[str, Any]:
    return load_json(path)


def overlap_ids(path: str | Path | None) -> set[str]:
    if not path or not Path(path).is_file():
        return set()
    payload = load_json(path)
    return {str(item) for item in payload.get("ids", [])}


def _f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def _eligible_score(score: float) -> bool:
    return 0.0 <= score <= 1.0


def average_precision(rows: list[dict[str, Any]]) -> float:
    if not rows:
        return 0.0
    ranked = sorted(rows, key=lambda r: (-float(r["score"]), str(r["row_id"])))
    hits = 0
    total = 0.0
    for index, row in enumerate(ranked, start=1):
        if int(row["label"]) == 1:
            hits += 1
            total += hits / index
    if hits == 0:
        return 0.0
    return total / hits


def _dcg(rels: list[float], k: int, linear: bool = False) -> float:
    total = 0.0
    for index, rel in enumerate(rels[:k], start=1):
        gain = rel if linear else (2.0 ** rel - 1.0)
        total += gain / math.log2(index + 1.0)
    return total


def ndcg_at_k(
    runs: list[dict[str, Any]],
    qrels: dict[tuple[str, str], int],
    k: int,
    compact: bool = False,
    linear: bool = False,
) -> tuple[float, int]:
    queries = sorted({str(row["query_id"]) for row in runs})
    scores: list[float] = []
    for query in queries:
        judged = [rel for (qid, _doc), rel in qrels.items() if qid == query]
        if not judged:
            continue
        docs = [row for row in runs if str(row["query_id"]) == query]
        if compact:
            docs = [row for row in docs if (query, str(row["doc_id"])) in qrels]
        ranked = sorted(docs, key=lambda r: (-float(r["score"]), str(r["doc_id"])))[:k]
        gains: list[float] = []
        for row in ranked:
            key = (query, str(row["doc_id"]))
            if key not in qrels:
                gains.append(0.0)
            else:
                gains.append(float(qrels[key]))
        ideal = sorted(judged, reverse=True) + [0.0] * k
        idcg = _dcg(ideal, k, linear=linear)
        if idcg == 0.0:
            continue
        scores.append(_dcg(gains, k, linear=linear) / idcg)
    if not scores:
        return 0.0, 0
    return sum(scores) / len(scores), len(scores)


def ece_equal_width(rows: list[dict[str, Any]], bins: int) -> float:
    if not rows:
        return 0.0
    n = len(rows)
    total = 0.0
    for i in range(int(bins)):
        lo = i / bins
        hi = (i + 1) / bins
        chunk = [
            r
            for r in rows
            if (float(r["score"]) >= lo and float(r["score"]) < hi)
            or (i == bins - 1 and float(r["score"]) == 1.0)
        ]
        if not chunk:
            continue
        acc = sum(int(r["label"]) for r in chunk) / len(chunk)
        conf = sum(float(r["score"]) for r in chunk) / len(chunk)
        total += abs(acc - conf) * len(chunk) / n
    return total


def ece_equal_mass(rows: list[dict[str, Any]], bins: int, tail: bool = False) -> float:
    if not rows:
        return 0.0
    ranked = sorted(rows, key=lambda r: (float(r["score"]), str(r["row_id"])))
    n = len(ranked)
    b = min(int(bins), n)
    base = n // b
    extra = n % b
    if tail:
        sizes = [base + (1 if i >= b - extra else 0) for i in range(b)]
    else:
        sizes = [base + (1 if i < extra else 0) for i in range(b)]
    total = 0.0
    idx = 0
    for size in sizes:
        chunk = ranked[idx : idx + size]
        idx += size
        acc = sum(int(r["label"]) for r in chunk) / size
        conf = sum(float(r["score"]) for r in chunk) / size
        total += abs(acc - conf) * size / n
    return total


def screen_rows(raw: list[dict[str, str]], banned: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in raw:
        score = _f(row, "score")
        if not _eligible_score(score):
            continue
        if str(row.get("overlap_id", "")) in banned:
            continue
        label = str(row.get("label", "")).strip()
        if label not in {"0", "1"}:
            continue
        out.append(
            {
                "row_id": str(row["row_id"]),
                "candidate_id": str(row["candidate_id"]),
                "score": score,
                "label": int(label),
                "slice": str(row.get("slice", "")),
                "overlap_id": str(row.get("overlap_id", "")),
            }
        )
    return out


def trust_rows(raw: list[dict[str, str]], banned: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in raw:
        score = _f(row, "score")
        if not _eligible_score(score):
            continue
        if str(row.get("overlap_id", "")) in banned:
            continue
        label = str(row.get("label", "")).strip()
        if label not in {"0", "1"}:
            continue
        out.append(
            {
                "row_id": str(row["row_id"]),
                "candidate_id": str(row["candidate_id"]),
                "score": score,
                "label": int(label),
            }
        )
    return out


def map_screen(ap: float) -> float:
    if ap < 0.0:
        return 0.0
    if ap > 1.0:
        return 1.0
    return ap


def map_rank(ndcg: float) -> float:
    if ndcg < 0.0:
        return 0.0
    if ndcg > 1.0:
        return 1.0
    return ndcg


def map_trust(ece: float, span: float) -> float:
    if span <= 0.0:
        return 0.0
    mapped = 1.0 - (ece / span)
    if mapped < 0.0:
        return 0.0
    if mapped > 1.0:
        return 1.0
    return mapped


def evaluate_book(
    book: dict[str, Any],
    protocol: dict[str, Any],
    screen_raw: list[dict[str, str]] | None,
    rank_runs_raw: list[dict[str, str]] | None,
    rank_qrels_raw: list[dict[str, str]] | None,
    trust_raw: list[dict[str, str]] | None,
    banned: set[str],
    fit_match: bool,
    opts: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    opts = opts or {}
    profile_name = str(book["profile"])
    profile = protocol["profiles"][profile_name]
    suites = list(profile["suites"])
    weights = profile["weights"]
    floors = profile["floors"]
    k = int(opts["k"]) if "k" in opts else int(profile["ndcg_k"])
    bins = int(profile["ece_bins"])
    span = float(protocol["ece_span"])
    overlap_suites = set(protocol["overlap_suites"])
    if opts.get("no_overlap"):
        banned = set()

    screen_ban = banned if "screen" in overlap_suites else set()
    trust_ban = banned if "trust" in overlap_suites else set()

    screen = screen_rows(screen_raw or [], screen_ban) if "screen" in suites else []
    trust = trust_rows(trust_raw or [], trust_ban) if "trust" in suites else []
    qrels = {
        (str(row["query_id"]), str(row["doc_id"])): int(row["rel"])
        for row in (rank_qrels_raw or [])
    }
    runs = rank_runs_raw or []

    ids = sorted(
        {
            *(str(r["candidate_id"]) for r in screen),
            *(str(r["candidate_id"]) for r in trust),
            *(str(r["candidate_id"]) for r in runs),
        }
    )
    slices = sorted({str(r["slice"]) for r in screen if str(r["slice"])})
    candidates: list[dict[str, Any]] = []
    for cid in ids:
        rec: dict[str, Any] = {
            "id": cid,
            "screen_ap": 0.0,
            "screen_n": 0,
            "rank_ndcg": 0.0,
            "rank_n_queries": 0,
            "trust_ece": 0.0,
            "trust_n": 0,
            "mapped_screen": 0.0,
            "mapped_rank": 0.0,
            "mapped_trust": 0.0,
            "composite": 0.0,
            "floor_ok": True,
            "drop_reason": "",
        }
        if "screen" in suites:
            rows = [r for r in screen if r["candidate_id"] == cid]
            rec["screen_n"] = len(rows)
            rec["screen_ap"] = average_precision(rows)
            rec["mapped_screen"] = map_screen(rec["screen_ap"])
        if "rank" in suites:
            c_runs = [r for r in runs if str(r["candidate_id"]) == cid]
            if (
                "screen" in suites
                and not opts.get("all_queries")
            ):
                if opts.get("global_slices"):
                    allowed = {str(r["slice"]) for r in screen if str(r["slice"])}
                else:
                    allowed = {
                        str(r["slice"])
                        for r in screen
                        if r["candidate_id"] == cid and str(r["slice"])
                    }
                c_runs = [r for r in c_runs if str(r["query_id"]) in allowed]
            ndcg, nq = ndcg_at_k(
                c_runs,
                qrels,
                k,
                compact=bool(opts.get("compact")),
                linear=bool(opts.get("linear")),
            )
            rec["rank_ndcg"] = ndcg
            rec["rank_n_queries"] = nq
            rec["mapped_rank"] = map_rank(ndcg)
        if "trust" in suites:
            rows = [r for r in trust if r["candidate_id"] == cid]
            rec["trust_n"] = len(rows)
            if opts.get("ece_width"):
                rec["trust_ece"] = ece_equal_width(rows, bins)
            else:
                rec["trust_ece"] = ece_equal_mass(rows, bins, tail=bool(opts.get("ece_tail")))
            rec["mapped_trust"] = map_trust(rec["trust_ece"], span)
        rec["composite"] = (
            float(weights.get("screen", 0.0)) * rec["mapped_screen"]
            + float(weights.get("rank", 0.0)) * rec["mapped_rank"]
            + float(weights.get("trust", 0.0)) * rec["mapped_trust"]
        )
        reasons: list[str] = []
        if not opts.get("skip_floors"):
            if "screen" in suites and rec["screen_n"] == 0:
                reasons.append("screen_floor")
            elif "screen" in suites and rec["screen_ap"] < float(floors["screen_ap"]):
                reasons.append("screen_floor")
            if "rank" in suites and rec["rank_n_queries"] == 0:
                reasons.append("rank_floor")
            elif "rank" in suites and rec["rank_ndcg"] < float(floors["rank_ndcg"]):
                reasons.append("rank_floor")
            if "trust" in suites and rec["trust_n"] == 0:
                reasons.append("trust_floor")
            elif "trust" in suites and rec["trust_ece"] > float(floors["trust_ece"]):
                reasons.append("trust_floor")
        if reasons:
            rec["floor_ok"] = False
            rec["drop_reason"] = reasons[0]
        candidates.append(rec)

    for rec in candidates:
        rec["screen_ap"] = q6(rec["screen_ap"])
        rec["rank_ndcg"] = q6(rec["rank_ndcg"])
        rec["trust_ece"] = q6(rec["trust_ece"])
        rec["mapped_screen"] = q6(rec["mapped_screen"])
        rec["mapped_rank"] = q6(rec["mapped_rank"])
        rec["mapped_trust"] = q6(rec["mapped_trust"])
        rec["composite"] = q6(rec["composite"])

    kept = [c for c in candidates if c["floor_ok"]]
    dropped = [c for c in candidates if not c["floor_ok"]]
    kept.sort(key=lambda c: (-c["composite"], -c["screen_ap"], c["id"]))
    if opts.get("auc_rank"):
        auc_map = {}
        for cid in {c["id"] for c in kept}:
            rows = [r for r in screen if r["candidate_id"] == cid]
            auc_map[cid] = roc_auc(rows)
        kept.sort(key=lambda c: (-auc_map.get(c["id"], 0.0), c["id"]))
    ranking = {
        "order": [c["id"] for c in kept],
        "dropped": sorted(c["id"] for c in dropped),
        "drop_reasons": {c["id"]: c["drop_reason"] for c in dropped},
        "tie_break": TIE_BREAK,
    }
    scorecard = {
        "candidates": candidates,
        "fit_match": bool(fit_match),
        "profile": profile_name,
        "slice_mix": ",".join(slices),
    }
    return scorecard, ranking


def load_tables(book: dict[str, Any]) -> tuple[
    list[dict[str, str]] | None,
    list[dict[str, str]] | None,
    list[dict[str, str]] | None,
    list[dict[str, str]] | None,
    set[str],
]:
    screen = load_csv(book["screen_path"]) if book.get("screen_path") else None
    rank_runs = load_csv(book["rank_runs_path"]) if book.get("rank_runs_path") else None
    rank_qrels = load_csv(book["rank_qrels_path"]) if book.get("rank_qrels_path") else None
    trust = load_csv(book["trust_path"]) if book.get("trust_path") else None
    banned = overlap_ids(book.get("overlap_path"))
    return screen, rank_runs, rank_qrels, trust, banned


def fit_matches(protocol: dict[str, Any], fit_book: dict[str, Any], expected_scorecard: dict[str, Any], expected_ranking: dict[str, Any]) -> bool:
    screen, runs, qrels, trust, banned = load_tables(fit_book)
    got_s, got_r = evaluate_book(
        fit_book,
        protocol,
        screen,
        runs,
        qrels,
        trust,
        banned,
        fit_match=True,
    )
    got_s = dict(got_s)
    got_s["fit_match"] = expected_scorecard.get("fit_match", True)
    return got_s == expected_scorecard and got_r == expected_ranking


def run_book(book_path: str, out_dir: str = "/app/output") -> dict[str, Any]:
    book = load_json(book_path)
    protocol = load_protocol(book["protocol_path"])
    screen, runs, qrels, trust, banned = load_tables(book)
    fit_ok = True
    fit_path = book.get("fit_book_path")
    if fit_path:
        fit_book = load_json(fit_path)
        fit_dir = Path(fit_path).parent
        exp_s = load_json(fit_dir / "expected_scorecard.json")
        exp_r = load_json(fit_dir / "expected_ranking.json")
        fit_ok = fit_matches(protocol, fit_book, exp_s, exp_r)
    scorecard, ranking = evaluate_book(
        book, protocol, screen, runs, qrels, trust, banned, fit_ok
    )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "scorecard.json", scorecard)
    write_json(out / "ranking.json", ranking)
    return {"scorecard": scorecard, "ranking": ranking}


def roc_auc(rows: list[dict[str, Any]]) -> float:
    pos = [float(r["score"]) for r in rows if int(r["label"]) == 1]
    neg = [float(r["score"]) for r in rows if int(r["label"]) == 0]
    if not pos or not neg:
        return 0.0
    better = 0.0
    ties = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                better += 1.0
            elif p == n:
                ties += 1.0
    return (better + 0.5 * ties) / (len(pos) * len(neg))


def score_screen(rows, banned=None):
    banned = banned or set()
    eligible = screen_rows(rows, banned)
    grouped = {}
    for row in eligible:
        grouped.setdefault(row["candidate_id"], []).append(row)
    return {cid: {"ap": average_precision(items), "n": len(items)} for cid, items in grouped.items()}


def fit_check():
    run_book("/app/data/fit/book.json")
    got_s = load_json("/app/output/scorecard.json")
    got_r = load_json("/app/output/ranking.json")
    exp_s = load_json("/app/data/fit/expected_scorecard.json")
    exp_r = load_json("/app/data/fit/expected_ranking.json")
    if got_s == exp_s and got_r == exp_r:
        return 0
    print("fit-check mismatch")
    return 1
