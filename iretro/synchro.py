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
import statistics
import subprocess
from pathlib import Path

from .config import config

# Délai entre l'ordre de changement de caméra (SDK) et la première image qui la montre.
# Calibré le 19/12 sur le PC : coupe à +14 ms (écart 19 ms) du son de la vidéo avec 33 ms.
LATENCE_CAMERA_S = float(os.environ.get("IRETRO_LATENCE_CAMERA_MS", "20")) / 1000


DELAI_SCORES_S = 300.0   # quelques secondes de vidéo décodées : ffmpeg répond en bien moins


def _ffmpeg() -> str:
    return config().outils.ffmpeg or "ffmpeg"


def scores_de_coupe(video: Path, jusqu_a_s: float = 5.0, depuis_s: float = 0.0) -> list[tuple[float, float]]:
    """[(instant dans la vidéo, score de changement de plan 0..1)] image par image, de depuis_s
    à jusqu_a_s (en secondes depuis le début de la vidéo)."""
    debut = ["-ss", f"{depuis_s:.3f}"] if depuis_s > 0 else []
    try:
        r = subprocess.run([_ffmpeg(), "-hide_banner", *debut, "-t", f"{max(jusqu_a_s - depuis_s, 0.1):.2f}",
                            "-i", str(video), "-an",
                            "-vf", "select='gte(scene,0)',metadata=print", "-f", "null", "-"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=DELAI_SCORES_S)
    except subprocess.TimeoutExpired:
        return []               # ffmpeg sans réponse : coupe introuvable (début estimé), jamais d'attente sans fin
    # avec -ss avant -i, les instants repartent de 0 : on les remet dans le temps de la vidéo.
    # La 1re image décodée après -ss a toujours un faux score (0,05 à 0,11, essai du 20/12) :
    # elle n'a pas d'image d'avant à qui se comparer, on l'écarte.
    scores = parse_scores(r.stderr)
    if depuis_s > 0:
        scores = scores[1:]
    return [(round(t + depuis_s, 3), v) for t, v in scores]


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


# Coupe Chase / Chase reculée (changement de caméra de la course entière) : même axe, même
# décor, seule la taille de la voiture change ; le score de scène, global à l'image, reste
# faible. Mesuré le 20/12 sur 17 coupes : 0,06 à 0,15 (médiane 0,10), bruit autour de 0,014 à
# 0,042 ; toutes à moins de 0,06 s de l'instant attendu.
SEUIL_CHANGEMENT = 0.05
CONTRASTE_CHANGEMENT = 1.8


def trouver_coupe_vers(video: Path, attendu_s: float, marge_s: float = 0.25,
                       seuil: float = SEUIL_CHANGEMENT, contraste: float = CONTRASTE_CHANGEMENT) -> float | None:
    """Un changement de caméra fait en cours de vidéo (course entière), attendu vers `attendu_s`
    dans la vidéo d'après sa date : la coupe la plus franche à ± marge_s, ou None. Sert à contrôler
    la synchro sur toute la course, et à dater la vidéo si la coupe de repère du début manque.
    Une marge étroite garde le contraste : le bruit d'une fenêtre large finit par égaler une coupe
    Chase / Chase reculée."""
    depuis = max(0.0, attendu_s - marge_s - 0.5)
    fen = (max(0.0, attendu_s - marge_s), attendu_s + marge_s)
    return choisir_coupe(scores_de_coupe(video, attendu_s + marge_s + 0.5, depuis), seuil=seuil,
                         contraste=contraste, fenetre=fen)


def camera_repere(plan_camera: str, groupes: list[str]) -> str | None:
    """Une caméra très différente de celle du début du clip, pour que la coupe soit
    franche, prise parmi les seules caméras autorisées (qui suivent la voiture : ces
    images restent dans la vidéo brute). Vue arrière si on commence par une vue avant,
    sinon une vue avant. None s'il n'y en a pas : pas de repère, synchro estimée."""
    from .cameras import is_forbidden
    noms = {g.lower(): g for g in groupes if not is_forbidden(g)}
    p = (plan_camera or "").lower()
    ordre = ("chase", "far chase", "gyro") if "rear" in p else ("rear chase", "gyro", "far chase", "chase")
    for o in ordre:
        if o in noms and o != p:
            return noms[o]
    return None


class EcartHorloges:
    """Écart entre l'horloge du PC (perf_counter, celle du son enregistré) et le temps de session du
    replay (celle de l'image et des données), relevé pendant toute la capture. Il change si le
    simulateur se fige un instant ; le début, où il se fige en lançant la capture, est écarté."""

    PAS_S = 1.0            # un relevé par seconde suffit
    DEBUT_ECARTE_S = 10.0  # le temps que le lancement de la capture soit absorbé

    def __init__(self):
        self.releves: list[tuple[float, float]] = []      # (horloge du PC, écart)

    def noter(self, pc_s: float, session_s: float) -> None:
        if not self.releves or pc_s - self.releves[-1][0] >= self.PAS_S:
            self.releves.append((pc_s, pc_s - session_s))

    def _stables(self) -> list[float]:
        fin = [e for t, e in self.releves if t - self.releves[0][0] >= self.DEBUT_ECARTE_S]
        return fin or [e for _, e in self.releves[-3:]]

    def ecart(self) -> float | None:
        """L'écart médian ; None sans relevé."""
        return statistics.median(self._stables()) if self.releves else None

    def derive(self) -> float:
        """Le plus grand écart au médian, hors relevés isolés (une lecture en retard) : au-delà de
        quelques centièmes, le replay s'est figé en cours de route."""
        e = sorted(self._stables())
        if not e:
            return 0.0
        n = len(e) // 50                                   # 2 % de chaque côté
        m = statistics.median(e)
        return max(e[len(e) - 1 - n] - m, m - e[n])
