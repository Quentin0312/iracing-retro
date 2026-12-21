"""Repère de synchro dans une vidéo capturée : une coupe franche de caméra.

La capture native d'iRacing démarre avec un retard variable (de quelques dizaines
de ms à plus d'une seconde, essais du 19/12) que le SDK ne signale pas. Pour savoir
à quel instant correspond la première image, on change de caméra à un instant
connu (horloge du PC et temps de session) juste après le début de la capture, puis
on retrouve cette coupe dans la vidéo. On en déduit :
- le temps de session de la première image (pour caler les moments forts) ;
- la position du son enregistré à part (pour le recaler sur l'image).

Brique indépendante : ffmpeg seulement.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .config import config

# Délai entre l'ordre de changement de caméra (SDK) et la première image qui la montre.
# Calibré le 19/12 sur le PC : coupe à +14 ms (écart 19 ms) du son de la vidéo avec 33 ms.
LATENCE_CAMERA_S = float(os.environ.get("IRETRO_LATENCE_CAMERA_MS", "20")) / 1000


def _ffmpeg() -> str:
    return config().outils.ffmpeg or "ffmpeg"


def scores_de_coupe(video: Path, jusqu_a_s: float = 5.0) -> list[tuple[float, float]]:
    """[(instant dans la vidéo, score de changement de plan 0..1)] image par image."""
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-t", f"{jusqu_a_s:.2f}", "-i", str(video), "-an",
                        "-vf", "select='gte(scene,0)',metadata=print", "-f", "null", "-"],
                       capture_output=True, text=True)
    return parse_scores(r.stderr)


def parse_scores(texte: str) -> list[tuple[float, float]]:
    out, t = [], None
    for ligne in texte.splitlines():
        m = re.search(r"pts_time:\s*([0-9.]+)", ligne)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"lavfi\.scene_score=([0-9.]+)", ligne)
        if m and t is not None:
            out.append((t, float(m.group(1))))
            t = None
    return out


def choisir_coupe(scores: list[tuple[float, float]], seuil: float = 0.12,
                  contraste: float = 3.0, fenetre: tuple[float, float] | None = None) -> float | None:
    """La coupe de repère : le plus fort changement de plan dans `fenetre` (là où elle
    peut tomber, vu le retard possible de la capture), s'il dépasse le seuil et ressort
    nettement du reste (le score suivant est `contraste` fois plus faible). Mesuré le
    19/12 : vraies coupes cockpit/Chase entre 0,17 et 0,27, le reste sous 0,05."""
    if len(scores) < 3:
        return None
    if fenetre:
        scores = [(t, v) for (t, v) in scores if fenetre[0] - 0.05 <= t <= fenetre[1] + 0.05]
        if not scores:
            return None
    t, s = max(scores, key=lambda x: x[1])
    autres = [v for (u, v) in scores if abs(u - t) > 0.1]  # la coupe peut s'étaler sur 2 images
    s2 = max(autres, default=0.0)
    if s < seuil or s < contraste * s2:
        return None
    return t


def trouver_coupe(video: Path, apres_ordre_s: float, retard_max_s: float = 1.6) -> float | None:
    """La coupe faite `apres_ordre_s` secondes après l'ordre de capture : dans la vidéo,
    elle tombe entre apres_ordre_s - retard_max_s et apres_ordre_s."""
    fen = (max(0.0, apres_ordre_s - retard_max_s), apres_ordre_s)
    return choisir_coupe(scores_de_coupe(video, apres_ordre_s + 1.0), fenetre=fen)


def camera_repere(plan_camera: str, groupes: list[str]) -> str | None:
    """Une caméra très différente de celle du début du clip, pour que la coupe soit
    franche, prise parmi les seules caméras autorisées (qui suivent la voiture : ces
    images restent dans la vidéo brute). Vue arrière si on commence par une vue avant,
    sinon une vue avant. None s'il n'y en a pas : pas de repère, synchro estimée."""
    from .highlights import is_forbidden
    noms = {g.lower(): g for g in groupes if not is_forbidden(g)}
    p = (plan_camera or "").lower()
    ordre = ("chase", "far chase", "gyro") if "rear" in p else ("rear chase", "gyro", "far chase", "chase")
    for o in ordre:
        if o in noms and o != p:
            return noms[o]
    return None
