"""Lire le pilotage d'une autre voiture dans un replay : sa trajectoire, sa vitesse, ses pédales, ses rapports, ses techniques.

Un replay ne donne d'un autre pilote que son avancement sur le tour, son volant et son rapport. Le reste se voit : une caméra
l'accompagne à 60 m à sa verticale, et le sol de cette image se pose sur celui d'un de mes tours, dont je connais chaque place. Une
autre, derrière elle, voit ses feux stop.

  chain.py        d'une course à seen_laps.json (python -m iretro.seen_laps)
  race.py         quels tours lire dans une course, et lequel des miens leur sert de sol
  knowledge.py    ce que mes autres séances apprennent du circuit et de la voiture
  filming.py      filmer un tour ; camera_set.py : mes deux caméras ; film.py : un film, et son heure
  ground.py       le sol qui défile, et posé sur celui de mon tour ; place.py : où et quand chaque image a été prise
  path.py         la trajectoire ; motion.py : la vitesse et les accélérations qu'elle donne
  car_picture.py  le portrait de la voiture vue de haut ; heading.py : son angle dans chaque image, sa glisse
  lights.py       ses feux stop, quand elle en a
  pedals.py       les pédales qui expliquent ce mouvement, apprises sur mes tours
  reading.py      tout cela réuni en un tour au format commun ; checks.py : ce qui s'en vérifie sans connaître la vérité
  lap_video.py    la vidéo de son tour, à regarder à côté du mien

Le repère de la piste et la voiture image par image sont ceux de other_driver (track.py, recording.py). Demande opencv ; seul filming.py
demande iRacing. Ce que vaut la lecture, et ses bornes : docs/connaissances-appliquees.md.
"""
from __future__ import annotations

from pathlib import Path


def note() -> Path:
    """Là tant que les films d'une lecture ne sont pas effacés ; dit où ils sont."""
    from ..common import DATA_DIR
    return DATA_DIR / "etat" / "seen-laps.json"


def cut_short() -> bool:
    """La dernière lecture n'a pas rangé derrière elle : tuée net, si aucune ne vit. Se demande sans charger de quoi lire une image."""
    return note().is_file()
