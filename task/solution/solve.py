#!/usr/bin/env python3
"""Oracle: install the contract mill then run the held book."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = Path("/app/cairnbook")
SRC = Path(__file__).resolve().parent / "cairnbook"


def main() -> int:
    if APP.exists():
        shutil.rmtree(APP)
    shutil.copytree(SRC, APP)
    env = os.environ.copy()
    env["PYTHONPATH"] = "/app"
    proc = subprocess.run(
        [sys.executable, "-m", "cairnbook", "/app/data/book.json"],
        cwd="/app",
        env=env,
        check=False,
    )
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
