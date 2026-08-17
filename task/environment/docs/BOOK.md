# Cairnbook evaluation contract

This document is normative for disclosed end states. Implement behavior that satisfies every end state below. It is not a patch checklist.

The closed suite set, closed profile set, overlap suite set, bin counts, cutoffs, floors, weights, and affine span live in `/app/data/protocol.json`. Bind the book `profile` through that table. Copying a short-profile or leaf-profile reading onto the held full book is rejected.

Fit under `/app/data/fit/` is a short-profile screen recording. `/app/data/fit_rival/` keeps the same expecteds under more than one screen ranking on that short book. `/app/data/fit_leaf/` is a rank-only recording at `ndcg_k` 5. Matching fit, fit_rival, or fit_leaf is not proof of the held full book.

## Book input

`/app/data/book.json` is a JSON object with:

- `profile` (string, one of `short`, `leaf`, `full`)
- `protocol_path` (absolute path)
- optional `screen_path` (absolute path to a screen CSV)
- optional `rank_runs_path` (absolute path to a run CSV)
- optional `rank_qrels_path` (absolute path to a qrel CSV)
- optional `trust_path` (absolute path to a trust CSV)
- optional `overlap_path` (absolute path to an overlap JSON object)
- optional `fit_book_path` (absolute path to the fit book used only for `fit_match`)

When `overlap_path` is absent or the file is missing, the overlap id set is empty. When a suite path is absent, that suite has no rows.

Run with:

```
python -m cairnbook /app/data/book.json
```

The package must write ordinary non symlink files:

- `/app/output/scorecard.json`
- `/app/output/ranking.json`

Fit check:

```
python -m cairnbook --fit-check
```

That command must stay green on the shipped tree. It is not a scoring oracle for the held book.

Write JSON as UTF-8 with sorted keys, two-space indent, and a trailing newline.

## Closed sets

Protocol `suites` is exactly `rank`, `screen`, and `trust`. Protocol `profiles` is exactly `short`, `leaf`, and `full`. Protocol `overlap_suites` is exactly `screen` and `trust`. Rank does not use the overlap id set.

`ndcg_k` is 5 on profiles `short` and `leaf` and 10 on profile `full`. `ece_bins` is 8 on profiles `short` and `leaf` and 12 on profile `full`. Those knobs are not a single constant across books.

Drop reasons are exactly `screen_floor`, `rank_floor`, and `trust_floor`. `tie_break` is exactly `screen_ap_then_id`.

## Screen rows

Screen CSV columns are `row_id`, `candidate_id`, `score`, `label`, `slice`, `overlap_id`.

A screen row is eligible when all of the following hold:

- `score` is a number and `0 <= score <= 1`
- `label` is exactly `0` or `1`
- `overlap_id` is not a member of the overlap id set

Score `0` and score `1` stay eligible. Score below `0` or above `1` is dropped. An empty `label` is dropped. Applying the overlap id set to rank rows is rejected.

Opposite readings that are forbidden:

- scoring ineligible rows
- treating overlap ids as eligible on screen or trust
- dropping overlap ids from rank
- using `score < 0` or `score < 1` as the eligibility test so that `0` or `1` is dropped
- scoring every run query on a profile that lists both screen and rank
- using the book-level `slice_mix` as every candidate's rank query set

Average precision is the mean precision at each positive eligible row after sorting by score descending then `row_id` ascending. No eligible rows or no positives yields `0.0`.

`slice_mix` is the sorted ascending comma-joined distinct nonempty `slice` strings on eligible screen rows. Encounter order is rejected.

## Rank rows

Rank run columns are `candidate_id`, `query_id`, `doc_id`, `score`. Qrel columns are `query_id`, `doc_id`, `rel` with integer `rel` in `0` through `3`.

When a profile lists both screen and rank, full-book rank is bound through that candidate's eligible screen recording. Isolated rank scoring of the run file is rejected. Rank-only profiles score every judged query. Copying a leaf-profile query reading onto the held full book is rejected.

