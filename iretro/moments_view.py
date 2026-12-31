"""Vue « Mes moments » de l'appli : mes plus belles actions, toutes courses réunies.

Le contenu a été décidé avec Quentin le 22/12 (spec de l'appli, section Page « Mes moments ») :
dépassements, batailles, incidents évités, départs et arrivées serrées ; jamais mes erreurs, sorties
de piste ni incidents, qui restent dans les pages d'analyse. Rien n'est détecté ici : tout vient
d'`events.json` (`formats.events.shown_events`) ; la vue choisit et situe, l'appli écrit les textes.

Ce qui est gardé, et l'extrait montré : `actions.py`.
Un moment qu'aucune vidéo du disque ne montre n'est pas listé : la page sert à revoir.

Mes préférés (étoile) sont dans `favorites.json` (docs/format-favoris.md), retrouvés par l'instant et
l'adversaire : les numéros d'événements peuvent changer quand les règles de détection changent.

Contrat : docs/api.md et docs/schemas/moments-view.schema.json. Bibliothèque standard seulement.
"""
from __future__ import annotations

import threading
from pathlib import Path

from .actions import SAME_MOMENT_S, SAME_PASS_S, actions, clip_window, peak_of, rival_of
from .corner_names import corner_name
from .file_lock import file_lock
from .formats import ANALYSE, COURSE, EVENTS, FAVORITES, FormatError, time_jumps, video_time
from .season import season_week
from .semaine.videos import fenetre_video

FORMAT = "iretro.moments-view"
VERSION = "1.3"

# « Sort du lot » : à partir de quand le petit plus d'un moment vaut d'être dit.
MIN_SIDE_S = 3.0
MIN_BATTLE_LAPS = 2
MIN_IRATING_GAP = 300
MIN_PLACES = 2

_cache: dict[Path, tuple[tuple, list[dict]]] = {}
_lock = threading.Lock()
FAVORITES_LOCK = "iretro-preferes.lock"      # l'envoi à la page web, un autre programme, y écrit aussi


def highlight(m: dict, irating_gap: int | None, ref_lap_s: float | None) -> dict | None:
    """Le petit plus d'un moment, seulement s'il sort du lot : un seul, le plus fort d'abord."""
    kind = m["type"]
    if kind == "finish":
        d = m.get("details") or {}
        return None if d.get("gap_s") is None else {"kind": "finish_ahead" if d.get("ahead") else "finish_behind", "value": d["gap_s"]}
    if kind == "start":
        return None   # les places gagnées sont déjà dites
    if "last_lap" in (m.get("tags") or []):
        return {"kind": "last_lap", "value": None}
    before, after = m.get("position_before"), m.get("position_after")
    if kind == "overtake" and before is not None and after is not None and before - after >= MIN_PLACES:
        return {"kind": "places", "value": before - after}
    side = m["side"]
    if side and side["end_s"] - side["start_s"] >= MIN_SIDE_S:
        return {"kind": "side_by_side", "value": round(side["end_s"] - side["start_s"], 1)}
    if m["battle"] and ref_lap_s:
        end = m["battle"]["end_s"] if kind == "battle" else peak_of(m)
        laps = int((end - m["battle"]["start_s"]) / ref_lap_s)
        if laps >= MIN_BATTLE_LAPS:
            return {"kind": "battle_laps", "value": laps}
    if kind != "avoidance" and irating_gap is not None and irating_gap >= MIN_IRATING_GAP:
        return {"kind": "irating", "value": irating_gap}
    return None


def corner_at(analyse: dict | None, circuit_id: int | None, t: float) -> dict | None:
    """Le virage où était ma voiture (même découpage que La semaine) et son nom ; « V4 » sans vrai nom."""
    where = next((p.get("virage") for p in (analyse or {}).get("passages") or []
                  if p.get("debut_s") is not None and p.get("fin_s") is not None and p["debut_s"] <= t < p["fin_s"]), None)
    if where is None:
        return None
    cut = ((analyse or {}).get("decoupage") or {}).get("virages") or []
    return {"id": where, "name": corner_name(circuit_id, next((c for c in cut if c.get("id") == where), {"id": where}))}


