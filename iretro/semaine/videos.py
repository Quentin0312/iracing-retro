"""Où revoir un moment ou un tour dans les vidéos d'une course."""
from __future__ import annotations

from ..formats import time_jumps, video_sources, video_time, videos_covering
from ..values import rounded
from .donnees import CourseSemaine
from .valeurs import ma_voiture

MARGE_VIDEO_S = (8.0, 4.0)   # dépassement : si la vidéo ne couvre pas tout le moment, au moins ça autour du pic


def fenetre_video(manifeste: dict, debut: float, fin: float, pic: float | None = None
                  ) -> tuple[list[dict], float, float]:
    """Vidéos brutes qui montrent [debut, fin] en entier, clips d'abord (ils ont
    les meilleures caméras). À défaut, celles qui montrent au moins la fenêtre
    autour de l'instant fort `pic` (MARGE_VIDEO_S) : la fenêtre renvoyée est
    alors réduite à celle-là. `peak_video_s` : où tombe cet instant dans la vidéo."""
    sources = [s for s in video_sources(manifeste) if s["fin"] > s["debut"]]
    vids = videos_covering(sources, debut, fin)
    if not vids and pic is not None:
        a, b = max(debut, pic - MARGE_VIDEO_S[0]), min(fin, pic + MARGE_VIDEO_S[1])
        vids = videos_covering(sources, a, b)
        if vids:
            debut, fin = a, b
    if pic is not None:
        vids = [{**v, "peak_video_s": rounded(v["debut_video_s"] + video_time(pic, debut, time_jumps(manifeste)))} for v in vids]
    return sorted(vids, key=lambda v: v["source"] != "clip"), debut, fin


def videos_moment(manifeste: dict, debut: float, fin: float, pic: float | None = None) -> list[dict]:
    return fenetre_video(manifeste, debut, fin, pic)[0]


def video_tour(c: CourseSemaine, n: int) -> list[dict]:
    tr = next((t for t in ma_voiture(c.manifeste).get("tours") or [] if t.get("n") == n), None)
    if not tr or tr.get("debut_s") is None or tr.get("fin_s") is None:
        return []
    return videos_moment(c.manifeste, tr["debut_s"], tr["fin_s"])
