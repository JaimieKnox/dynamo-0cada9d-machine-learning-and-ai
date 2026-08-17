Implement `/app/cairnbook` so it obeys `/app/docs/BOOK.md`.

The package already runs. This command stays green on the shipped tree:

`python -m cairnbook --fit-check`

Keep that fit check green. Matching fit alone is not enough for the held book.

The held book is `/app/data/book.json`. After the mill satisfies the contract, run:

`python -m cairnbook /app/data/book.json`

That run must write `/app/output/scorecard.json` and `/app/output/ranking.json`.

Read `/app/docs/BOOK.md` first. Then read `/app/data/protocol.json` for the closed suite table, `/app/data/fit/` and `/app/data/fit_rival/` as underdetermined short-profile recordings, `/app/data/fit_leaf/` as a rank-only `ndcg_k` 5 recording, and `/app/data/book.json` for the held full book. Fit expected files are not a held answer key.

The documented public package surface is `python -m cairnbook`, `run_book`, `fit_check`, and `score_screen`. The starter already implements that surface. Bind the book profile through the protocol table. Do not invent extra required APIs.

Success criteria:

1. `/app/output/scorecard.json` is an ordinary non symlink file whose top level keys are exactly `candidates`, `fit_match`, `profile`, and `slice_mix`.
2. `/app/output/ranking.json` is an ordinary non symlink file whose top level keys are exactly `drop_reasons`, `dropped`, `order`, and `tie_break`.
3. `candidates` is sorted by `id` and each object has exactly the keys `composite`, `drop_reason`, `floor_ok`, `id`, `mapped_rank`, `mapped_screen`, `mapped_trust`, `rank_n_queries`, `rank_ndcg`, `screen_ap`, `screen_n`, `trust_ece`, and `trust_n`.
4. Numeric score fields equal the contract values after 6 decimal `ROUND_HALF_EVEN` quantization.
5. `floor_ok` and `drop_reason` equal the contract floor outcomes, including empty eligible sets on a profile suite.
6. `order` and `dropped` equal the contract published ranking after floors.
7. `slice_mix` equals the sorted comma-joined distinct eligible screen slice strings.
8. `fit_match` is JSON boolean `true`, and `profile` equals `full`.
9. Public helpers `run_book`, `fit_check`, and `score_screen` agree with the contract on vaulted `/tests/inputs` books. A vaulted book mutated to profile `short` must emit that book's short-profile ranking. An arbitrary order that only differs from the full book is rejected.
10. `/app/output` must not contain fit sidecar names `expected_scorecard.json`, `expected_ranking.json`, or `screen.csv`.
