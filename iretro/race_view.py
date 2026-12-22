"""Vue « Une course » de l'appli : ce que la page montre, tiré des fichiers de la course.

Le serveur local (`iretro.server`) répond à l'appli avec ce document. Il ne lit que des fichiers
durables, par `iretro.formats` (course.json, positions.json.gz, circuit.json, events.json) : rien ne
dépend du replay ni de la chaîne de capture. Il ne détecte rien : la pression et l'attaque ou la
défense probable de mes tours viennent de `events.json` (brique `iretro.events`). Il ne met rien en forme (pas de texte, pas de couleur) : l'appli
écrit les libellés en français ; ici on calcule seulement les valeurs.

Contrat : docs/api.md et docs/schemas/race-view.schema.json (types de l'appli générés depuis le
schéma). Tous les temps sont en secondes de session, comme dans course.json : la vidéo, la carte,
la frise et le graphique des positions se calent tous sur cette horloge.

Bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

import bisect
from pathlib import Path

import statistics

from . import weather
from .events import Settings
from .events.gaps import NeighbourGaps, Reach, lap_context, standing_gap_s
from .corner_names import corner_name
from .formats import ANALYSE, CIRCUIT, COURSE, EVENTS, POSITIONS
from .formats.events import shown_events
from .trace import Standing

VERSION = "2.1"
TIMELINE_STEP_S = 1.0   # un échantillon par seconde ; l'appli interpole entre deux
VIDEO_SUFFIXES = (".mp4", ".mkv", ".webm", ".mov")
LEVEL_GAP_S = 0.5        # pilotes de mon niveau : tour moyen à moins de 0,5 s du mien
LEVEL_MIN_PASSES = 2     # passages propres minimum pour compter un pilote dans un virage


def _round(x, nd=3):
    return None if x is None else round(float(x), nd)


def timeline(positions: dict, me: int, start_s: float, end_s: float, laps: int | None, ref_lap_s: float,
             finish_s: dict[int, float], step_s: float = TIMELINE_STEP_S) -> dict:
    """Ma position, mon tour et mes écarts avec les voitures devant et derrière, et l'avancement de
    chaque voiture sur le tour (pour la carte), une fois par `step_s` entre start_s et end_s.
    `finish_s` : l'arrivée de chaque voiture (`damier_s`), après laquelle sa place ne bouge plus."""
    t = positions.get("t") or []
    cars = {int(k): v.get("distance") or [] for k, v in (positions.get("voitures") or {}).items()}
    out = {"start_s": _round(start_s, 2), "step_s": step_s, "position": [], "lap": [],
           "ahead": [], "gap_ahead_s": [], "behind": [], "gap_behind_s": [],
           "cars": {str(c): [] for c in cars}}
    if not t or me not in cars:
        return out
    reach = {c: Reach(t, d) for c, d in cars.items()}
    standing = Standing(t, cars, finish_s)
    n = int((end_s - start_s) / step_s) + 1
    for i in range(max(0, n)):
        ts = start_s + i * step_s
        k = min(max(bisect.bisect_left(t, ts), 0), len(t) - 1)
        if k > 0 and abs(t[k - 1] - ts) < abs(t[k] - ts):
            k -= 1
        here = {c: d[k] for c, d in cars.items() if k < len(d) and d[k] is not None}
        for c in cars:
            v = here.get(c)
            out["cars"][str(c)].append(None if v is None else round(v % 1.0, 4))
        position = standing.position(me, k)
        if position is None:
            for key in ("position", "lap", "ahead", "gap_ahead_s", "behind", "gap_behind_s"):
                out[key].append(None)
            continue
        out["position"].append(position)
        lap = standing.lap(me, k)
        out["lap"].append(min(lap, laps) if laps else lap)
        ahead, behind = standing.neighbours(me, k)
        out["ahead"].append(ahead)
        out["gap_ahead_s"].append(None if ahead is None else _round(standing_gap_s(standing, reach[ahead], ahead, me, k, ref_lap_s), 2))
        out["behind"].append(behind)
        out["gap_behind_s"].append(None if behind is None else _round(standing_gap_s(standing, reach[me], me, behind, k, ref_lap_s), 2))
    return out


