"""Wrong-model sibling residues. Each helper must diverge from held (fail-closed)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import ref_engine

BOOK = "/tests/inputs/book.json"
SCREEN_FLOOR_BOOK = "/tests/inputs/screen_floor_book.json"
PROTOCOL = "/tests/inputs/protocol.json"
SCREEN = Path("/app/data/screen.csv")


def _replay(
    opts: dict[str, Any] | None = None,
    book_path: str = BOOK,
) -> tuple[dict[str, Any], dict[str, Any]]:
    assert SCREEN.is_file(), SCREEN
    book = ref_engine.load_json(book_path)
    protocol = ref_engine.load_json(PROTOCOL)
    screen, runs, qrels, trust, banned = ref_engine.load_tables(book)
    return ref_engine.evaluate_book(
        book, protocol, screen, runs, qrels, trust, banned, True, opts or {}
    )


def no_overlap(**_: Any) -> dict[str, Any]:
    """Keeping overlap ids on screen changes larch average precision."""
    scorecard, _ranking = _replay({"no_overlap": True})
    return scorecard


def skip_floors(**_: Any) -> dict[str, Any]:
    """Skipping floors puts larch back on the published order."""
    _scorecard, ranking = _replay({"skip_floors": True})
    return ranking


def compact_unjudged(**_: Any) -> dict[str, Any]:
    """Compacting unjudged documents before cutoff changes rank nDCG."""
    scorecard, _ranking = _replay({"compact": True})
    return scorecard


def leaf_k(**_: Any) -> dict[str, Any]:
    """Copying fit_leaf ndcg_k 5 onto the held book changes rank nDCG."""
    scorecard, _ranking = _replay({"k": 5})
    return scorecard


def ece_width(**_: Any) -> dict[str, Any]:
    """Equal-width bins change trust ECE on held rows."""
    scorecard, _ranking = _replay({"ece_width": True})
    return scorecard


def all_queries(**_: Any) -> dict[str, Any]:
    """Scoring every run query skips the screen-slice join and changes rank nDCG."""
    scorecard, _ranking = _replay({"all_queries": True})
    return scorecard


def global_slices(**_: Any) -> dict[str, Any]:
    """Using book-level slice_mix as every candidate query set changes maple nDCG."""
    scorecard, _ranking = _replay({"global_slices": True})
    return scorecard


def ece_tail(**_: Any) -> dict[str, Any]:
    """Putting equal-mass leftovers on the last bins changes trust ECE."""
    scorecard, _ranking = _replay({"ece_tail": True})
    return scorecard


def linear_gain(**_: Any) -> dict[str, Any]:
    """Using raw relevance as nDCG gain changes rank nDCG."""
    scorecard, _ranking = _replay({"linear": True})
    return scorecard


def screen_lte(**_: Any) -> dict[str, Any]:
    """Using <= on screen floor rejects equality-at-floor candidates."""
    scorecard, _ranking = _replay({"screen_lte": True}, SCREEN_FLOOR_BOOK)
    return scorecard


def global_slices_ranking(**_: Any) -> dict[str, Any]:
    """Book-level slice_mix as every candidate query set changes published order."""
    _scorecard, ranking = _replay({"global_slices": True})
    return ranking
