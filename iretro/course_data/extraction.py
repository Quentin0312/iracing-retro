"""Construit et écrit les fichiers d'une course à partir de son dossier."""
from __future__ import annotations

import time
from pathlib import Path

from .. import circuit as circuit_mod
from .. import compat, iracing_laps
from ..formats import (CIRCUIT, CLIP_CAPTURES, COURSE, FULL_RACE, INDEX, IRACING_LAPS, MOMENTS, POSITIONS, REPLAY_ARCHIVE, TRACE,
                       clip_captures)
from ..trace import Trace, from_rows, race_rows, read_raw
from ..version import code_version
from ..values import rounded
from .index import update_index
from .laps import lap_summary, laps_of, sector_starts, unfinished_lap
from .metadata import metadata
from .moments import clip_entries, merge_moments, videos
from .paths import relative, root_of

# Fichiers d'entrée : course.json doit être plus récent qu'eux pour être à jour.
INPUTS = [TRACE.filename, MOMENTS.filename, IRACING_LAPS.filename, f"clips/{CLIP_CAPTURES.filename}", FULL_RACE.filename,
          REPLAY_ARCHIVE.filename]


def is_up_to_date(folder: Path) -> bool:
    """course.json existe, est à la version courante du format et plus récent que tous les
    fichiers d'entrée. Un fichier d'une version plus ancienne se réécrit depuis la trace,
    pour gagner les champs ajoutés depuis (ex. 1.2 : tour inachevé). events.json n'en fait pas
    partie : c'est une étape à part du lot, après l'analyse et la télémétrie (`events.is_up_to_date`)."""
    return COURSE.up_to_date(folder, [folder / f for f in INPUTS])


def positions_doc(trace: Trace, rows: list[dict], header: dict) -> dict:
    scal = [v for v in compat.as_list(header.get("scalar_vars")) if v not in ("SessionTime",)]
    nd = {"YawNorth": 4, "Yaw": 4, "Speed": 2, "VelocityX": 2, "VelocityY": 2, "Lat": 7, "Lon": 7}
    return {
        "format": POSITIONS.name, "version": POSITIONS.version, "iracing": trace.iracing,
        "t": [rounded(t) for t in trace.t],
        "voitures": {
            str(c): {
                "distance": [rounded(x, 5) for x in trace.dist[c]],
                "surface": trace.surface[c],
                "stand": [1 if p else 0 for p in trace.pit[c]],
            } for c in trace.cars
        },
        "etat_session": trace.state,
        "camera": {v: [(rounded(r.get(v), nd.get(v, 3)) if isinstance(r.get(v), float) else r.get(v))
                       for r in rows] for v in scal
                   if v not in ("SessionNum", "SessionState", "ReplayFrameNum", "ReplayFrameNumEnd")},
    }


def official_results(session: dict, session_num) -> dict[int, dict]:
    """Ligne de chaque voiture dans les résultats qu'iRacing a écrits dans le replay, par CarIdx."""
    results = {}
    for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions")):
        if isinstance(s, dict) and s.get("SessionNum") == session_num:
            for r in compat.as_list(s.get("ResultsPositions")):
                if isinstance(r, dict):
                    results[compat.to_int(r.get("CarIdx"))] = r
    return results


