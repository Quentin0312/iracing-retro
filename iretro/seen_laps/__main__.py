"""Le meilleur tour du plus rapide d'une course, lu dans le replay seul, pour le comparer au mien sur la carte.

  python -m iretro.seen_laps iRacingRetro/courses/<course>               le plus rapide, et mon meilleur tour si ma télémétrie manque
  python -m iretro.seen_laps iRacingRetro/courses/<course> --controle    et mon meilleur tour dans tous les cas, lu comme celui d'un autre
  python -m iretro.seen_laps iRacingRetro/courses/<course> --video       seulement la vidéo des tours déjà lus, s'ils ne l'ont pas

Ouvre le replay avec mes caméras de mesure, filme, referme iRacing, lit les films, puis écrit seen_laps.json (docs/format-tour.md). Un
tour qui rate un contrôle (checks.py) n'est pas écrit. Aucune analyse ne part pendant ce temps, et rien ne se filme pendant une analyse.

Code de retour : 0 si tout va bien, 1 en cas d'échec, 2 s'il n'y a rien à lire (personne de plus rapide, pas assez de mes tours : rien
n'est écrit), et ceux de `iretro.retro` si iRacing ne peut pas s'ouvrir à l'écran.
"""
from __future__ import annotations

import argparse
import sys
import time
from contextlib import nullcontext
from pathlib import Path

NONE = 2


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--controle", action="store_true", help="lire aussi mon meilleur tour, sans rien de ma télémétrie")
    p.add_argument("--garder-films", action="store_true", help="ne pas supprimer les films une fois lus")
    p.add_argument("--sans-filmer", action="store_true", help="relire les films gardés")
    p.add_argument("--video", action="store_true", help="filmer seulement, pour les regarder, les tours déjà lus")
    p.add_argument("--lot", action="store_true", help="appelé par l'analyse, qui tient déjà le verrou : rien si le plus rapide est déjà lu et filmé")
    a = p.parse_args(argv)
    from ..batch_state import Lock
    from ..common import DATA_DIR, arret_propre, lower_priority
    from ..other_driver.track import NotEnoughLaps
    from .chain import film_laps, read_race
    from .knowledge import NotEnoughKnown
    from .race import NothingToRead, is_up_to_date
    arret_propre()
    lower_priority()
    try:
        if a.lot and is_up_to_date(a.dossier):
            return 0
        with nullcontext() if a.sans_filmer or a.lot else Lock(DATA_DIR / "lot"):
            if a.video:
                return 0 if film_laps(a.dossier, say=log) else 1
            laps = read_race(a.dossier, control=a.controle, film=not a.sans_filmer, keep=a.garder_films, say=log)
    except (NothingToRead, NotEnoughKnown, NotEnoughLaps) as e:
        log(f"Rien à lire : {e}.")
        return NONE
    except Exception as e:  # noqa: BLE001 - le journal du lot dit pourquoi, sans trace d'appels
        log(f"Échec de la lecture : {type(e).__name__}: {e}")
        return 1
    return 0 if laps else 1


if __name__ == "__main__":
    sys.exit(main())
