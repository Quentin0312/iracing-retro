"""python -m iretro.events DOSSIER_DE_LA_COURSE : calcule events.json à partir de la trace."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import build


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dossier", type=Path, help="dossier de la course (celui qui contient trace.jsonl.gz)")
    a = p.parse_args(argv)
    build(a.dossier)
    return 0


if __name__ == "__main__":
    sys.exit(main())