def car_docs(trace: Trace, race, rows: list[dict], results: dict[int, dict], official: dict,
             starts: list[float]) -> list[dict]:
    """Une entrée par voiture : pilote, résultat, tours. `official` : verdict d'iRacing par UserID."""
    standing = race.standing
    # Un replay enregistré avant que les compteurs arrivent donne 0 incident à tous les pilotes :
    # l'information manque, ce n'est pas un vrai 0.
    counted = any(compat.to_int(r.get("Incidents")) for r in results.values())
    cars = []
    for c in trace.cars:
        d = trace.drivers.get(c, {})
        end = race.finish_s.get(c)
        verdict = official.get(compat.to_int(d.get("UserID")))
        laps = laps_of(trace, standing, rows, c, race.start_s, end, starts, verdict["laps"] if verdict else None)
        k_end = trace.index_at(end + 0.5) if end is not None else len(trace) - 1
        while k_end > 0 and trace.dist[c][k_end] is None:
            k_end -= 1
        res = results.get(c) or {}
        class_position = compat.to_int(res.get("ClassPosition"))  # 0 = premier chez iRacing
        cars.append({
            "car_idx": c, "nom": trace.name(c), "numero": trace.number(c), "user_id": d.get("UserID"),
            "equipe": d.get("TeamName"), "voiture": d.get("CarScreenName"), "voiture_id": d.get("CarID"),
            "classe": d.get("CarClassShortName"), "classe_id": d.get("CarClassID"),
            "irating": d.get("IRating"), "licence": d.get("LicString"),
            "grille": race.grid_position(trace, c), "arrivee": standing.position(c, k_end),
            "arrivee_officielle": compat.to_int(res.get("Position")) or None,
            "arrivee_classe_officielle": class_position + 1 if class_position is not None else None,
            # incidents : ceux des résultats officiels d'iRacing, sinon ceux que le replay a gardés,
            # sinon inconnus (null, jamais 0)
            "incidents": verdict["incidents"] if verdict and verdict["incidents"] is not None
            else (compat.to_int(res.get("Incidents")) if counted else None),
            "abandon": res.get("ReasonOutStr") or None,
            "damier_s": rounded(end),
            "tours": laps, "resume": lap_summary(laps),
            "unfinished_lap": unfinished_lap(trace, standing, c, laps, race.start_s, end),
        })
    return cars


def result_doc(mine: dict, cars: list[dict], race_laps) -> dict:
    """Mon résultat, et mes écarts au meilleur tour et au meilleur rythme de ma classe."""
    same_class = [x["resume"] for x in cars if x["classe_id"] == mine["classe_id"]]
    best_any = min((r["meilleur_tour_s"] for r in same_class if r["meilleur_tour_s"]), default=None)
    best_avg = min((r["tour_moyen_s"] for r in same_class if r["tour_moyen_s"]), default=None)
    my = mine["resume"]

    def gap(a, b):
        return (rounded(a - b), rounded(100 * (a - b) / b, 2)) if a and b else (None, None)

    g_best, g_best_pct = gap(my["meilleur_tour_s"], best_any)
    g_avg, g_avg_pct = gap(my["tour_moyen_s"], best_avg)
    arrivee = mine["arrivee_officielle"] or mine["arrivee"]
    return {
        "grille": mine["grille"], "arrivee": arrivee,
        "places_gagnees": (mine["grille"] - arrivee) if mine["grille"] and arrivee else None,
        "tours": len(mine["tours"]), "tours_course": race_laps, "incidents": mine["incidents"],
        **{k: my[k] for k in ("meilleur_tour_s", "tour_moyen_s", "regularite_s", "tour_theorique_s")},
        "meilleur_tour_course_s": best_any, "ecart_meilleur_tour_s": g_best, "ecart_meilleur_tour_pct": g_best_pct,
        "meilleur_tour_moyen_course_s": best_avg, "ecart_tour_moyen_s": g_avg, "ecart_tour_moyen_pct": g_avg_pct,
    }


def circuit_doc(trace: Trace, rows: list[dict], session: dict, my_laps: list[dict], clean: bool = True) -> dict | None:
    """Tracé du circuit reconstitué depuis mes tours propres, ou (`clean=False`) depuis celui de mes autres tours
    qui se referme le mieux. None sans le cap de la voiture : le replay ne donne que celui de la voiture qui l'a
    enregistré, pas celui d'un autre pilote (`iretro.spectator`)."""
    if compat.to_int(compat.get(session, "DriverInfo", "DriverCarIdx")) not in (None, trace.player):
        return None
    heading = [compat.to_float(r.get("YawNorth")) for r in rows]
    if not any(h is not None for h in heading):
        return None
    me = trace.player
    length_m = circuit_mod.track_length_m(session.get("WeekendInfo"))
    followed = [r.get("CamCarIdx") for r in rows] if "CamCarIdx" in rows[0] else None

    def drawn(laps: list[dict]) -> dict | None:
        return circuit_mod.reconstruct(trace.t, trace.dist[me], heading,
                                       [(lap["n"], lap["debut_s"], lap["fin_s"]) for lap in laps], length_m, followed, me)

    if clean:
        circ = drawn([lap for lap in my_laps if lap["propre"]])
    else:
        found = [c for c in (drawn([lap]) for lap in my_laps if not lap["propre"]) if c
                 and c["fermeture_moyenne_m"] <= circuit_mod.MAX_CLOSURE * length_m]
        circ = min(found, key=lambda c: c["fermeture_moyenne_m"], default=None)
    if circ:
        circ["iracing"] = trace.iracing
    return circ


