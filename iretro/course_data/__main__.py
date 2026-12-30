"""Extraction des données durables d'une course, en ligne de commande.

  python -m iretro.course_data DOSSIER_DE_LA_COURSE
  python -m iretro.course_data --tout          toutes les courses de iRacingRetro/courses
Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import telemetrie
from ..common import DATA_DIR
from .extraction import extraire, is_up_to_date


def extract(folder: Path) -> None:
    """L'extraction d'une course, avec ma télémétrie. Elle se rattache à la course par course.json : la première fois, il est
    donc écrit, puis refait, ses points d'incident jugeant mes tours."""
    extraire(folder)
    try:
        telemetrie.garder(folder)
    except telemetrie.AucuneTelemetrie:
        return
    except Exception as e:       # .ibt illisible : l'étape de la télémétrie le redira, les données de la course restent bonnes
        print(f"Télémétrie de {folder} non lue : {type(e).__name__}: {e}", file=sys.stderr)
        return
    if not is_up_to_date(folder):
        extraire(folder)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses de iRacingRetro/courses")
    a = p.parse_args(argv)
    if a.tout:
        folders = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob("*/trace.jsonl.gz"))
    elif a.dossier:
        folders = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout")
    failed = 0
    for f in folders:
        try:
            extract(f)
        except Exception as e:
            failed += 1
            print(f"Échec de l'extraction pour {f} : {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
