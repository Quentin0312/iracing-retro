"""Vue « Mes moments » de l'appli : mes plus belles actions, toutes courses réunies.

Le contenu a été décidé avec Quentin le 22/12 (spec de l'appli, section Page « Mes moments ») :
dépassements, batailles, incidents évités, départs et arrivées serrées ; jamais mes erreurs, sorties
de piste ni incidents, qui restent dans les pages d'analyse. Rien n'est détecté ici : tout vient
d'`events.json` (`formats.events.shown_events`) ; la vue choisit et situe, l'appli écrit les textes.

Ce qui est gardé (`actions`) :
  - un dépassement qui compte (`counted`), ou une voiture en perdition passée en évitant son incident.
    Repris par le même pilote avant la fin de l'extrait, il finirait sur la place perdue : c'est leur
    bataille qui est montrée. Pendant l'extrait d'un départ montré, c'est le départ qui le montre ;
  - un incident évité, sans faute de ma part à ce moment-là (`_caught`) ; deux voitures
    du même accident n'en font qu'un ;
  - une bataille où il se passe quelque chose (côte à côte, place échangée, ou attaque dans le dernier
    tour : un pilote resté derrière moi n'est jamais à l'image), sans faute de ma part dans l'extrait. Rouler derrière quelqu'un, c'est de la pression, pas une action. Quand
    elle finit par mon dépassement, c'est le dépassement qui est montré, avec la bataille en petit plus ;
  - un départ qui me fait gagner des places ;
  - une arrivée serrée.
Un moment qu'aucune vidéo du disque ne montre n'est pas listé : la page sert à revoir.

Mes préférés (étoile) sont dans `favorites.json` (docs/format-favoris.md), retrouvés par l'instant et
l'adversaire : les numéros d'événements peuvent changer quand les règles de détection changent.

Contrat : docs/api.md et docs/schemas/moments-view.schema.json. Bibliothèque standard seulement.
"""
from __future__ import annotations

import threading
from pathlib import Path

from .corner_names import corner_name
from .formats import ANALYSE, COURSE, EVENTS, FAVORITES, FormatError
from .formats.events import FAULT_KINDS, shown_events
from .season import season_week
from .semaine.moments import APRES_PIC_S, AVANT_PIC_S, MOMENT_LONG_S
from .semaine.videos import fenetre_video

FORMAT = "iretro.moments-view"
VERSION = "1.1"

BATTLE_JOIN_S = 10.0         # deux batailles face au même pilote à moins de 10 s n'en font qu'une (comme la frise)
SIDE_MARGIN_S = 5.0          # une bataille se montre à son plus long côte à côte, 5 s avant et après
SIDE_BEFORE_PASS_S = 15.0    # le côte à côte d'un dépassement : dans les 15 s d'avant
PASS_SEEN_S = 0.5            # la voiture en perdition se voit juste avant que je la passe
AFTER_PEAK_S, BEFORE_FAULT_S = 2.0, 2.0   # un extrait s'arrête avant ma faute qui suit, mais montre l'action
# L'extrait montré (`clip_window`) : l'action arrive vite (Quentin, 22/12 : « il faut attendre longtemps »).
# L'appli le joue tel quel, sans rien ajouter.
CLIP_LEAD_S = 3.0            # avant que l'action commence : le côte à côte, l'ennui de la voiture évitée
PASS_LEAD_S, PASS_LEAD_MAX_S = 4.0, 8.0   # avant l'instant où je passe : au moins, au plus
DODGE_LEAD_S = 5.0           # une voiture en perdition passée : son ennui commence un peu avant
START_LEAD_S = 2.0           # les feux s'éteignent
FINISH_LEAD_S = 5.0
ATTACK_LEAD_S = 6.0          # bataille sans côte à côte : autour de son instant fort
CLIP_TAIL_S = 4.0            # après l'instant fort
SIDE_TAIL_S = 3.0            # après un côte à côte de bataille
SIDE_TO_PASS_S = 8.0         # un côte à côte qui finit par ma place gagnée peu après la montre aussi
# « Sort du lot » : à partir de quand le petit plus d'un moment vaut d'être dit.
MIN_SIDE_S = 3.0
MIN_BATTLE_LAPS = 2
MIN_IRATING_GAP = 300
MIN_PLACES = 2
SAME_MOMENT_S = 5.0          # une étoile retrouve son moment à moins de 5 s, face au même adversaire

_cache: dict[Path, tuple[tuple, list[dict]]] = {}
_lock = threading.Lock()