def known_circuit(folder: Path, circuit_id) -> dict | None:
    """Tracé déjà fait par une autre de mes courses sur ce circuit (même id : même configuration), celui qui
    vient du plus de tours."""
    index = INDEX.read(folder.parent) if circuit_id is not None else None
    same = [e["id"] for e in (index or {}).get("courses") or [] if e.get("id") != folder.name
            and str(compat.get(e, "cles", "combo") or "").startswith(f"{circuit_id}-")]
    found = [c for c in (CIRCUIT.read(folder.parent / name) for name in same) if c and c.get("points")]
    return max(found, key=lambda c: c.get("tours_utilises") or 0, default=None)


def race_date(replay: dict | None, trace_path: Path, root: Path, subsession_id=None) -> str:
    """Date de la course : celle du replay archivé (copié avec sa date) ; l'archive effacée, celle déjà écrite dans
    course.json pour cette même course, sinon un nouveau calcul la changerait de jour ; puis celle du replay
    d'origine, qui peut être une autre course (iRacing réutilise ses noms), et à défaut celle de la trace."""
    def file_date(cand) -> str | None:
        if not cand:
            return None
        path = root / cand   # un chemin absolu reste tel quel
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(path.stat().st_mtime)) if path.exists() else None

    def written_date() -> str | None:
        known = COURSE.read(trace_path.parent) if subsession_id else None
        same_race = known and compat.get(known, "session", "subsession_id") == subsession_id
        return known.get("date") if same_race else None

    replay = replay or {}
    return (file_date(replay.get("replay_archive")) or written_date() or file_date(replay.get("origine"))
            or file_date(trace_path.absolute()))


