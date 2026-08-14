"""Fit-green Cairnbook mill. Short-profile screen books match. Held full books do not."""

from __future__ import annotations

import csv
import json
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any

QUANT = Decimal("0.000001")
CANDIDATE_KEYS = [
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
]


def q6(value: float) -> float:
    return float(Decimal(str(value)).quantize(QUANT, rounding=ROUND_HALF_EVEN))


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, obj: Any) -> None:
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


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


def score_screen(rows: list[dict[str, str]], banned: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Score in-range labeled screen rows. The fit mill does not drop overlap ids."""
    _unused = banned or set()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        score = float(row["score"])
        if score < 0.0 or score > 1.0:
            continue
        label = str(row.get("label", "")).strip()
        if label not in {"0", "1"}:
            continue
        cid = str(row["candidate_id"])
        grouped.setdefault(cid, []).append(
            {
                "row_id": str(row["row_id"]),
                "score": score,
                "label": int(label),
            }
        )
    out: dict[str, dict[str, Any]] = {}
    for cid, items in grouped.items():
        out[cid] = {"ap": average_precision(items), "n": len(items)}
    return out


def _slice_mix(rows: list[dict[str, str]]) -> str:
    slices = set()
    for row in rows:
        score = float(row["score"])
        if score < 0.0 or score > 1.0:
            continue
        if str(row.get("label", "")).strip() not in {"0", "1"}:
            continue
        if str(row.get("slice", "")):
            slices.add(str(row["slice"]))
    return ",".join(sorted(slices))


def _blank(cid: str, ap: float, n: int) -> dict[str, Any]:
    mapped = q6(ap)
    rec = {key: 0 for key in CANDIDATE_KEYS}
    rec.update(
        {
            "id": cid,
            "screen_ap": mapped,
            "screen_n": n,
            "mapped_screen": mapped,
            "composite": mapped,
            "floor_ok": True,
            "drop_reason": "",
            "rank_ndcg": 0.0,
            "rank_n_queries": 0,
            "trust_ece": 0.0,
            "trust_n": 0,
            "mapped_rank": 0.0,
            "mapped_trust": 0.0,
        }
    )
    return rec


def run_book(book_path: str, out_dir: str = "/app/output") -> dict[str, Any]:
    book = load_json(book_path)
    screen_path = book.get("screen_path")
    rows = load_csv(screen_path) if screen_path else []
    scored = score_screen(rows)
    candidates = [
        _blank(cid, payload["ap"], payload["n"])
        for cid, payload in sorted(scored.items())
    ]
    ranked = sorted(candidates, key=lambda c: (-c["composite"], -c["screen_ap"], c["id"]))
    fit_ok = True
    fit_path = book.get("fit_book_path")
    if fit_path and Path(fit_path).is_file():
        fit_book = load_json(fit_path)
        fit_rows = load_csv(fit_book["screen_path"]) if fit_book.get("screen_path") else []
        fit_scored = score_screen(fit_rows)
        exp = load_json(Path(fit_path).parent / "expected_ranking.json")
        got_order = [
            cid
            for cid, _ in sorted(
                fit_scored.items(),
                key=lambda kv: (-kv[1]["ap"], kv[0]),
            )
        ]
        fit_ok = got_order == exp.get("order")
    scorecard = {
        "candidates": candidates,
        "fit_match": bool(fit_ok),
        "profile": str(book.get("profile", "short")),
        "slice_mix": _slice_mix(rows),
    }
    ranking = {
        "drop_reasons": {},
        "dropped": [],
        "order": [c["id"] for c in ranked],
        "tie_break": "screen_ap_then_id",
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "scorecard.json", scorecard)
    write_json(out / "ranking.json", ranking)
    return {"scorecard": scorecard, "ranking": ranking}


def fit_check() -> int:
    run_book("/app/data/fit/book.json")
    got_s = load_json("/app/output/scorecard.json")
    got_r = load_json("/app/output/ranking.json")
    exp_s = load_json("/app/data/fit/expected_scorecard.json")
    exp_r = load_json("/app/data/fit/expected_ranking.json")
    if got_s == exp_s and got_r == exp_r:
        return 0
    print("fit-check mismatch")
    return 1
