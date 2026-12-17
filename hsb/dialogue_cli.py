"""Command line for dialogue.py: export the writer's document, sync it back (see dialogue.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from .dialogue import __doc__ as DOC, export_markdown, sync


def main(argv: list[str]) -> int:
    if len(argv) >= 1 and argv[0] == "export":
        sys.stdout.reconfigure(encoding="utf8")
        sys.stdout.write(export_markdown())
        return 0
    if len(argv) >= 2 and argv[0] == "sync":
        log = sync(Path(argv[1]).read_text(encoding="utf8"), dry="--dry" in argv)
        print("\n".join(log) if log else "변경 없음")
        return 0
    print(DOC)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