def build(folder: Path) -> tuple[dict, dict, dict | None]:
    """Construit course.json, positions et circuit à partir du dossier de la course.

    Les moments viennent de la détection actuelle, sur les seules entrées de l'extraction (la trace
    et le verdict d'iRacing), comme à la capture (`events.for_moments`) : course.json ne dépend ni d'events.json, ni de
    l'analyse, ni de la télémétrie, qui viennent après lui. events.json, qui les prend en compte,
    est écrit par l'étape des événements du lot (`python -m iretro.events`)."""
    from .. import events
    from ..events import find_race
    from ..highlights import detect

    folder = Path(folder)
    root = root_of(folder)
    trace_path = TRACE.path(folder)
    if not trace_path.exists():
        raise FileNotFoundError(f"trace absente : {trace_path}")
    header, rows, markers = read_raw(trace_path)
    trace = from_rows(header, rows, markers)
    rows = race_rows(header, rows)  # mêmes échantillons que la trace, dans le même ordre
    assert len(rows) == len(trace.t)
    session = compat.as_dict(header.get("session"))
    race = find_race(trace)
    me = trace.player

    starts, sector_source = sector_starts(session)
    # verdict d'iRacing tour par tour (iracing_laps.json), s'il a été récupéré pour cette course
    # (vide si le fichier est celui d'une autre course)
    official = iracing_laps.for_race(IRACING_LAPS.read(folder), compat.get(session, "WeekendInfo", "SubSessionID"))

    cars = car_docs(trace, race, rows, official_results(session, trace.session_num), official, starts)
    mine = next(x for x in cars if x["car_idx"] == me)

    retained = MOMENTS.read(folder)
    found = events.for_moments(folder, trace)
    moments, clips = merge_moments(retained, detect(trace, events=found))
    captures = clip_captures(folder / "clips")
    full_race = FULL_RACE.read(folder)
    replay = REPLAY_ARCHIVE.read(folder)

    pos = positions_doc(trace, rows, header)
    meta = metadata(session, me, rows)
    # sans tour propre : le tracé d'une autre course ici, plus sûr qu'un tour avec une sortie de piste
    circ = (circuit_doc(trace, rows, session, mine["tours"]) or known_circuit(folder, meta["circuit"]["id"])
            or circuit_doc(trace, rows, session, mine["tours"], clean=False))
    rel = lambda name: relative(folder / name, root)  # noqa: E731

    course = {
        "format": COURSE.name, "version": COURSE.version, "id": folder.name,
        # version du simulateur qui a produit les données (compat.iracing_info)
        "iracing": trace.iracing,
        "extraction": {
            "le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "outil": code_version(),
            # version de moments.json telle qu'écrite ("1" pour les premiers fichiers), None sans moments.json
            "detection_version": str(retained["version"]) if retained and retained.get("version") is not None else None,
            # lignes de la trace sautées à la lecture (illisibles, trace coupée)
            "lecture_trace": None if not header.get("read_issues") else {
                "lignes_illisibles": header["read_issues"].get("bad_lines"),
                "tronquee": header["read_issues"].get("truncated")},
        },
        "date": race_date(replay, trace_path, root, meta["session"]["subsession_id"]),
        **meta,
        "cles": {
            "week_end": f"{meta['serie']['saison_id']}-{meta['serie']['semaine']}"
            if meta["serie"]["saison_id"] is not None else None,
            "combo": f"{meta['circuit']['id']}-{meta['voiture']['id']}"
            if meta["circuit"]["id"] is not None else None,
        },
        "pilote": {"car_idx": me, "nom": mine["nom"], "numero": mine["numero"], "user_id": mine["user_id"],
                   "irating": mine["irating"], "licence": mine["licence"]},
        "resultat": result_doc(mine, cars, race.laps),
        "chrono": {"depart_s": rounded(race.start_s), "damier_s": rounded(race.checkered_s),
                   "fin_trace_s": rounded(trace.t[-1]), "tour_reference_s": rounded(race.ref_lap_s)},
        "secteurs": {"source": sector_source, "debuts_pct": [round(s, 4) for s in starts]},
        "voitures": cars,
        "moments": moments,
        "clips": clip_entries(clips, captures, folder, root, full_race),
        "videos": videos(folder, root, full_race),
        "replay": None if not replay else {
            "fichier": replay.get("replay"), "archive": relative(replay.get("replay_archive"), root),
            "sha256": replay.get("sha256"), "taille": replay.get("taille"),
        },
        "fichiers": {
            "trace": rel("trace.jsonl.gz"), "moments": rel("moments.json") if retained else None,
            "positions": rel(POSITIONS.filename), "circuit": rel(CIRCUIT.filename) if circ else None,
            "iracing_laps": rel(IRACING_LAPS.filename) if official else None,
        },
        "incidents_replay": [{"t": rounded(t), "car_idx": c} for t, c in trace.markers],
    }
    return course, pos, circ


def extraire(folder: Path, say=print) -> dict:
    """Écrit course.json, positions.json.gz, circuit.json et met l'index à jour."""
    folder = Path(folder)
    course, pos, circ = build(folder)
    POSITIONS.write(folder, pos)
    if circ:
        CIRCUIT.write(folder, circ)
    COURSE.write(folder, course)
    try:
        update_index(folder.parent)
    except Exception as e:  # l'index se reconstruit à la prochaine extraction
        say(f"Index non mis à jour : {e}")
    r = course["resultat"]
    say(f"{folder.name} : P{r['grille']} → P{r['arrivee']}, {len(course['voitures'])} voitures, "
        f"{len(course['moments'])} moments, {len(course['clips'])} clips"
        f"{', tracé du circuit reconstitué' if circ else ''}.")
    return course