def _peak(e: dict) -> float:
    return e["peak_s"] if e.get("peak_s") is not None else e["start_s"]


def _rival(e: dict) -> int | None:
    return (e.get("opponent") or {}).get("car_idx")


def join_battles(events: list[dict]) -> list[dict]:
    """Mes batailles, celles face au même pilote réunies quand elles se suivent de près : le début et la
    fin du groupe, tous ses moments, et l'identité de la mieux notée."""
    groups: list[dict] = []
    for e in sorted((e for e in events if e.get("kind") == "battle"), key=lambda e: e["start_s"]):
        g = next((g for g in groups if _rival(g) == _rival(e) and e["start_s"] <= g["end_s"] + BATTLE_JOIN_S), None)
        if g is None:
            groups.append(dict(e, children=list(e.get("children") or []), changes=0))
            g = groups[-1]
        else:
            joined = {"start_s": g["start_s"], "end_s": max(g["end_s"], e["end_s"]), "changes": g["changes"],
                      "children": g["children"] + list(e.get("children") or []),
                      "tags": sorted({*(g.get("tags") or []), *(e.get("tags") or [])})}
            if (e.get("score") or 0) > (g.get("score") or 0):
                g.update(e)
            g.update(joined)
        g["changes"] += (e.get("details") or {}).get("position_changes") or 0
    return groups


def _longest_side(sides: list[dict]) -> dict | None:
    return max(sides, key=lambda s: s["end_s"] - s["start_s"], default=None)


def _last_lap_start(doc: dict) -> float | None:
    """Le début de mon dernier tour, si j'ai fini la course."""
    race = doc.get("race") or {}
    if race.get("finish_s") is None:
        return None
    known = next((lap.get("start_s") for lap in doc.get("laps") or [] if lap.get("n") == race.get("laps")), None)
    if known is not None:
        return known
    return race["finish_s"] - race["ref_lap_s"] if race.get("ref_lap_s") else None


def _lap_at(doc: dict, t: float) -> int | None:
    return next((lap.get("n") for lap in doc.get("laps") or [] if lap["start_s"] <= t < lap["end_s"]), None)


def _caught(avoided: dict, fault: dict) -> bool:
    """Ma faute dit que cet incident ne m'a pas épargné. Une faute finie avant l'instant fort n'a rien à
    y voir ; mordre l'herbe pour passer, en gagnant la place, c'est encore éviter."""
    before, after = avoided.get("position_before"), avoided.get("position_after")
    if fault["kind"] == "off_track" and before is not None and after is not None and after < before:
        return False
    return fault["start_s"] <= avoided["to_s"] and fault["end_s"] >= _peak(avoided)


