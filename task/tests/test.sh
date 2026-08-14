#!/bin/bash
set -euo pipefail
mkdir -p /logs/verifier
write_reward() { echo "$1" > /logs/verifier/reward.txt; }
trap 'if [ ! -f /logs/verifier/reward.txt ]; then write_reward 0; fi' EXIT

unset PYTHONSAFEPATH || true
export PYTHONPATH=/app
if ! python3 -m cairnbook /app/data/book.json; then
  write_reward 0
  exit 0
fi

export PYTHONSAFEPATH=1
unset PYTHONPATH || true
cd /tests
if python3 -P -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA; then
  write_reward 1
else
  write_reward 0
fi
exit 0