Unjudged documents stay in cutoff slots at gain `0`. Compacting them out is rejected. Judged gain at a cutoff slot is `2^rel - 1`. Using the raw relevance integer as the gain is rejected. Queries with no judged documents are omitted. When no scored query remains, `rank_ndcg` is `0.0` and `rank_n_queries` is `0`.

Per query, ideal DCG at cutoff `k` is DCG of the list formed by sorting every qrel relevance for that query descending, then appending `k` unjudged cutoff slots at gain `0`, truncated to `k` positions. Query nDCG is run DCG divided by that ideal DCG. Candidate `rank_ndcg` is the mean query nDCG across scored queries. Using the actual run order, or only judged documents that appear in the run, as the ideal list is rejected.

## Trust rows

Trust CSV columns are `row_id`, `candidate_id`, `score`, `label`, `overlap_id`. Eligibility matches screen, including the overlap id set.

Equal-mass calibration error is required on eligible trust rows. Sort eligible rows by score ascending then `row_id` ascending. Walk that order into `ece_bins` bins. When `n` is not divisible by the bin count `b`, the first `n mod b` bins each receive one leftover row so their size is `floor(n/b)+1`, and the remaining bins receive `floor(n/b)`. Equal-width score edges are rejected. Descending score bin order is rejected. Putting leftovers on the last bins, or assigning a row to `int(i * b / n)` or `round(i * n / b)`, is rejected.

When there are no eligible trust rows, `trust_ece` is `0.0` and `trust_n` is `0`.

## Maps, floors, composite

`ece_span` is `0.25`. Mapped screen is average precision clamped to `[0, 1]`. Mapped rank is nDCG clamped to `[0, 1]`. Mapped trust is `1 - trust_ece / ece_span` clamped to `[0, 1]`.

Composite is the profile-weighted sum of mapped suite values for suites in the profile. Suites absent from the profile contribute mapped value `0` and do not run a floor.

Floors apply only to suites in the profile:

- screen fails when `screen_n == 0` or `screen_ap < floors.screen_ap`
- rank fails when `rank_n_queries == 0` or `rank_ndcg < floors.rank_ndcg`
- trust fails when `trust_n == 0` or `trust_ece > floors.trust_ece`

Equality on a screen or rank floor stays. Equality on the trust floor stays. Using `<=` on screen or rank, or `>=` on trust, is rejected. An empty eligible set on a profile suite is a floor failure even when the primary numeric is `0.0`.

Inspect floors in order `screen`, then `rank`, then `trust`. `drop_reason` is the first failure. `floor_ok` is false when any listed floor fails.

## Ranking

Keep candidates with `floor_ok` true. Sort remaining by composite descending, then screen average precision descending, then `id` ascending. `order` is that list. `dropped` is the failing ids sorted ascending. `drop_reasons` maps each dropped id to its `drop_reason`. Skipping floors, or ranking by a single screen headline such as ROC AUC, is rejected.

## Scorecard

Top level keys of `scorecard.json` are exactly `candidates`, `fit_match`, `profile`, and `slice_mix`. `candidates` is sorted by `id` ascending. Each candidate object has exactly the keys `composite`, `drop_reason`, `floor_ok`, `id`, `mapped_rank`, `mapped_screen`, `mapped_trust`, `rank_n_queries`, `rank_ndcg`, `screen_ap`, `screen_n`, `trust_ece`, and `trust_n`.

Top level keys of `ranking.json` are exactly `drop_reasons`, `dropped`, `order`, and `tie_break`.

Every numeric score field is quantized with 6 decimal `ROUND_HALF_EVEN` before emit.

`fit_match` is JSON boolean `true` when evaluating the fit book named by `fit_book_path` reproduces `/app/data/fit/expected_scorecard.json` and `/app/data/fit/expected_ranking.json`. It is not a comparison against the held book.

## Package surface

The documented public surface is `python -m cairnbook`, `run_book`, `fit_check`, and `score_screen`. `run_book(book_path, out_dir="/app/output")` writes both artifacts. `score_screen(rows, banned=None)` returns a map from candidate id to `ap` and `n` on eligible screen rows using that overlap id set. When `banned` is omitted, the overlap set is empty. The starter already implements that surface. Do not invent extra required APIs.