def actions(events_doc: dict | None) -> list[dict]:
    """Mes belles actions d'une course, dans l'ordre du temps : l'événement, plus `type`, la partie à
    montrer (`from_s`, `to_s`), la bataille qui a mené à un dépassement (`battle`) et le plus long côte
    à côte (`side`)."""
    every = [e for e in (events_doc or {}).get("events") or [] if e.get("start_s") is not None and e.get("end_s") is not None]
    listed = shown_events(dict(events_doc or {}, events=every))
    shown = [e for e in listed if e["part_of"] is None]
    sides = {e["id"]: e for e in every if e.get("kind") == "side_by_side"}
    attacks = {e["id"]: e for e in every if e.get("kind") == "attack"}
    lost = [(_rival(e), _peak(e)) for e in every if e.get("kind") == "overtaken"]
    faults = [(e["start_s"], e["end_s"]) for e in every if e.get("kind") in FAULT_KINDS]
    battles = join_battles(shown)
    out = []
    for e in shown:
        kind, peak = e["kind"], _peak(e)
        extra: dict = {"battle": None, "side": None, "from_s": e["start_s"], "to_s": e["end_s"]}
        if kind == "overtake":
            avoided = e.get("counted") is False and e.get("my_reaction") in ("reaction", None)
            if e.get("counted") is False and not avoided:
                continue
            if not avoided and any(car == _rival(e) and peak < t <= e["end_s"] for car, t in lost):
                continue   # il me repasse avant la fin de l'extrait
            extra["type"] = "avoidance" if avoided else "overtake"
            extra["battle"] = next((b for b in battles if _rival(b) == _rival(e)
                                    and b["start_s"] <= peak <= b["end_s"] + BATTLE_JOIN_S), None)
            before = [s for s in sides.values() if _rival(s) == _rival(e) and s["end_s"] >= peak - SIDE_BEFORE_PASS_S and s["start_s"] <= peak]
            extra["side"] = _longest_side(before)
            # le côte à côte qui mène au dépassement, pas forcément le plus long
            extra["approach_s"] = min((s["start_s"] for s in before if s["end_s"] >= peak - CLIP_LEAD_S), default=None)
        elif kind == "avoidance":
            extra["type"] = "avoidance"
            # l'instant fort est celui où je passe la voiture en perdition, pas le début de son ennui ;
            # sans place gagnée, celui où j'arrive à sa hauteur (l'écart qui nous séparait)
            extra["trouble_s"] = peak
            passed = next((c for c in listed if c["part_of"] == e["id"] and c["kind"] == "overtake" and _rival(c) == _rival(e)), None)
            if passed:
                extra.update(peak_s=max(peak, _peak(passed) - PASS_SEEN_S), to_s=max(e["end_s"], passed["end_s"]))
            else:
                extra["peak_s"] = min(e["end_s"], peak + ((e.get("details") or {}).get("gap_s") or 0))
        elif kind == "start":
            if ((e.get("details") or {}).get("places_first_lap") or 0) <= 0:
                continue
            # l'extrait part des feux (`peak_s`) : la grille immobile d'avant n'a rien à montrer
            extra.update(type="start", from_s=peak, to_s=min(e["end_s"], peak + MOMENT_LONG_S))
            extra["last_gain_s"] = max((_peak(o) for o in every if o.get("kind") == "overtake" and o.get("counted")
                                        and peak <= _peak(o) <= extra["to_s"]), default=None)
        elif kind == "close_finish":
            extra["type"] = "finish"
        else:
            continue
        m = {**e, **extra}
        if m["type"] == "avoidance" and any(_caught(m, f) for f in every if f.get("kind") in FAULT_KINDS):
            continue   # pris dedans : cela reste dans les pages d'analyse
        after = min((f["start_s"] for f in every if f.get("kind") in FAULT_KINDS and _peak(f) > _peak(m)), default=None)
        if after is not None:
            m["to_s"] = min(m["to_s"], max(_peak(m) + AFTER_PEAK_S, after - BEFORE_FAULT_S))
        out.append(m)
    passes: dict[str, list[float]] = {}
    for m in out:
        if m["type"] == "overtake" and m["battle"]:
            passes.setdefault(m["battle"]["id"], []).append(_peak(m))
    # deux voitures du même accident : un seul incident évité, le mieux noté
    avoidances: list[dict] = []
    for m in sorted((m for m in out if m["type"] == "avoidance"), key=lambda m: -(m.get("score") or 0)):
        if any(abs(_peak(k) - _peak(m)) <= SAME_MOMENT_S for k in avoidances):
            out.remove(m)
        else:
            avoidances.append(m)
    starts = [(m["from_s"], m["to_s"]) for m in out if m["type"] == "start"]
    out = [m for m in out if m["type"] != "overtake" or not any(a <= _peak(m) <= z for a, z in starts)]
    last_lap_s = _last_lap_start(events_doc or {})
    for b in battles:
        side, peak = _longest_side([sides[c] for c in b["children"] if c in sides]), _peak(b)
        last_lap = last_lap_s is not None and b["end_s"] > last_lap_s and "last_lap" in (b.get("tags") or [])
        # sans côte à côte ni place échangée, il faut que je l'attaque : derrière moi, il n'est jamais à l'image
        attack = max((attacks[c] for c in b["children"] if c in attacks and last_lap and _peak(attacks[c]) >= last_lap_s),
                     key=lambda e: e.get("score") or 0, default=None)
        if not (side or b["changes"] or attack):
            continue
        if side:
            peak = _peak(side)
            a, z = side["start_s"] - SIDE_MARGIN_S, side["end_s"] + SIDE_MARGIN_S
        else:
            if attack and not b["changes"]:
                peak = _peak(attack)
            a, z = max(b["start_s"], peak - AVANT_PIC_S), min(b["end_s"], peak + APRES_PIC_S)
        if any(start <= z and end >= a for start, end in faults):
            continue
        # finie par mon dépassement, ou montrée au même instant que lui : c'est lui qu'on montre
        if any(t >= b["end_s"] - BATTLE_JOIN_S or a <= t <= z for t in passes.get(b["id"], [])):
            continue
        gain = min((_peak(o) for o in every if side and o.get("kind") == "overtake" and o.get("counted") and _rival(o) == _rival(b)
                    and side["end_s"] < _peak(o) <= side["end_s"] + SIDE_TO_PASS_S
                    and not any(start <= _peak(o) + CLIP_TAIL_S and end >= a for start, end in faults)), default=None)
        # « dernier tour » vaut pour l'extrait montré, pas pour toute la bataille
        tags = [t for t in b.get("tags") or [] if t != "last_lap" or (last_lap and peak >= last_lap_s)]
        # la place d'une bataille n'est pas la sienne : elle change avec tout ce qui s'y passe
        out.append({**b, "type": "battle", "battle": b, "side": side, "gain_s": gain, "from_s": a, "to_s": z, "tags": tags,
                    "peak_s": peak, "lap": _lap_at(events_doc or {}, peak) or (side or b).get("lap"), "position_before": None, "position_after": None})
    return sorted(out, key=lambda m: (m["from_s"], m["id"]))


