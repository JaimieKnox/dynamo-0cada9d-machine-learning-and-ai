# Cainbook

Private multi-suite model evaluation book. The agent implements `/app/cainbook` so a held book writes a contract scorecard and ranking.

## Overview

Fit is a short-profile screen recording the shipped mill already matches. Held work composes overlap-id eligibility, unjudged nDCG cutoff slots, equal-mass calibration error, and floor-then-rank on a non-isomorphic full book.

## Approach

Bind the book profile through `/app/data/protocol.json`. Score only eligible rows. Drop candidates that miss a suite floor. Rank the remainder by the mapped composite.

## Environment

Python 3.13 slim image with pytest baked in. Synthetic screen, rank, and trust tables live under `/app/data`.

## Verification

Oracle installs the contract mill and runs `python -m cainbook /app/data/book.json`. Tests compare `/app/output/scorecard.json` and `/app/output/ranking.json` to vaulted goldens and check wrong-model residue.