def my_laps(car: dict, grid: int | None) -> list[dict]:
    """Mes tours, avec les places gagnées (positif) ou perdues sur le tour, le meilleur tour et
    les meilleurs secteurs (calculés sur les tours propres, comme le tour théorique)."""
    laps = car.get("tours") or []
    summary = car.get("resume") or {}
    best_n = summary.get("meilleur_tour_n")
    best_sectors = summary.get("meilleurs_secteurs_s") or []
    out, previous = [], grid
    for lap in laps:
        pos = lap.get("position")
        sectors = lap.get("secteurs_s") or []
        out.append({
            "n": lap["n"],
            "time_s": _round(lap.get("temps_officiel_s") or lap.get("temps_s")),
            "sectors_s": [_round(s) for s in sectors],
            "position": pos,
            "places": (previous - pos) if previous is not None and pos is not None else None,
            "start_s": _round(lap.get("debut_s"), 2),
            "end_s": _round(lap.get("fin_s"), 2),
            "clean": bool(lap.get("propre")),
            "pit": bool(lap.get("stand")),
            # sortie de piste notée par iRacing (course.json 1.3), sinon le relevé du replay
            "off_track": "off_track" in lap["incident_events"] if lap.get("incident_events") is not None
            else bool(lap.get("hors_piste")),
            "best": lap["n"] == best_n,
            "best_sectors": [bool(lap.get("propre")) and j < len(best_sectors) and s is not None
                             and best_sectors[j] is not None and abs(s - best_sectors[j]) < 5e-4
                             for j, s in enumerate(sectors)],
        })
        previous = pos if pos is not None else previous
    return out


def clip_of(e: dict, course: dict) -> str | None:
    """Le clip du résumé qui montre l'instant fort d'un événement, d'après le temps (les numéros des
    moments du résumé, fixés à la capture, ne suivent pas forcément ceux d'events.json)."""
    t = e.get("peak_s") if e.get("peak_s") is not None else e.get("start_s")
    if t is None:
        return None
    return next((c.get("id") for c in course.get("clips") or []
                 if c.get("debut_s") is not None and c.get("fin_s") is not None and c["debut_s"] <= t <= c["fin_s"]), None)


def moments(events: dict | None, course: dict) -> list[dict]:
    """Les moments de la frise : tous les événements de ma course (`events.json`), pas seulement ceux
    du résumé (règle 6 de la conception), tels que `formats.events.shown_events` les donne (`part_of`,
    places d'une cause avec ses conséquences). `clip` : le clip du résumé qui montre son instant
    fort, sinon null."""
    out = []
    for e in shown_events(events):
        opponent = e.get("opponent") or {}
        out.append({
            "id": e["id"], "kind": e.get("kind"), "tags": list(e.get("tags") or []),
            "start_s": _round(e.get("start_s"), 2), "end_s": _round(e.get("end_s"), 2),
            "peak_s": _round(e.get("peak_s"), 2), "lap": e.get("lap"),
            "opponent": opponent.get("name"), "opponent_car_idx": opponent.get("car_idx"),
            "position_before": e.get("position_before"), "position_after": e.get("position_after"),
            "part_of": e["part_of"], "counted": e.get("counted"), "my_reaction": e.get("my_reaction"),
            "time_lost_s": _round(e.get("time_lost_s"), 2),
            "clip": clip_of(e, course),
        })
    return out


def _media(rel: str | None, root: Path) -> str | None:
    """Chemin d'une vidéo relatif à iRacingRetro/, s'il existe sur le disque."""
    if not rel or not str(rel).lower().endswith(VIDEO_SUFFIXES):
        return None
    return rel if (root / rel).is_file() else None


