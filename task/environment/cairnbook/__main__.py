from __future__ import annotations

import sys

from cairnbook.mill import fit_check, run_book


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--fit-check"]:
        return fit_check()
    if len(args) != 1:
        print("usage: python -m cairnbook /app/data/book.json", file=sys.stderr)
        print("       python -m cairnbook --fit-check", file=sys.stderr)
        return 2
    run_book(args[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