def race_moments(folder: Path) -> list[dict]:
    """Les moments d'une course, chacun avec les vidéos qui le montrent (`videos`, clips d'abord)."""
    course, events = COURSE.read(folder), EVENTS.read(folder)
    if course is None or events is None:
        return []
    analyse = ANALYSE.read(folder)
    track, me = course.get("circuit") or {}, course.get("pilote") or {}
    irating = {v.get("car_idx"): v.get("irating") for v in course.get("voitures") or []}
    ref_lap_s = (course.get("chrono") or {}).get("tour_reference_s")
    race, jumps = course.get("id") or folder.name, time_jumps(course)
    out = []
    for m in actions(events):
        peak, rival = peak_of(m), rival_of(m)
        # la vidéo se choisit sur l'action, puis l'extrait s'y découpe : ses marges n'écartent aucune vidéo
        videos, seen, _ = fenetre_video(course, m["from_s"], m["to_s"], peak)
        start, end = clip_window(m)
        lead, last = (video_time(t, seen, jumps) for t in (start, end))
        mine, theirs = irating.get(me.get("car_idx")) or me.get("irating"), irating.get(rival)
        out.append({
            "id": f"{race}/{m['id']}", "race": race, "event": m["id"], "date": course.get("date"),
            "season_week": season_week(course.get("date"), (course.get("cles") or {}).get("week_end")),
            "track": track.get("nom_affiche") or track.get("nom"), "car": (course.get("voiture") or {}).get("nom"),
            "type": m["type"], "kind": m["kind"], "tags": list(m.get("tags") or []),
            "counted": m.get("counted"), "my_reaction": m.get("my_reaction"),
            "lap": m.get("lap"), "corner": corner_at(analyse, track.get("id"), peak) if m["type"] not in ("start", "finish") else None,
            "opponent": (m.get("opponent") or {}).get("name"), "opponent_car_idx": rival,
            "position_before": m.get("position_before"), "position_after": m.get("position_after"),
            "highlight": highlight(m, theirs - mine if mine and theirs else None, ref_lap_s),
            "start_s": round(start, 2), "end_s": round(end, 2), "peak_s": round(peak, 2),
            "videos": [{"path": v["fichier"], "start_s": round(v["debut_video_s"] + lead, 3),
                        "end_s": round(v["debut_video_s"] + last, 3), "peak_s": v["peak_video_s"]} for v in videos],
        })
    return out


def _cached(folder: Path) -> list[dict]:
    """`race_moments`, refait seulement si un des fichiers lus a changé."""
    key = tuple(p.stat().st_mtime_ns if p.is_file() else None for p in (f.path(folder) for f in (COURSE, EVENTS, ANALYSE)))
    with _lock:
        hit = _cache.get(folder)
    if hit and hit[0] == key:
        return hit[1]
    found = race_moments(folder)
    with _lock:
        _cache[folder] = (key, found)
    return found


def _moments(root: Path) -> list[dict]:
    """Tous mes moments qu'une vidéo du disque montre : la course la plus récente d'abord, et chaque course
    dans l'ordre où je l'ai vécue (une remontée se revoit de P8 à P5, pas à l'envers)."""
    out = []
    for path in (Path(root) / "courses").glob(f"*/{COURSE.filename}"):
        for m in _cached(path.parent):
            video = next((v for v in m["videos"] if (Path(root) / v["path"]).is_file()), None)
            if video:
                # une vidéo qui commence après le début de l'extrait : il part avec elle, des deux côtés
                late = max(0.0, -video["start_s"])
                out.append({**{k: v for k, v in m.items() if k != "videos"}, "start_s": round(m["start_s"] + late, 2),
                            "video": {**video, "start_s": round(video["start_s"] + late, 3)}})
    out.sort(key=lambda m: m["start_s"])
    return sorted(out, key=lambda m: (m["date"] or "", m["race"]), reverse=True)


# ---------------------------------------------------------------- mes préférés

