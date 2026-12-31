"""La liste de toutes les courses (courses/index.json) et l'image de chacune."""
from __future__ import annotations

from pathlib import Path

from .. import compat
from ..formats import COURSE, INDEX, read_json, time_jumps, video_time
from ..season import season_week


def thumbnail(c: dict) -> dict | None:
    """Image de la carte de la course dans l'appli : une vidéo brute (sans overlay) et l'instant à y
    montrer, celui du moment retenu le plus fort, hors départ et arrivée (demande de Quentin du
    20/12). À défaut, un autre clip filmé, puis le milieu de la course entière. None sans vidéo."""
    clips, jumps = {cl.get("id"): cl for cl in c.get("clips") or [] if cl.get("fichier")}, time_jumps(c)

    def at(clip: dict, t) -> float:
        start = clip.get("video_debut_s") if clip.get("video_debut_s") is not None else clip.get("debut_s")
        # Au moins 1 s dans le clip : sa toute première image peut être noire ou un fondu.
        return round(max(1.0, video_time(t, start, jumps)), 2) if t is not None and start is not None else 1.0

    best = None
    for m in c.get("moments") or []:
        clip = clips.get(m.get("clip"))
        if not m.get("retenu") or clip is None or m.get("type") in ("depart", "arrivee"):
            continue
        if best is None or (m.get("score") or 0) > (best[0].get("score") or 0):
            best = (m, clip)
    if best is not None:
        m, clip = best
        return {"fichier": clip["fichier"], "instant_s": at(clip, m.get("peak_s") if m.get("peak_s") is not None else m.get("start_s"))}
    if clips:  # seulement le départ ou l'arrivée filmés : quelques secondes après le début du clip
        clip = next(iter(clips.values()))
        return {"fichier": clip["fichier"], "instant_s": at(clip, (clip.get("debut_s") or 0.0) + 5.0)}
    full = (c.get("videos") or {}).get("course_entiere") or {}
    if full.get("fichier"):
        length = video_time(full.get("video_fin_s") or 0, full.get("video_debut_s") or 0, jumps)
        return {"fichier": full["fichier"], "instant_s": round(max(1.0, length / 2), 2)}
    return None


def index_entry(c: dict) -> dict:
    r = c.get("resultat") or {}
    return {
        "id": c.get("id"), "date": c.get("date"), "version": c.get("version"),
        "iracing": compat.merge_info(c.get("iracing")),
        "circuit": (c.get("circuit") or {}).get("nom_affiche"), "configuration": (c.get("circuit") or {}).get("configuration"),
        "voiture": (c.get("voiture") or {}).get("nom"), "serie_id": (c.get("serie") or {}).get("id"),
        "categorie": (c.get("serie") or {}).get("categorie"),
        "season_week": season_week(c.get("date"), compat.get(c, "cles", "week_end")),
        "cles": c.get("cles"), "grille": r.get("grille"), "arrivee": r.get("arrivee"),
        "meilleur_tour_s": r.get("meilleur_tour_s"), "ecart_meilleur_tour_s": r.get("ecart_meilleur_tour_s"),
        "ecart_meilleur_tour_pct": r.get("ecart_meilleur_tour_pct"),
        "moments": sum(1 for m in c.get("moments", []) if m.get("retenu")),
        "retrospective": ((c.get("videos") or {}).get("retrospective") or {}).get("fichier"),
        "course_entiere": ((c.get("videos") or {}).get("course_entiere") or {}).get("fichier"),
        "vignette": thumbnail(c),
    }


def update_index(courses_dir: Path) -> Path:
    entries = []
    for f in sorted(Path(courses_dir).glob(f"*/{COURSE.filename}")):
        c = load(f.parent)
        if c:
            entries.append(index_entry(c))
    entries.sort(key=lambda e: e.get("date") or "", reverse=True)
    return INDEX.write(courses_dir, {"courses": entries})


def load(folder: Path) -> dict | None:
    """Lit course.json (complété au format courant) ; None s'il est absent,
    illisible ou d'un autre format. FormatError (ValueError) s'il est d'une
    version majeure plus récente que l'outil : le dire plutôt que l'ignorer."""
    c = read_json(COURSE.path(folder))
    if not isinstance(c, dict) or c.get("format") != COURSE.name:
        return None
    return COURSE.check(c)