def clip_window(m: dict) -> tuple[float, float]:
    """L'extrait à montrer d'une action : quelques secondes avant qu'elle commence, un peu après son instant
    fort. Le choix des actions, lui, se fait sur `from_s` et `to_s`, plus larges."""
    kind, peak, side = m["type"], _peak(m), m["side"]
    start, end = peak - PASS_LEAD_S, peak + CLIP_TAIL_S
    if kind == "start":
        # jusqu'à la dernière place gagnée ; si aucun dépassement n'a été relevé, tout l'extrait
        start = max(m["start_s"], peak - START_LEAD_S)
        end = m["to_s"] if m.get("last_gain_s") is None else m["last_gain_s"] + CLIP_TAIL_S
    elif kind == "finish":
        start = peak - FINISH_LEAD_S
    elif kind == "avoidance":
        start = m["trouble_s"] - CLIP_LEAD_S if m.get("trouble_s") is not None else peak - DODGE_LEAD_S
    elif kind == "battle" and m.get("gain_s") is not None:
        return side["start_s"] - CLIP_LEAD_S, m["gain_s"] + CLIP_TAIL_S
    elif kind == "battle":
        start, end = (side["start_s"] - CLIP_LEAD_S, side["end_s"] + SIDE_TAIL_S) if side else (peak - ATTACK_LEAD_S, end)
    elif m.get("approach_s") is not None:
        start = max(peak - PASS_LEAD_MAX_S, min(start, m["approach_s"] - CLIP_LEAD_S))
    return start, max(peak, min(end, m["to_s"] + BEFORE_FAULT_S))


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
        end = m["battle"]["end_s"] if kind == "battle" else _peak(m)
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
    race = course.get("id") or folder.name
    out = []
    for m in actions(events):
        peak, rival = _peak(m), _rival(m)
        # la vidéo se choisit sur l'action, puis l'extrait s'y découpe : ses marges n'écartent aucune vidéo
        videos, seen, _ = fenetre_video(course, m["from_s"], m["to_s"], peak)
        start, end = clip_window(m)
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
            "videos": [{"path": v["fichier"], "start_s": round(v["debut_video_s"] + start - seen, 3),
                        "end_s": round(v["debut_video_s"] + end - seen, 3)} for v in videos],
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
    de près, face au même pilote, gardent chacune la leur."""
    by_race: dict[str, list[dict]] = {}
    for m in moments:
        by_race.setdefault(m["race"], []).append(m)
    pairs = [(s["type"] != m["type"], abs(s["peak_s"] - m["peak_s"]), m["id"], i)
             for i, s in enumerate(stars) for m in by_race.get(s["race"], [])
             if s.get("opponent_car_idx") == m["opponent_car_idx"] and abs(s["peak_s"] - m["peak_s"]) <= SAME_MOMENT_S]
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


def set_favorite(root: Path, body: dict) -> dict:
    """Pose ou retire l'étoile du moment `id`. LookupError s'il n'existe pas (ou plus),
    ValueError si la demande ne dit pas laquelle des deux."""
    root, wanted = Path(root), body.get("favorite")
    if not isinstance(wanted, bool):
        raise ValueError("favorite : true ou false attendu")
    moments = _moments(root)
    m = next((m for m in moments if m["id"] == body.get("id")), None)
    if m is None:
        raise LookupError(body.get("id"))
    with _lock:
        stars = _favorites(root)
        star = _starred(moments, stars).get(m["id"])
        if wanted and star is None:
            stars.append({k: m[k] for k in ("race", "type", "peak_s", "opponent_car_idx")})
        elif not wanted and star is not None:
            stars.remove(star)
        FAVORITES.write(root, {"favorites": stars})
    return {"id": m["id"], "favorite": wanted}
