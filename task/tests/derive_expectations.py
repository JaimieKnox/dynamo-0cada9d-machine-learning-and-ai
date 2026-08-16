"""Verify-time sealed hashes for the held book. Do not commit the seal."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import ref_engine

SEAL = Path(os.environ.get("CAIRN_SEAL", "/logs/verifier/sealed_expectations.json"))


def _canon(obj: object) -> str:
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def _sha(obj: object) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def main() -> None:
    book = ref_engine.load_json("/tests/inputs/book.json")
    protocol = ref_engine.load_json(book["protocol_path"])
    screen, runs, qrels, trust, banned = ref_engine.load_tables(book)
    fit_ok = True
    fit_path = book.get("fit_book_path")
    if fit_path:
        fit_book = ref_engine.load_json(fit_path)
        fit_dir = Path(str(fit_path)).parent
        exp_s = ref_engine.load_json(fit_dir / "expected_scorecard.json")
        exp_r = ref_engine.load_json(fit_dir / "expected_ranking.json")
        fit_ok = ref_engine.fit_matches(protocol, fit_book, exp_s, exp_r)
    scorecard, ranking = ref_engine.evaluate_book(
        book, protocol, screen, runs, qrels, trust, banned, fit_ok
    )
    SEAL.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ranking_sha256": _sha(ranking),
        "scorecard_sha256": _sha(scorecard),
    }
    SEAL.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    SEAL.chmod(0o600)


if __name__ == "__main__":
    main()