def _favorites(root: Path) -> list[dict]:
    """Les étoiles gardées. Un fichier présent mais illisible lève une erreur : l'ignorer ferait perdre
    toutes les étoiles à la prochaine posée."""
    if not FAVORITES.path(root).exists():
        return []
    try:
        return list(FAVORITES.load(root).get("favorites") or [])
    except FileNotFoundError as e:
        raise FormatError(str(e)) from e


def _starred(moments: list[dict], stars: list[dict]) -> dict[str, dict]:
    """L'étoile de chaque moment qui en a une : même course, même adversaire, au même instant, à quelques
    secondes près. Le type peut avoir changé (un dépassement requalifié en incident évité) : il passe
    d'abord, sans être exigé. Une étoile ne sert qu'à un moment : une bataille et l'arrivée qui la suit
    de près, face au même pilote, gardent chacune la leur. Deux voitures passées d'un coup ne font qu'un
    moment (`actions`) : l'étoile de l'une vaut pour l'autre."""
    by_race: dict[str, list[dict]] = {}
    for m in moments:
        by_race.setdefault(m["race"], []).append(m)
    pairs = [(s["type"] != m["type"], abs(s["peak_s"] - m["peak_s"]), m["id"], i)
             for i, s in enumerate(stars) for m in by_race.get(s["race"], [])
             if abs(s["peak_s"] - m["peak_s"]) <= (SAME_MOMENT_S if s.get("opponent_car_idx") == m["opponent_car_idx"]
                                                   else SAME_PASS_S if s["type"] == m["type"] == "overtake" else -1)]
    found: dict[str, dict] = {}
    used: set[int] = set()
    for _, _, moment, i in sorted(pairs):
        if moment not in found and i not in used:
            found[moment] = stars[i]
            used.add(i)
    return found


def build(root: Path) -> dict:
    """La vue : tous mes moments, chacun avec son étoile."""
    moments = _moments(Path(root))
    starred = _starred(moments, _favorites(Path(root)))
    return {"format": FORMAT, "version": VERSION,
            "moments": [{**m, "favorite": m["id"] in starred} for m in moments]}


def _pick(moments: list[dict], moment_id: object) -> dict:
    m = next((m for m in moments if m["id"] == moment_id), None)
    if m is None:
        raise LookupError(moment_id)
    return m


def find(root: Path, moment_id: object) -> dict:
    """Le moment `moment_id`, avec la vidéo du disque qui le montre. LookupError s'il n'existe pas (ou plus)."""
    return _pick(_moments(Path(root)), moment_id)


def set_favorite(root: Path, body: dict) -> dict:
    """Pose ou retire l'étoile du moment `id`. LookupError s'il n'existe pas (ou plus),
    ValueError si la demande ne dit pas laquelle des deux."""
    root, wanted = Path(root), body.get("favorite")
    if not isinstance(wanted, bool):
        raise ValueError("favorite : true ou false attendu")
    moments = _moments(root)
    m = _pick(moments, body.get("id"))
    with _lock, file_lock(FAVORITES_LOCK, 10) as mine:
        if not mine:
            raise OSError("le fichier est déjà en train d'être écrit")
        stars = _favorites(root)
        star = _starred(moments, stars).get(m["id"])
        if wanted and star is None:
            stars.append({k: m[k] for k in ("race", "type", "peak_s", "opponent_car_idx")})
        elif not wanted and star is not None:
            stars.remove(star)
        FAVORITES.write(root, {"favorites": stars})
    return {"id": m["id"], "favorite": wanted}


def apply_stars(root: Path, changes: list[dict]) -> int:
    """Reprend les étoiles posées ou retirées sur la page web ({race, type, peak_s, opponent_car_idx, favorite},
    dans l'ordre). Le moment est retrouvé comme une étoile gardée ; disparu depuis, son étoile est ignorée.
    Rend combien ont été reprises."""
    root, taken = Path(root), 0
    if not changes:
        return 0
    moments = _moments(root)
    for change in changes:
        moment = next(iter(_starred(moments, [change])), None)
        if moment is not None:
            set_favorite(root, {"id": moment, "favorite": change["favorite"]})
            taken += 1
    return taken
