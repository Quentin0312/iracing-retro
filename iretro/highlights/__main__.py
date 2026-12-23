"""Moments forts d'une course à partir de sa trace, en ligne de commande.

  python -m iretro.highlights trace.jsonl.gz [-o moments.json] [--score-min 25]

Les événements sont calculés depuis la trace seule.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..formats import MOMENTS, write_json
from ..trace import load
from .document import detect, filter_score
from .texts import summary


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("trace", help="fichier de trace .jsonl ou .jsonl.gz")
    p.add_argument("-o", "--output", help="fichier JSON de sortie (défaut : <trace>.moments.json)")
    p.add_argument("--score-min", type=int, default=25, help="score minimum d'un moment (défaut 25)")
    a = p.parse_args(argv)
    result = filter_score(detect(load(a.trace)), a.score_min)
    out = Path(a.output) if a.output else Path(str(a.trace).replace(".gz", "").replace(".jsonl", "") + ".moments.json")
    write_json(out, MOMENTS.stamp(result))   # le fichier demandé, quel que soit son nom
    print(summary(result))
    print(f"\nÉcrit : {out}")


if __name__ == "__main__":
    sys.exit(main())
