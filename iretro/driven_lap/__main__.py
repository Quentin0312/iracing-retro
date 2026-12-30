"""Mon meilleur tour d'une course, dessiné sur la carte.

  python -m iretro.driven_lap iRacingRetro/courses/<course>    une course
  python -m iretro.driven_lap --tout                           toutes les courses qui ont une télémétrie

Code de retour : 0 si tout va bien, 1 en cas d'échec, 2 si la course n'a pas de télémétrie (rien n'est écrit).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..formats import TELEMETRY
from .race import NoTelemetry, analyse_folder

NONE = 2


def summary(doc: dict) -> str:
    if not doc["laps"]:
        return f"{doc['race']} : aucun tour propre, rien à dessiner."
    lap = doc["laps"][0]
    return (f"{doc['race']} : tour {lap['lap']} en {lap['time_s']:.3f} s, {len(lap['phases'])} phases, {len(lap['gears'])} rapports, "
            f"{len(lap['techniques'])} techniques.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses de iRacingRetro/courses qui ont une télémétrie")
    a = p.parse_args(argv)
    if a.tout:
        from ..common import DATA_DIR
        folders = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob(f"*/{TELEMETRY.filename}"))
    elif a.dossier:
        folders = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout")
    code = 0
    for d in folders:
        try:
            print(summary(analyse_folder(d)))
        except NoTelemetry as e:
            print(e, file=sys.stderr)
            code = code or NONE
        except Exception as e:  # noqa: BLE001 - une course ratée n'empêche pas les autres
            code = 1
            print(f"Échec du tour dessiné pour {d} : {type(e).__name__}: {e}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