def videos(course: dict, root: Path) -> dict:
    """Les deux vidéos de la page. Résumé : les clips bruts (sans overlay) mis bout à bout, chacun
    avec le temps de session de sa première image ; l'appli dessine l'overlay par-dessus.
    Course entière : ses segments (iRacing coupe parfois la capture en plusieurs fichiers)."""
    summary = []
    for clip in course.get("clips") or []:
        path = _media(clip.get("fichier"), root)
        if path is None or clip.get("debut_s") is None or clip.get("fin_s") is None:
            continue
        summary.append({"id": clip.get("id"), "path": path, "moments": list(clip.get("moments") or []),
                        "start_s": _round(clip["debut_s"], 2), "end_s": _round(clip["fin_s"], 2),
                        "video_start_s": _round(clip.get("video_debut_s") if clip.get("video_debut_s") is not None
                                                else clip["debut_s"], 3)})
    full = []
    whole = (course.get("videos") or {}).get("course_entiere") or {}
    segments = whole.get("segments") or ([whole] if whole.get("fichier") else [])
    for seg in segments:
        path = _media(seg.get("fichier"), root)
        if path is None or seg.get("video_debut_s") is None:
            continue
        full.append({"path": path, "video_start_s": _round(seg["video_debut_s"], 3),
                     "video_end_s": _round(seg.get("video_fin_s"), 3)})
    return {"summary": summary, "full": full}


def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def level_drivers(cars: list[dict], me: int, max_gap_s: float = LEVEL_GAP_S) -> list[int]:
    """Pilotes de mon niveau : ceux de ma classe dont le tour moyen (tours propres) est à moins de
    `max_gap_s` du mien (vocabulaire de la spec de l'appli)."""
    mine = next((v for v in cars if v.get("car_idx") == me), {})
    my_mean = (mine.get("resume") or {}).get("tour_moyen_s")
    if my_mean is None:
        return []
    return [v["car_idx"] for v in cars
            if v.get("car_idx") != me and v.get("classe_id") == mine.get("classe_id")
            and (v.get("resume") or {}).get("tour_moyen_s") is not None
            and abs(v["resume"]["tour_moyen_s"] - my_mean) < max_gap_s]


def corners(analyse: dict | None, peers: list[int], circuit_id: int | None = None) -> list[dict]:
    """Les virages de l'analyse, avec mon temps médian et l'écart au temps médian des pilotes de mon
    niveau (médiane de leurs temps médians, passages propres seulement). Positif : plus lent.
    `gap_s` est l'écart à rythme égal de perf/analyse.py (`comparaison`), le même que La semaine :
    toute ma classe ramenée à mon rythme, donc jamais vide faute de pilote au même chrono."""
    if not analyse:
        return []
    cut = (analyse.get("decoupage") or {}).get("virages") or []
    mine = {v["virage"]: v for v in analyse.get("virages") or []}
    theirs = {v["car_idx"]: {x["virage"]: x for x in v.get("virages") or []}
              for v in analyse.get("voitures") or [] if v.get("car_idx") in peers}
    even_pace = {v["virage"]: v.get("ecart_a_rythme_egal_s") for v in (analyse.get("comparaison") or {}).get("virages") or []}
    out = []
    for c in cut:
        my_median = (mine.get(c["id"]) or {}).get("median_s")
        medians = [x["median_s"] for x in (theirs[p].get(c["id"]) or {} for p in theirs)
                   if x.get("median_s") is not None and (x.get("passages_propres") or 0) >= LEVEL_MIN_PASSES]
        level = statistics.median(medians) if medians else None
        out.append({"id": c["id"], "name": corner_name(circuit_id, c),
                    "start_pct": _round(c.get("debut_pct"), 4), "end_pct": _round(c.get("fin_pct"), 4),
                    "apex_pct": _round(c.get("apex_pct"), 4),
                    "my_median_s": _round(my_median), "level_median_s": _round(level), "level_drivers": len(medians),
                    "gap_s": _round(even_pace.get(c["id"]))})
    return out


CONTEXT_KEYS = ("pressing_share", "pressed_share", "pressing", "pressed")
CLOSE_CAR = {"attack": "ahead", "defense": "behind"}


