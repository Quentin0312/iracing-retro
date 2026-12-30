"""Vidéo de la course entière (`course_entiere.json`) : docs/format-course-entiere.md.

Écrit par la capture de la course entière (`iretro.course_entiere`, appelée par `retro`) et mis à
jour par la compression (`iretro.compression`) ; lu par la reprise du lot, le plan de montage et
l'extraction (`course_data`), qui y découpent les moments filmés par la prise unique.

Versions : 1.0 = `"version": 1` sans champ « format » (une seule caméra, seul le premier morceau
daté). 1.1 = champ « format », changements de caméra réellement faits (`camera_changes`), contrôle
de la synchro en cours de vidéo (`sync_check`), début et fin de chaque morceau ; `null` dans un
fichier 1.0, dont la caméra est celle de `camera` du début à la fin. 1.2 = `original_to_delete`
sur un morceau : originale que la compression doit encore supprimer (absent : rien à supprimer).
1.3 = `time_jumps`, les trous du replay : le jeu s'est figé pendant la course, l'heure de session y saute
d'une image à la suivante et la vidéo continue (`tape_time`) ; `[]` dans un fichier plus ancien.

Les clés d'origine restent en français (pas de renommage hors version majeure) ; les nouvelles
sont en anglais.
"""
from __future__ import annotations

from pathlib import Path

from .. import compat
from .core import Format


def _upgrade(doc: dict) -> dict:
    # 1.0 → 1.1 : une seule caméra (celle de `camera`), synchro non contrôlée en cours de vidéo
    doc.setdefault("camera_changes", None)
    doc.setdefault("sync_check", None)
    # 1.2 → 1.3 : trous du replay, aucun de connu
    doc.setdefault("time_jumps", [])
    return doc


FULL_RACE = Format(name="iretro.full-race", version="1.3", filename="course_entiere.json",
                   page="format-course-entiere.md", legacy_unnamed=True, upgrade=_upgrade)


def tape_time(t: float, jumps: list[dict]) -> float:
    """L'instant de session `t` à l'horloge de la vidéo : sans les secondes que le replay n'a pas (`time_jumps`). La vidéo met
    `tape_time(b) - tape_time(a)` secondes à aller de l'instant `a` à l'instant `b`."""
    return t - sum(min(max(t - j["from_s"], 0.0), j["to_s"] - j["from_s"]) for j in jumps)


def session_time(tape_s: float, jumps: list[dict]) -> float:
    """L'inverse de `tape_time` ; là où l'heure saute, l'image d'avant le trou."""
    t = tape_s
    for j in jumps:
        if t > j["from_s"]:
            t += j["to_s"] - j["from_s"]
    return t


def video_time(t: float, start_s: float, jumps: list[dict]) -> float:
    """Où est l'instant de session `t` dans une vidéo dont la première image est à l'instant `start_s`."""
    return tape_time(t, jumps) - tape_time(start_s, jumps)


def segment_at(doc: dict | None, start_s: float) -> dict | None:
    """Le morceau de la course entière qui contient l'instant `start_s` (temps de session) :
    `{"fichier", "debut_s", "fin_s"}` (fin `None` si inconnue : dernier morceau d'une capture
    arrêtée sans date), ou None si aucun morceau daté ne le contient. Un morceau dont la fin est
    inconnue alors que d'autres le suivent (manifeste 1.0 coupé en plusieurs fichiers) ne contient
    rien de sûr après son début : None."""
    if not doc:
        return None
    segments = [s for s in compat.as_list(doc.get("segments")) if isinstance(s, dict) and s.get("fichier")]
    if not segments and doc.get("fichier"):
        segments = [{k: doc.get(k) for k in ("fichier", "debut_s", "fin_s")}]
    for i, seg in enumerate(segments):
        debut = compat.to_float(seg.get("debut_s"))
        if debut is None:
            continue
        last = i == len(segments) - 1
        fin = compat.to_float(seg.get("fin_s"))
        if fin is None and not last:
            fin = compat.to_float(segments[i + 1].get("debut_s"))
            if fin is None:
                return None
        if fin is None and last:
            fin = compat.to_float(doc.get("fin_s"))
        if debut <= start_s and (fin is None or start_s < fin):
            return {"fichier": seg["fichier"], "debut_s": debut, "fin_s": fin}
    return None


MIN_PASSAGE_S = 0.5      # en dessous, le montage refuse un passage (montage.bornes_session)


def passage(doc: dict | None, start_s: float, end_s: float) -> dict | None:
    """Où voir le passage [start_s, end_s] dans la course entière (prise unique) :
    `{"fichier", "debut_s" (temps de session de la 1re image du fichier), "start_s", "end_s"}`.
    Un passage à cheval sur deux morceaux (iRacing a coupé la capture pendant) est coupé à la fin du
    premier, ou pris dans le suivant s'il ne reste presque rien dans le premier. None s'il n'est pas
    dans la course entière, ou s'il en reste moins de MIN_PASSAGE_S. Un trou du replay ne le coupe pas : ses
    instants se placent dans le fichier par `video_time`, avec les `time_jumps` de `doc`."""
    jumps = (doc or {}).get("time_jumps") or []
    seg = segment_at(doc, start_s)
    if seg is not None and seg["fin_s"] is not None and video_time(seg["fin_s"], start_s, jumps) < MIN_PASSAGE_S:
        start_s = seg["fin_s"]
        seg = segment_at(doc, start_s)
    if seg is None:
        return None
    end = end_s if seg["fin_s"] is None else min(end_s, seg["fin_s"])
    if video_time(end, start_s, jumps) < MIN_PASSAGE_S:
        return None
    return {"fichier": seg["fichier"], "debut_s": seg["debut_s"], "start_s": start_s, "end_s": end}


# ---------------------------------------------------------------- état de la vidéo
# Suffixe d'un morceau recompressé en HEVC par `iretro.compression` (« course_entiere-hevc.mp4 »).
COMPRESSED_SUFFIX = "-hevc"


def is_filmed(folder: str | Path) -> bool:
    """La course entière est filmée : manifeste complet et vidéos présentes. Lu par le lot (reprise),
    la capture et la page Analyses ; seule règle de « course filmée »."""
    folder = Path(folder)
    m = FULL_RACE.read(folder)
    if m is None:
        return False
    if m.get("complete") is False:          # essai court : la vraie course reste à filmer
        return False
    d, f_ = m.get("debut_s"), m.get("fin_s")
    if d is not None and f_ is not None and f_ <= d:   # manifeste faux (début périmé, essai du 19/12)
        return False
    return bool(m.get("segments")) and all((folder / Path(s["fichier"]).name).exists() for s in m["segments"])


def segment_compressed(seg: dict) -> bool:
    """Ce morceau est déjà recompressé (nom en « -hevc » ou drapeau `compresse`)."""
    return Path(seg["fichier"]).stem.endswith(COMPRESSED_SUFFIX) or seg.get("compresse") is True


def needs_compression(folder: str | Path) -> bool:
    """La compression a encore à faire : un morceau de la course entière n'est pas recompressé,
    ou son originale reste à supprimer."""
    m = FULL_RACE.read(folder)
    return m is not None and any(not segment_compressed(s) or s.get("original_to_delete")
                                 for s in m.get("segments") or [])
