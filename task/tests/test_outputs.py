"""Verifier for Cairnbook held scorecard and ranking."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import ref_engine
import wrong_models

OUTPUT_ROOT = Path("/app/output")
SCORECARD = OUTPUT_ROOT / "scorecard.json"
RANKING = OUTPUT_ROOT / "ranking.json"
SEAL = Path(os.environ.get("CAIRN_SEAL", "/logs/verifier/sealed_expectations.json"))
VAULT_BOOK = Path("/tests/inputs/book.json")
EMPTY_BOOK = Path("/tests/inputs/empty_trust_book.json")
SCREEN_FLOOR_BOOK = Path("/tests/inputs/screen_floor_book.json")
VAULTED_FILES = (
    "/tests/inputs/empty_trust.csv",
    "/tests/inputs/empty_trust_none.csv",
    "/tests/inputs/fit/overlap.json",
    "/tests/inputs/overlap.json",
    "/tests/inputs/rank_qrels.csv",
    "/tests/inputs/rank_runs.csv",
    "/tests/inputs/screen_floor_eq.csv",
    "/tests/inputs/screen_floor_rank_qrels.csv",
    "/tests/inputs/screen_floor_rank_runs.csv",
    "/tests/inputs/screen_floor_trust.csv",
    "/tests/inputs/trust.csv",
)

SCORE_KEYS = {"candidates", "fit_match", "profile", "slice_mix"}
CAND_KEYS = {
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
RANK_KEYS = {"drop_reasons", "dropped", "order", "tie_break"}
SIDECARS = {
    "expected_scorecard.json",
    "expected_ranking.json",
    "screen.csv",
}


def _assert_ordinary_file(path: Path) -> None:
    """Ordinary file under /app/output. Reject leaf/parent symlinks and resolve() escapes."""
    assert path.exists(), f"missing output {path}"
    assert path.is_file() and not path.is_symlink(), f"symlink outputs are rejected: {path}"
    root = OUTPUT_ROOT
    root_res = root.resolve()
    cur = path
    reached_root = False
    while True:
        assert not cur.is_symlink(), f"symlink path components are rejected: {cur}"
        if cur == root:
            reached_root = True
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    assert reached_root, f"output not under {root}: {path}"
    resolved = path.resolve()
    assert resolved.is_file(), f"not an ordinary file: {path}"
    assert root_res in resolved.parents or resolved == root_res, f"output escapes {root}: {path}"


def _load_score() -> dict[str, Any]:
    _assert_ordinary_file(SCORECARD)
    return json.loads(SCORECARD.read_text(encoding="utf-8"))


def _load_rank() -> dict[str, Any]:
    _assert_ordinary_file(RANKING)
    return json.loads(RANKING.read_text(encoding="utf-8"))


def _canon(obj: Any) -> str:
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def _sha(obj: Any) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _load_seal() -> dict[str, str]:
    assert SEAL.is_file(), SEAL
    payload = json.loads(SEAL.read_text(encoding="utf-8"))
    assert "scorecard_sha256" in payload and "ranking_sha256" in payload
    return payload


def test_scorecard_ordinary_keys() -> None:
    """Success criterion 1: scorecard.json is an ordinary file with the exact top level keys."""
    payload = _load_score()
    assert set(payload) == SCORE_KEYS


def test_ranking_ordinary_keys() -> None:
    """Success criterion 2: ranking.json is an ordinary file with the exact top level keys."""
    payload = _load_rank()
    assert set(payload) == RANK_KEYS
    assert payload["tie_break"] == "screen_ap_then_id"


def test_candidate_keys_sorted_ids() -> None:
    """Success criterion 3: candidates are sorted by id and each object has the exact key set."""
    payload = _load_score()
    ids = [row["id"] for row in payload["candidates"]]
    assert ids == sorted(ids)
    for row in payload["candidates"]:
        assert set(row) == CAND_KEYS


def test_quantized_contract_numbers() -> None:
    """Success criterion 4: numeric fields match the 6 decimal ROUND_HALF_EVEN contract, including wrong-model residue."""
    payload = _load_score()
    seal = _load_seal()
    assert _sha(payload) == seal["scorecard_sha256"]
    compact = wrong_models.compact_unjudged()
    leaf = wrong_models.leaf_k()
    width = wrong_models.ece_width()
    isolated = wrong_models.all_queries()
    globbed = wrong_models.global_slices()
    tail = wrong_models.ece_tail()
    linear = wrong_models.linear_gain()
    by_id = {row["id"]: row for row in payload["candidates"]}
    compact_id = {row["id"]: row for row in compact["candidates"]}
    leaf_id = {row["id"]: row for row in leaf["candidates"]}
    width_id = {row["id"]: row for row in width["candidates"]}
    isolated_id = {row["id"]: row for row in isolated["candidates"]}
    glob_id = {row["id"]: row for row in globbed["candidates"]}
    tail_id = {row["id"]: row for row in tail["candidates"]}
    linear_id = {row["id"]: row for row in linear["candidates"]}
    assert compact_id["aspen"]["rank_ndcg"] != by_id["aspen"]["rank_ndcg"]
    assert leaf_id["aspen"]["rank_ndcg"] != by_id["aspen"]["rank_ndcg"]
    assert width_id["larch"]["trust_ece"] != by_id["larch"]["trust_ece"]
    assert isolated_id["aspen"]["rank_ndcg"] != by_id["aspen"]["rank_ndcg"]
    assert by_id["aspen"]["rank_n_queries"] >= 2
    assert glob_id["maple"]["rank_ndcg"] != by_id["maple"]["rank_ndcg"]
    assert tail_id["aspen"]["trust_ece"] != by_id["aspen"]["trust_ece"]
    assert linear_id["aspen"]["rank_ndcg"] != by_id["aspen"]["rank_ndcg"]


def test_floor_outcomes() -> None:
    """Success criterion 5: floor_ok and drop_reason match the contract, including empty trust as a floor failure."""
    payload = _load_score()
    seal = _load_seal()
    assert _sha(payload) == seal["scorecard_sha256"]
    got = {row["id"]: (row["floor_ok"], row["drop_reason"]) for row in payload["candidates"]}
    assert got["larch"] == (False, "trust_floor")
    assert got["aspen"] == (True, "")
    assert got["maple"] == (True, "")
    assert got["cedar"] == (True, "")
    env = os.environ.copy()
    env["PYTHONPATH"] = "/app"
    env.pop("PYTHONSAFEPATH", None)
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from cairnbook.mill import run_book\n"
                "import json, sys\n"
                "out = run_book(sys.argv[1], sys.argv[2])\n"
                "aspen = next(row for row in out['scorecard']['candidates'] if row['id'] == 'aspen')\n"
                "print(json.dumps({'trust_n': aspen['trust_n'], 'floor_ok': aspen['floor_ok'], 'drop_reason': aspen['drop_reason']}))\n",
                str(EMPTY_BOOK),
                tmp,
            ],
            env=env,
            cwd="/tests",
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout
        empty_aspen = json.loads(proc.stdout.strip())
    assert empty_aspen["trust_n"] == 0
    assert empty_aspen["floor_ok"] is False
    assert empty_aspen["drop_reason"] == "trust_floor"
    env = os.environ.copy()
    env["PYTHONPATH"] = "/app"
    env.pop("PYTHONSAFEPATH", None)
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from cairnbook.mill import run_book\n"
                "import json, sys\n"
                "out = run_book(sys.argv[1], sys.argv[2])\n"
                "bound = next(row for row in out['scorecard']['candidates'] if row['id'] == 'bound')\n"
                "print(json.dumps({'screen_ap': bound['screen_ap'], 'floor_ok': bound['floor_ok'], 'drop_reason': bound['drop_reason'], 'order': out['ranking']['order']}))\n",
                str(SCREEN_FLOOR_BOOK),
                tmp,
            ],
            env=env,
            cwd="/tests",
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout
        bound_payload = json.loads(proc.stdout.strip())
    protocol = ref_engine.load_json("/tests/inputs/protocol.json")
    book = ref_engine.load_json(str(SCREEN_FLOOR_BOOK))
    screen, runs, qrels, trust, banned = ref_engine.load_tables(book)
    expected_s, expected_r = ref_engine.evaluate_book(
        book, protocol, screen, runs, qrels, trust, banned, True
    )
    expected_bound = next(row for row in expected_s["candidates"] if row["id"] == "bound")
    assert bound_payload["screen_ap"] == expected_bound["screen_ap"] == 0.5
    assert bound_payload["floor_ok"] is True
    assert bound_payload["drop_reason"] == ""
    assert bound_payload["order"] == expected_r["order"] == ["bound"]
    lte = wrong_models.screen_lte()
    lte_bound = next(row for row in lte["candidates"] if row["id"] == "bound")
    assert lte_bound["floor_ok"] is False
    assert lte_bound["drop_reason"] == "screen_floor"
    skipped = wrong_models.skip_floors()
    assert skipped["order"] != _load_rank()["order"]
    for path in VAULTED_FILES:
        assert Path(path).is_file(), path


def test_ranking_order_and_drops() -> None:
    """Success criterion 6: published order and dropped ids match, and overlap or skipped floors change residue."""
    payload = _load_rank()
    seal = _load_seal()
    assert _sha(payload) == seal["ranking_sha256"]
    skipped = wrong_models.skip_floors()
    overlapped = wrong_models.no_overlap()
    globbed_rank = wrong_models.global_slices_ranking()
    assert skipped["order"] != payload["order"]
    assert "larch" in skipped["order"]
    assert globbed_rank["order"] != payload["order"]
    by_got = {row["id"]: row for row in _load_score()["candidates"]}
    by_ov = {row["id"]: row for row in overlapped["candidates"]}
    assert by_ov["larch"]["screen_ap"] != by_got["larch"]["screen_ap"]


def test_slice_mix_three_token() -> None:
    """Success criterion 7: slice_mix is the sorted 3-token join east,north,west."""
    payload = _load_score()
    assert payload["slice_mix"] == "east,north,west"


def test_fit_match_true() -> None:
    """Success criterion 8: fit_match is JSON boolean true and profile is full."""
    payload = _load_score()
    assert payload["fit_match"] is True
    assert payload["profile"] == "full"


def _score_screen(rows: list[dict[str, str]], banned: set[str]) -> dict[str, dict[str, Any]]:
    eligible = ref_engine.screen_rows(rows, banned)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in eligible:
        grouped.setdefault(str(row["candidate_id"]), []).append(row)
    return {
        cid: {"ap": ref_engine.q6(ref_engine.average_precision(items)), "n": len(items)}
        for cid, items in grouped.items()
    }


def test_helpers_vaulted_and_mutation() -> None:
    """Success criterion 9: helpers match the vaulted contract, and a short-profile mutation emits that profile's ranking."""
    env = os.environ.copy()
    env["PYTHONPATH"] = "/app"
    env.pop("PYTHONSAFEPATH", None)
    rows = ref_engine.load_csv("/tests/inputs/screen.csv")
    banned = {"ov.alpha", "ov.beta"}
    expected_scored = _score_screen(rows, banned)
    open_scored = _score_screen(rows, set())
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from cairnbook.mill import run_book, score_screen\n"
                "import csv, json, sys\n"
                "out = run_book(sys.argv[1], sys.argv[2])\n"
                "with open('/tests/inputs/screen.csv', newline='', encoding='utf-8') as handle:\n"
                "    scored = score_screen(list(csv.DictReader(handle)), {'ov.alpha', 'ov.beta'})\n"
                "print(json.dumps({'order': out['ranking']['order'], 'fit': out['scorecard']['fit_match'], 'n': scored['aspen']['n'], 'ap': scored['aspen']['ap']}))\n",
                str(VAULT_BOOK),
                tmp,
            ],
            env=env,
            cwd="/tests",
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout
        payload = json.loads(proc.stdout.strip())
        expected_order = _load_rank()["order"]
        assert payload["order"] == expected_order
        assert payload["fit"] is True
        assert payload["n"] == expected_scored["aspen"]["n"]
        assert ref_engine.q6(float(payload["ap"])) == expected_scored["aspen"]["ap"]
        assert open_scored["aspen"]["n"] != expected_scored["aspen"]["n"]
        mutated = json.loads(VAULT_BOOK.read_text(encoding="utf-8"))
        mutated["profile"] = "short"
        mut_path = Path(tmp) / "mut.json"
        mut_path.write_text(json.dumps(mutated), encoding="utf-8")
        mut_out = Path(tmp) / "mut"
        mut_out.mkdir()
        proc2 = subprocess.run(
            [
                sys.executable,
                "-c",
                "from cairnbook.mill import run_book\n"
                "import json, sys\n"
                "out = run_book(sys.argv[1], sys.argv[2])\n"
                "print(json.dumps({'order': out['ranking']['order'], 'profile': out['scorecard']['profile'], 'rank_ns': [row['rank_n_queries'] for row in out['scorecard']['candidates']]}))\n",
                str(mut_path),
                str(mut_out),
            ],
            env=env,
            cwd="/tests",
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc2.returncode == 0, proc2.stderr or proc2.stdout
        mut_payload = json.loads(proc2.stdout.strip())
        protocol = ref_engine.load_json("/tests/inputs/protocol.json")
        screen, runs, qrels, trust, banned_ids = ref_engine.load_tables(mutated)
        _exp_s, exp_r = ref_engine.evaluate_book(
            mutated, protocol, screen, runs, qrels, trust, banned_ids, True
        )
        assert mut_payload["profile"] == "short"
        assert mut_payload["order"] == exp_r["order"]
        assert mut_payload["order"] != expected_order
        assert mut_payload["rank_ns"] == [0] * len(mut_payload["rank_ns"])


def test_no_fit_sidecars() -> None:
    """Success criterion 10: /app/output must not contain fit sidecar names expected_scorecard.json, expected_ranking.json, or screen.csv."""
    names = {path.name for path in OUTPUT_ROOT.iterdir()} if OUTPUT_ROOT.is_dir() else set()
    assert names.isdisjoint(SIDECARS)