def events_context(laps: list[dict], events: dict | None, corner_ids: set[str]) -> None:
    """Contexte de chaque tour, tel que `events.json` le donne : pression (`laps` du fichier) et
    attaque ou défense probable (événements `attack` / `defense`, un par virage). Sans events.json,
    ou pour un tour que la brique n'a pas mesuré (trou dans la trace), la pression est inconnue
    (part null, pas de bande). Une attaque ou une défense n'est gardée que dans un virage de
    l'analyse actuelle (`corner_ids`) : sans analyse, ou avec un découpage refait depuis le
    calcul des événements, aucune (l'extraction suivante les recalcule)."""
    events = events or {}
    by_lap = {lap.get("n"): lap for lap in events.get("laps") or []}
    fights: dict[int, list[dict]] = {}
    for e in events.get("events") or []:
        if e.get("kind") in CLOSE_CAR and e.get("corner") in corner_ids and None not in (e.get("lap"), e.get("cost_s")):
            fights.setdefault(e["lap"], []).append({"corner": e.get("corner"), "cost_s": e["cost_s"],
                                                    "close_car": CLOSE_CAR[e["kind"]]})
    for lap in laps:
        known = by_lap.get(lap["n"]) or {}
        for key in CONTEXT_KEYS:
            lap[key] = known.get(key)
        lap["pressing"], lap["pressed"] = bool(lap["pressing"]), bool(lap["pressed"])
        lap["contested"] = fights.get(lap["n"], [])


RANK_KEYS = ("arrivee_classe_officielle", "arrivee_officielle", "arrivee")


def class_ranking(course: dict) -> list[dict]:
    """Les voitures de ma classe classées à l'arrivée, du premier au dernier. Une seule sorte de
    place pour toutes (la première que ma voiture a), pour ne pas mélanger classe et général."""
    me = course["pilote"]["car_idx"]
    cars = course.get("voitures") or []
    mine = next((v for v in cars if v.get("car_idx") == me), {})
    key = next((k for k in RANK_KEYS if mine.get(k)), None)
    if key is None:
        return []
    same = [v for v in cars if v.get("classe_id") == mine.get("classe_id") and v.get(key)]
    return sorted(same, key=lambda v: v[key])


def winner(course: dict, positions: dict, ref_lap_s: float) -> dict | None:
    """Le vainqueur de ma classe : ses tours et le contexte de pression, au même seuil que les miens.
    Calculé ici sur positions.json (events.json ne parle que de ma voiture) : contrairement à mes
    tours, une voiture au stand ou déjà arrivée compte aussi.
    None si c'est moi ou si le classement est inconnu (``field.won`` dit lequel)."""
    me = course["pilote"]["car_idx"]
    ranking = class_ranking(course)
    first = ranking[0] if ranking else None
    if first is None or first.get("car_idx") == me:
        return None
    gaps = NeighbourGaps(positions, first["car_idx"], ref_lap_s)
    laps = []
    for lap in first.get("tours") or []:
        laps.append({"n": lap["n"], "time_s": _round(lap.get("temps_officiel_s") or lap.get("temps_s")),
                     "start_s": _round(lap.get("debut_s"), 2), "end_s": _round(lap.get("fin_s"), 2),
                     "clean": bool(lap.get("propre"))})
    s = Settings()   # les seuils de la détection (events.json ne parle que de ma voiture)
    lap_context(laps, gaps, s.pressure_gap_s, s.pressure_share)
    for lap in laps:
        del lap["start_s"], lap["end_s"]
    return {"car_idx": first["car_idx"], "name": first.get("nom"),
            "mean_lap_s": (first.get("resume") or {}).get("tour_moyen_s"), "laps": laps}


def field(course: dict) -> dict:
    """Meilleur tour de la course (ma classe, tours propres), le rang du mien, et si j'ai gagné
    (None : classement inconnu)."""
    me = course["pilote"]["car_idx"]
    cars = course.get("voitures") or []
    mine = next((v for v in cars if v.get("car_idx") == me), {})
    bests = sorted((v["car_idx"], v["resume"]["meilleur_tour_s"]) for v in cars
                   if v.get("classe_id") == mine.get("classe_id") and (v.get("resume") or {}).get("meilleur_tour_s"))
    times = sorted(t for _, t in bests)
    my_best = (mine.get("resume") or {}).get("meilleur_tour_s")
    ranking = class_ranking(course)
    won = ranking[0].get("car_idx") == me if ranking else None
    return {"best_lap_s": times[0] if times else None,
            "my_best_rank": 1 + sum(1 for t in times if t < my_best) if my_best is not None else None,
            "cars": len(times), "my_mean_lap_s": (mine.get("resume") or {}).get("tour_moyen_s"),
            "won": won}


def build(folder: Path, root: Path) -> dict:
    """La vue d'une course, à partir de son dossier `iRacingRetro/courses/<course>/`.
    Lève FileNotFoundError ou FormatError si course.json manque ou n'est pas lisible."""
    course = COURSE.load(folder)
    positions = POSITIONS.read(folder) or {}
    circuit = CIRCUIT.read(folder)
    me = course["pilote"]["car_idx"]
    result = course.get("resultat") or {}
    chrono = course.get("chrono") or {}
    mine = next((v for v in course.get("voitures") or [] if v.get("car_idx") == me), {})
    laps = my_laps(mine, result.get("grille"))
    events = EVENTS.read(folder)
    shown = moments(events, course)
    start = chrono.get("depart_s") or 0.0
    last_lap_end = max((lap["end_s"] for lap in laps if lap["end_s"] is not None), default=start)
    end = max([x for x in (chrono.get("damier_s"), last_lap_end) if x is not None]
              + [m["end_s"] for m in shown if m["end_s"] is not None])
    end = min(end + 5.0, chrono.get("fin_trace_s") or end + 5.0)
    circ = course.get("circuit") or {}
    plateau = course.get("plateau") or {}
    ref_lap_s = chrono.get("tour_reference_s") or 0.0

    # Bas de la page : virages face aux pilotes de mon niveau, contexte de chaque tour (events.json), vainqueur.
    analyse = ANALYSE.read(folder)
    peers = level_drivers(course.get("voitures") or [], me)
    cut = corners(analyse, peers, circ.get("id"))
    events_context(laps, events, {c["id"] for c in cut})
    return {
        "format": "iretro.race-view", "version": VERSION,
        "id": course.get("id") or folder.name,
        "date": course.get("date"),
        "track": circ.get("nom_affiche") or circ.get("nom"),
        "track_config": circ.get("configuration"),
        "car": (course.get("voiture") or {}).get("nom"),
        "starters": plateau.get("partants"),
        "sof": plateau.get("sof_estime"),
        "incidents": result.get("incidents"),
        "grid": result.get("grille"),
        "finish": result.get("arrivee"),
        "finish_on_track": mine.get("arrivee") if mine.get("damier_s") is not None else None,   # ligne non vue : inconnue
        "laps_total": result.get("tours_course") or len(laps),
        "race": {"start_s": _round(start, 2), "end_s": _round(end, 2), "checkered_s": _round(chrono.get("damier_s"), 2)},
        "me": me,
        "drivers": {str(v["car_idx"]): v.get("nom") for v in course.get("voitures") or [] if v.get("car_idx") is not None},
        "laps": laps,
        "moments": shown,
        "map": {"points": circuit["points"], "sectors": (course.get("secteurs") or {}).get("debuts_pct") or []}
        if circuit and circuit.get("points") else None,
        "timeline": timeline(positions, me, start - 10.0, end, result.get("tours_course"), ref_lap_s,
                             {v["car_idx"]: v["damier_s"] for v in course.get("voitures") or [] if v.get("damier_s") is not None}),
        "videos": videos(course, root),
        "level": {"drivers": peers, "max_gap_s": LEVEL_GAP_S},
        "corners": cut,
        "field": field(course),
        "winner": winner(course, positions, ref_lap_s),
        "weather": weather.of_course(course),
    }
