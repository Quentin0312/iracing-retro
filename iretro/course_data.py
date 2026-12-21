"""Données durables d'une course, indépendantes du replay.

Un replay devient illisible dès qu'iRacing met à jour le circuit ou la
voiture. Le soir même, ce module transforme ce que la chaîne a produit dans le
dossier de la course (la trace lue dans le replay, les moments forts, les
clips, la vidéo de la course entière, le replay archivé) en un jeu de données
documenté et versionné, base de la future application : bibliothèque de
clips, carte du circuit, analyse de performance.

Il ne touche ni à iRacing ni aux vidéos : il ne fait que lire et écrire des
fichiers de données, et peut être relancé à volonté (le résultat est le même).
Format : docs/format-course.md.

Fichiers écrits dans iRacingRetro/courses/<course>/ :
  course.json         le manifeste : métadonnées, résultats, tours et
                      secteurs de toutes les voitures, moments, clips, vidéos
  positions.json.gz   la position de toutes les voitures, échantillon par
                      échantillon (pour la carte et l'analyse)
  circuit.json        le tracé reconstitué du circuit, s'il a pu l'être
Et iRacingRetro/courses/index.json, la liste de toutes les courses.

Usage :
  python -m iretro.course_data DOSSIER_DE_LA_COURSE
  python -m iretro.course_data --tout          toutes les courses de iRacingRetro/courses
Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import math
import statistics
import sys
import time
from pathlib import Path

from . import circuit as circuit_mod
from . import compat, iracing_laps
from .common import DATA_DIR
from .formats import (ANALYSE, CIRCUIT, CLIP_CAPTURES, COURSE, EVENTS, FULL_RACE, INDEX, IRACING_LAPS, MOMENTS, MY_FAULTS, POSITIONS,
                      REPLAY_ARCHIVE, TELEMETRY, TRACE, clip_captures, passage, read_json)
from .trace import OFF_TRACK, Standing, Trace, from_rows, race_rows, read_raw, session_drivers
from .version import code_version

# Noms de fichiers et versions : iretro.formats (le contrat entre les briques).
# Gardés ici sous leurs anciens noms pour le code qui les importe encore.
FORMAT, VERSION = COURSE.name, COURSE.version
POSITIONS_FORMAT, POSITIONS_VERSION = POSITIONS.name, POSITIONS.version
INDEX_VERSION = INDEX.version
COURSE_FILE, POSITIONS_FILE, CIRCUIT_FILE, INDEX_FILE = COURSE.filename, POSITIONS.filename, CIRCUIT.filename, INDEX.filename
# Fichiers d'entrée : course.json doit être plus récent qu'eux pour être à jour.
INPUTS = [TRACE.filename, MOMENTS.filename, IRACING_LAPS.filename, f"clips/{CLIP_CAPTURES.filename}", FULL_RACE.filename,
          REPLAY_ARCHIVE.filename]

SOF_K = 1600 / math.log(2)
MIN_UNFINISHED_LAP = 0.02  # part de tour sous laquelle un tour inachevé n'est pas noté
BEST_LAP_TOL_S = 0.002     # deux temps au tour égaux (iRacing les donne au 1/10 000 s)


# ---------------------------------------------------------------- utilitaires

def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def _root_of(folder: Path) -> Path:
    """Racine iRacingRetro/ : DATA_DIR si le dossier y est, sinon deux niveaux au-dessus."""
    folder = folder.resolve()
    try:
        folder.relative_to(Path(DATA_DIR).resolve())
        return Path(DATA_DIR).resolve()
    except ValueError:
        return folder.parent.parent


def _rel(path: Path | str | None, root: Path) -> str | None:
    """Chemin relatif à la racine, avec des « / » ; absolu s'il est ailleurs."""
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        return p.as_posix()
    try:
        return p.resolve().relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def _version_tuple(v) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def is_up_to_date(folder: Path) -> bool:
    """course.json existe, est à la version courante du format et plus récent que tous les
    fichiers d'entrée. Un fichier d'une version plus ancienne se réécrit depuis la trace,
    pour gagner les champs ajoutés depuis (ex. 1.2 : tour inachevé). Sans events.json (courses
    extraites avant la brique des événements), ou avec un events.json d'une version plus ancienne
    (nouvelles règles de détection), ou plus ancien que la télémétrie ou l'analyse de la course,
    l'extraction est refaite pour l'écrire."""
    out = folder / COURSE_FILE
    events = read_json(EVENTS.path(folder))
    if not out.exists() or not isinstance(events, dict) \
            or _version_tuple(events.get("version")) < _version_tuple(EVENTS.version):
        return False
    # télémétrie (ma réaction) ou analyse de performance (attaque et défense) arrivée sans que les
    # événements aient été recalculés avec elle : un recalcul raté (events.refresh) se rattrape ici
    t_events = EVENTS.path(folder).stat().st_mtime
    if any(p.exists() and p.stat().st_mtime > t_events for p in (TELEMETRY.path(folder), ANALYSE.path(folder))):
        return False
    doc = read_json(out)
    if not isinstance(doc, dict) or _version_tuple(doc.get("version")) < _version_tuple(VERSION):
        return False
    t = out.stat().st_mtime
    return all(not (folder / f).exists() or (folder / f).stat().st_mtime <= t for f in INPUTS)


# ---------------------------------------------------------------- métadonnées

def _num(raw) -> float | None:
    """« 23.5 C », « 3.2 m/s », « 55 % » → nombre."""
    return compat.to_float(raw)


def sof(iratings: list[int]) -> int | None:
    """Force du plateau, formule utilisée par iRacing (moyenne exponentielle)."""
    ir = [x for x in (compat.to_float(v) for v in iratings) if x and x > 0]
    if not ir:
        return None
    return round(SOF_K * math.log(len(ir) / sum(math.exp(-x / SOF_K) for x in ir)))


def metadata(session: dict, player: int, rows: list[dict]) -> dict:
    session = compat.as_dict(session)
    wk = compat.as_dict(session.get("WeekendInfo"))
    opts = compat.as_dict(wk.get("WeekendOptions"))
    drivers = session_drivers(session)
    me = drivers.get(player, {})
    race = next((s for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions"))
                 if isinstance(s, dict) and str(s.get("SessionType", "")).lower() == "race"), {})

    def mean_of(var):
        vals = [v for v in (compat.to_float(r.get(var)) for r in rows) if v is not None]
        return _r(statistics.fmean(vals), 2) if vals else None

    my_class = me.get("CarClassID")
    field = [d for d in drivers.values() if not d.get("CarIsPaceCar") and not d.get("IsSpectator")
             and (my_class is None or d.get("CarClassID") == my_class)]
    laps_planned = race.get("SessionLaps")
    return {
        "circuit": {
            "id": wk.get("TrackID"), "nom": wk.get("TrackName"), "nom_affiche": wk.get("TrackDisplayName"),
            "configuration": wk.get("TrackConfigName"),
            "longueur_m": _r(circuit_mod.track_length_m(wk), 1),
            "ville": wk.get("TrackCity"), "pays": wk.get("TrackCountry"),
            "virages": wk.get("TrackNumTurns"),
        },
        "voiture": {
            "id": me.get("CarID"), "nom": me.get("CarScreenName"), "nom_court": me.get("CarScreenNameShort"),
            "chemin": me.get("CarPath"), "classe_id": my_class, "classe": me.get("CarClassShortName"),
        },
        "serie": {
            "id": wk.get("SeriesID"), "saison_id": wk.get("SeasonID"), "semaine": wk.get("RaceWeek"),
            "ligue_id": wk.get("LeagueID") or None, "officielle": wk.get("Official"),
            "categorie": wk.get("Category"), "type_evenement": wk.get("EventType"),
        },
        "session": {
            "session_id": wk.get("SessionID"), "subsession_id": wk.get("SubSessionID"),
            "num_session_course": race.get("SessionNum"),
            "tours_prevus": laps_planned if isinstance(laps_planned, int) else None,
            "duree_prevue": race.get("SessionTime"),
            "depart": opts.get("StandingStart") and "arrêté" or ("lancé" if opts else None),
            "version_simulateur": wk.get("BuildVersion"),
        },
        "en_jeu": {"date": opts.get("Date"), "heure": opts.get("TimeOfDay")},
        "conditions": {
            "air_c": _num(wk.get("TrackAirTemp")), "piste_c": _num(wk.get("TrackSurfaceTemp")),
            "ciel": wk.get("TrackSkies"), "meteo": wk.get("TrackWeatherType"),
            "vent_ms": _num(wk.get("TrackWindVel")), "vent_direction": wk.get("TrackWindDir"),
            "humidite_pct": _num(wk.get("TrackRelativeHumidity")), "brouillard_pct": _num(wk.get("TrackFogLevel")),
            "pluie_pct": _num(wk.get("TrackPrecipitation")),
            # moyennes sur la course, lues dans le replay quand le simulateur les donne
            "air_moyen_c": mean_of("AirTemp"), "piste_moyenne_c": mean_of("TrackTempCrew") or mean_of("TrackTemp"),
        },
        "plateau": {
            "partants": len(field),
            "sof_estime": sof([d.get("IRating") for d in field]),
            # le numéro de split et le nombre de splits viendront de l'API iRacing
            "split": None, "nb_splits": None,
        },
    }


# ---------------------------------------------------------------- tours et secteurs

def sector_starts(session: dict) -> tuple[list[float], str]:
    secs = compat.as_list(compat.get(session, "SplitTimeInfo", "Sectors"))
    starts = sorted({p for p in (compat.to_float(compat.get(s, "SectorStartPct")) for s in secs)
                     if p is not None and 0.0 <= p < 1.0})
    if starts and starts[0] == 0.0 and len(starts) >= 2:
        return starts, "SplitTimeInfo"
    return [0.0, 1 / 3, 2 / 3], "découpage égal (secteurs officiels absents de la trace)"


def _official_times(rows: list[dict], car: int, trace: Trace, t1: float) -> float | None:
    """CarIdxLastLapTime juste après le passage de la ligne, s'il a changé."""
    if "CarIdxLastLapTime" not in rows[0]:
        return None

    def at(time_s):
        v = compat.to_float(compat.get(rows[trace.index_at(time_s)], "CarIdxLastLapTime", car))
        return v if v and v > 0 else None

    after, before = at(t1 + 3.0), at(t1 - 3.0)
    return _r(after) if after and after != before else None


def best_lap_verdict(rows: list[dict], trace: Trace, car: int, t1: float, official: float | None) -> bool | None:
    """Ce que le meilleur tour d'iRacing (CarIdxBestLapTime) dit du tour qui finit à t1 :
    True s'il le retient, False si le tour, plus rapide que le meilleur d'avant, n'est pas
    retenu (iRacing l'a invalidé), None s'il ne dit rien (tour plus lent que le meilleur)."""
    if official is None or "CarIdxBestLapTime" not in rows[0]:
        return None

    def at(time_s):
        if time_s > trace.t[-1]:
            return None
        v = compat.to_float(compat.get(rows[trace.index_at(time_s)], "CarIdxBestLapTime", car))
        return v if v and v > 0 else None

    before, after = at(t1 - 3.0), at(t1 + 3.0)
    if before is not None and abs(before - official) < BEST_LAP_TOL_S:
        return None  # égal au meilleur d'avant : retenu ou non, le meilleur tour ne change pas
    if after is not None and abs(after - official) < BEST_LAP_TOL_S and (before is None or before > official - BEST_LAP_TOL_S):
        return True
    if before is not None and official < before - BEST_LAP_TOL_S and after is not None \
            and abs(after - before) < BEST_LAP_TOL_S:
        return False
    return None


def is_clean_lap(counted: bool | None, n: int, pit: bool, untimed: bool, sectors: list) -> bool:
    """**Tour propre**, seule définition de l'outil (vocabulaire de la spec de l'appli) : tour compté
    par iRacing (ni sortie de piste ni incident selon son jugement, `counted`), hors premier tour,
    hors stand, chronométré, avec tous ses secteurs. La pression, l'attaque, la défense et le trafic
    ne retirent pas le « propre » : le **tour à l'air libre** est une notion à part (`events.json`,
    `laps[].clear_air`). Écrit dans `course.json` (`propre`), servi tel quel à l'appli (`clean`),
    qui ne le recalcule jamais."""
    return bool(counted) and not (pit or untimed or n == 1 or None in sectors)


def laps_of(trace: Trace, standing: Standing, rows: list[dict], car: int, start_s: float, end_s: float | None,
            starts: list[float], official_laps: list[dict] | None = None) -> list[dict]:
    """Tours de la voiture, du départ à son passage sous le damier.

    `propre` suit le jugement d'iRacing, source de vérité des limites de piste et des
    incidents, par ordre de préférence : son verdict tour par tour (`official_laps` : les tours
    de ce pilote dans iracing_laps.json, rapprochés par l'heure du passage de la ligne), sinon ce qu'en dit son meilleur tour
    (CarIdxBestLapTime), sinon la surface relevée dans le replay (un relevé hors piste)."""
    d = [x for x in trace.dist[car] if x is not None]
    if not d:
        return []
    last = int(max(d))
    # iRacing donne-t-il les chronos de cette voiture ? (sinon on garde le temps mesuré)
    has_official = bool(rows) and "CarIdxLastLapTime" in rows[0] and any(
        (compat.to_float(compat.get(r, "CarIdxLastLapTime", car)) or 0) > 0 for r in rows)
    out = []
    t_prev = trace.time_at_dist(car, 0.0)
    if t_prev is None or t_prev < start_s:
        t_prev = start_s
    for n in range(1, last + 1):
        t1 = trace.time_at_dist(car, float(n))
        if t1 is None or t1 <= t_prev:
            continue
        if end_s is not None and t1 > end_s + 1.0:
            break
        k0, k1 = trace.index_at(t_prev), trace.index_at(t1)
        pit = any(trace.pit[car][k] for k in range(k0, k1 + 1))
        off = any(trace.surface[car][k] == OFF_TRACK for k in range(k0, k1 + 1))
        official_time = _official_times(rows, car, trace, t1)
        # tour qu'iRacing n'a pas chronométré alors qu'il chronomètre cette voiture
        # (la trace doit durer assez après la ligne pour le savoir)
        untimed = official_time is None and has_official and t1 + 3.0 <= trace.t[-1]
        bounds = [trace.time_at_dist(car, n - 1 + b) for b in starts] + [t1]
        if n == 1:
            bounds[0] = t_prev
        sectors = [(_r(b - a) if a is not None and b is not None and b > a else None)
                   for a, b in zip(bounds, bounds[1:])]
        verdict = iracing_laps.lap_ending_at(official_laps, t1) if official_laps else None
        if verdict is not None:
            counts, source = iracing_laps.counts_for_best_lap(verdict), "iracing"
        else:
            counts, source = best_lap_verdict(rows, trace, car, t1, official_time), "best_lap"
            if counts is None:
                counts, source = not off, "replay"
        out.append({
            "n": n, "debut_s": _r(t_prev), "fin_s": _r(t1), "temps_s": _r(t1 - t_prev),
            "temps_officiel_s": official_time,
            "secteurs_s": sectors, "position": standing.position(car, k1),
            "stand": pit, "hors_piste": off, "premier_tour": n == 1,
            "propre": is_clean_lap(counts, n, pit, untimed, sectors),
            "incident_events": [e for e in verdict["events"] if e in iracing_laps.INCIDENT_EVENTS]
            if verdict is not None else None,
            "clean_source": source,
        })
        t_prev = t1
    return out


def unfinished_lap(trace: Trace, standing: Standing, car: int, laps: list[dict], start_s: float,
                   end_s: float | None) -> dict | None:
    """Tour commencé mais jamais terminé : la voiture s'arrête ou disparaît (sortie de piste,
    abandon, déconnexion) ou le replay finit avant qu'elle repasse la ligne. Gardé à part de
    `tours`, que l'on ne compte qu'entiers comme iRacing ; None si la voiture a pris le damier."""
    if end_s is not None:
        return None
    t0 = laps[-1]["fin_s"] if laps else start_s
    n = laps[-1]["n"] + 1 if laps else 1
    k0 = trace.index_at(t0)
    # échantillons sur ce tour, entre les lignes n-1 et n, jusqu'à ce que la voiture disparaisse
    # (remorquée au stand, elle réapparaîtrait plus loin sur le tour sans l'avoir parcouru)
    seen = []
    for k in range(k0, len(trace.t)):
        d = trace.dist[car][k]
        if d is None:
            if seen:
                break
            continue
        if trace.t[k] > t0 and n - 1 < d < n:
            seen.append(k)
    if not seen:
        return None
    k1 = seen[-1]  # dernière fois que la voiture est vue sur ce tour
    done = max(trace.dist[car][k] for k in seen) - (n - 1)  # le plus loin qu'elle soit allée
    if done < MIN_UNFINISHED_LAP:  # simple relevé juste après la ligne
        return None
    return {
        "n": n, "start_s": _r(t0), "end_s": _r(trace.t[k1]), "distance": min(round(done, 3), 0.999),
        "position": standing.position(car, k1),
        "pit": any(trace.pit[car][k] for k in range(k0, k1 + 1)),
        "off_track": any(trace.surface[car][k] == OFF_TRACK for k in range(k0, k1 + 1)),
    }


def lap_summary(laps: list[dict]) -> dict:
    clean = [lap for lap in laps if lap["propre"]]
    times = [lap.get("temps_officiel_s") or lap["temps_s"] for lap in clean]
    best = min(clean, key=lambda lap: lap.get("temps_officiel_s") or lap["temps_s"], default=None)
    nsec = max((len(lap["secteurs_s"]) for lap in clean), default=0)
    best_secs = [min((lap["secteurs_s"][i] for lap in clean if lap["secteurs_s"][i] is not None), default=None)
                 for i in range(nsec)]
    return {
        "tours": len(laps), "tours_propres": len(clean),
        "meilleur_tour_s": _r(best.get("temps_officiel_s") or best["temps_s"]) if best else None,
        "meilleur_tour_n": best["n"] if best else None,
        "tour_moyen_s": _r(statistics.fmean(times)) if times else None,
        "tour_median_s": _r(statistics.median(times)) if times else None,
        "regularite_s": _r(statistics.stdev(times)) if len(times) >= 2 else None,
        "meilleurs_secteurs_s": best_secs,
        "tour_theorique_s": _r(sum(best_secs)) if best_secs and None not in best_secs else None,
    }


# ---------------------------------------------------------------- moments, clips, vidéos

def merge_moments(retained: dict | None, full: dict) -> tuple[list[dict], list[dict]]:
    """Les moments de la détection actuelle, ceux de la vidéo marqués « retenu ».

    La détection actuelle fait foi pour les moments : une règle corrigée depuis
    la capture (ex. bataille limitée à ma voisine directe) s'applique aussi aux
    courses déjà capturées. moments.json (écrit à la capture) dit seulement ce
    qui est dans la vidéo : un moment actuel qui y correspond est « retenu » et garde
    son identifiant et son clip. Correspondent d'abord les moments du même événement
    d'events.json (`event_id`, depuis moments.json 1.3 : les id des événements filmés
    ne dépendent que du replay, ils restent quand le verdict d'iRacing ou la télémétrie
    requalifient l'événement) ; à défaut, même type, même adversaire, périodes qui se
    chevauchent (erreur, sortie de piste et incident comptent pour un même type, quel
    que soit l'adversaire, car la détection a pu requalifier le contact ; un incident
    évité et un incident face au même adversaire aussi : ma réaction a pu devenir un
    contact). Un moment de moments.json que la détection ne
    trouve plus sort des données ; son clip et moments.json restent intacts."""
    def usable(ms):  # un moment sans type ni instant lisibles est ignoré
        return [m for m in compat.as_list(ms) if isinstance(m, dict) and m.get("type")
                and compat.to_float(m.get("start_s")) is not None]

    def span(m):
        a = compat.to_float(m["start_s"])
        b = compat.to_float(m.get("end_s"))
        return a, max(a, b) if b is not None else a

    def opponent(m):
        return compat.as_dict(m.get("opponent")).get("car_idx")

    def kind(m):  # erreur, sortie de piste et incident : le même événement, que la détection a pu requalifier
        return "faute" if m["type"] in MY_FAULTS else m["type"]

    def overlap(r, m):
        """Recouvrement (s) de deux moments comparables, None s'ils ne le sont pas."""
        (a1, b1), (a2, b2) = span(r), span(m)
        if r.get("event_id") is not None and r.get("event_id") == m.get("event_id") \
                and min(b1, b2) - max(a1, a2) > -1:   # même événement, au même moment (règles inchangées)
            return float("inf")
        same_scene = {r["type"], m["type"]} == {"incident_evite", "incident"} and opponent(r) == opponent(m)
        if not same_scene and (kind(r) != kind(m) or (kind(m) != "faute" and opponent(r) is not None
                                                      and opponent(m) is not None and opponent(r) != opponent(m))):
            return None
        if kind(m) == "faute" and abs(a1 - a2) > 5:  # même faute : début décalé au plus de la recherche de la perte de contrôle
            return None
        if abs(a1 - a2) <= 1:  # même instant, à l'arrondi près (moments brefs)
            return max(b1 - a1, b2 - a2, 0) + 1
        o = min(b1, b2) - max(a1, a2)
        return o if o > 0 else None

    kept = usable(compat.as_dict(retained).get("moments"))
    clips = [c for c in compat.as_list(compat.as_dict(retained).get("clips") or full.get("clips"))
             if isinstance(c, dict) and c.get("id")]
    in_clip = {mid: c["id"] for c in clips for mid in compat.as_list(c.get("moments"))}
    current = usable(full.get("moments"))
    # chaque moment retenu va au moment actuel qui le recouvre le plus (un pour un)
    pairs = sorted(((o, i, j) for i, r in enumerate(kept) for j, m in enumerate(current)
                    if (o := overlap(r, m)) is not None), key=lambda p: -p[0])
    match: dict[int, dict] = {}
    used = set()
    for _, i, j in pairs:
        if i not in used and j not in match:
            used.add(i)
            match[j] = kept[i]
    out = []
    for j, m in enumerate(current):
        r = match.get(j)
        if r is not None:
            out.append({**m, "id": r.get("id"), "retenu": True, "clip": in_clip.get(r.get("id"))})
        else:
            out.append({**m, "id": f"x{str(m.get('id') or 'm')[1:]}", "retenu": False, "clip": None})
    out.sort(key=lambda m: (compat.to_float(m["start_s"]), -(compat.to_float(m.get("score")) or 0)))
    # un clip ne cite que des moments présents (illisible ou plus détecté)
    ids = {m.get("id") for m in out}
    clips = [{**c, "moments": [i for i in compat.as_list(c.get("moments")) if i in ids]} for c in clips]
    return out, clips


def clip_entries(clips: list[dict], captures: dict, folder: Path, root: Path, full_race: dict | None = None) -> list[dict]:
    """Les clips et la vidéo où les voir : le clip filmé à part s'il existe (courses filmées avant la
    prise unique), sinon le passage dans la course entière (prise unique, décision du 20/12) ;
    `video_debut_s` est alors le temps de session de la première image de la course entière."""
    out = []
    for c in clips:
        cap = compat.as_dict(captures.get(c["id"]))
        f = folder / "clips" / (cap.get("fichier") or f"{c['id']}.mp4")
        video, video_start = (_rel(f, root), cap.get("debut_s")) if f.exists() else (None, None)
        start, end, duration = c.get("start_s"), c.get("end_s"), c.get("duration_s")
        if video is None and compat.to_float(start) is not None and compat.to_float(end) is not None:
            # même découpe que le montage : coupée là où iRacing a coupé la capture
            p = passage(full_race, float(start), float(end))
            if p is not None and (root / p["fichier"]).exists():
                video, video_start = _rel(p["fichier"], root), p["debut_s"]
                if (p["start_s"], p["end_s"]) != (start, end):
                    start, end, duration = p["start_s"], p["end_s"], round(p["end_s"] - p["start_s"], 1)
        out.append({
            "id": c["id"], "moments": c.get("moments", []),
            "debut_s": start, "fin_s": end, "duree_s": duration,
            "score": c.get("score"), "cameras": c.get("camera_plan", []), "ralentis": c.get("slow_motion", []),
            "fichier": video,
            # temps de session de la première image : synchronise vidéo et données
            "video_debut_s": video_start,
        })
    return out


def videos(folder: Path, root: Path, full_race: dict | None) -> dict:
    retro = root / "videos" / f"{folder.name}.mp4"
    out = {"retrospective": {"fichier": _rel(retro, root)} if retro.exists() else None, "course_entiere": None}
    if full_race and full_race.get("fichier"):
        segs = full_race.get("segments") or [{k: full_race.get(k) for k in ("fichier", "debut_s", "fin_s")}]
        out["course_entiere"] = {
            "fichier": _rel(full_race["fichier"], root), "video_debut_s": full_race.get("debut_s"),
            "video_fin_s": full_race.get("fin_s"), "camera": full_race.get("camera"),
            "segments": [{"fichier": _rel(s.get("fichier"), root), "video_debut_s": s.get("debut_s"),
                          "video_fin_s": s.get("fin_s")} for s in segs],
        }
    return out


# ---------------------------------------------------------------- positions

def positions_doc(trace: Trace, rows: list[dict], header: dict) -> dict:
    scal = [v for v in compat.as_list(header.get("scalar_vars")) if v not in ("SessionTime",)]
    nd = {"YawNorth": 4, "Yaw": 4, "Speed": 2, "VelocityX": 2, "VelocityY": 2, "Lat": 7, "Lon": 7}
    race_rows = rows
    return {
        "format": POSITIONS_FORMAT, "version": POSITIONS_VERSION, "iracing": trace.iracing,
        "t": [_r(t) for t in trace.t],
        "voitures": {
            str(c): {
                "distance": [_r(x, 5) for x in trace.dist[c]],
                "surface": trace.surface[c],
                "stand": [1 if p else 0 for p in trace.pit[c]],
            } for c in trace.cars
        },
        "etat_session": trace.state,
        "camera": {v: [(_r(r.get(v), nd.get(v, 3)) if isinstance(r.get(v), float) else r.get(v))
                       for r in race_rows] for v in scal
                   if v not in ("SessionNum", "SessionState", "ReplayFrameNum", "ReplayFrameNumEnd")},
    }


# ---------------------------------------------------------------- extraction

def build(folder: Path) -> tuple[dict, dict, dict | None, dict]:
    """Construit course.json, positions, circuit et events.json à partir du dossier de la course.
    Les événements sont détectés une fois (brique `iretro.events`) ; les moments en viennent."""
    from . import events
    from .events import find_race
    from .highlights import detect

    folder = Path(folder)
    root = _root_of(folder)
    trace_path = TRACE.path(folder)
    if not trace_path.exists():
        raise FileNotFoundError(f"trace absente : {trace_path}")
    header, rows, markers = read_raw(trace_path)
    trace = from_rows(header, rows, markers)
    rows = race_rows(header, rows)  # mêmes échantillons que la trace, dans le même ordre
    assert len(rows) == len(trace.t)
    session = compat.as_dict(header.get("session"))
    race = find_race(trace)
    standing = race.standing
    me = trace.player

    starts, sector_source = sector_starts(session)
    results = {}
    for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions")):
        if isinstance(s, dict) and s.get("SessionNum") == trace.session_num:
            for r in compat.as_list(s.get("ResultsPositions")):
                if isinstance(r, dict):
                    results[compat.to_int(r.get("CarIdx"))] = r

    # Un replay enregistré avant que les compteurs arrivent donne 0 incident à tous les pilotes :
    # l'information manque, ce n'est pas un vrai 0.
    counted = any(compat.to_int(r.get("Incidents")) for r in results.values())

    # verdict d'iRacing tour par tour (iracing_laps.json), s'il a été récupéré pour cette course
    # (vide si le fichier est celui d'une autre course)
    official = iracing_laps.for_race(IRACING_LAPS.read(folder), compat.get(session, "WeekendInfo", "SubSessionID"))

    cars = []
    k_start = trace.index_at(race.start_s)
    for c in trace.cars:
        d = trace.drivers.get(c, {})
        end = race.finish_s.get(c)
        verdict = official.get(compat.to_int(d.get("UserID")))
        laps = laps_of(trace, standing, rows, c, race.start_s, end, starts, verdict["laps"] if verdict else None)
        k_end = trace.index_at(end + 0.5) if end is not None else len(trace) - 1
        while k_end > 0 and trace.dist[c][k_end] is None:
            k_end -= 1
        res = results.get(c) or {}
        cars.append({
            "car_idx": c, "nom": trace.name(c), "numero": trace.number(c), "user_id": d.get("UserID"),
            "equipe": d.get("TeamName"), "voiture": d.get("CarScreenName"), "voiture_id": d.get("CarID"),
            "classe": d.get("CarClassShortName"), "classe_id": d.get("CarClassID"),
            "irating": d.get("IRating"), "licence": d.get("LicString"),
            "grille": standing.position(c, k_start), "arrivee": standing.position(c, k_end),
            "arrivee_officielle": compat.to_int(res.get("Position")) or None,
            "arrivee_classe_officielle": (compat.to_int(res.get("ClassPosition")) + 1)  # 0 = premier chez iRacing
            if compat.to_int(res.get("ClassPosition")) is not None else None,
            # incidents : ceux des résultats officiels d'iRacing, sinon ceux que le replay a gardés,
            # sinon inconnus (null, jamais 0)
            "incidents": verdict["incidents"] if verdict and verdict["incidents"] is not None
            else (compat.to_int(res.get("Incidents")) if counted else None),
            "abandon": res.get("ReasonOutStr") or None,
            "damier_s": _r(end),
            "tours": laps, "resume": lap_summary(laps),
            "unfinished_lap": unfinished_lap(trace, standing, c, laps, race.start_s, end),
        })

    mine = next(x for x in cars if x["car_idx"] == me)
    same_class = [x for x in cars if x["classe_id"] == mine["classe_id"]]
    best_any = min((x["resume"]["meilleur_tour_s"] for x in same_class if x["resume"]["meilleur_tour_s"]), default=None)
    best_avg = min((x["resume"]["tour_moyen_s"] for x in same_class if x["resume"]["tour_moyen_s"]), default=None)
    my = mine["resume"]

    def gap(a, b):
        return (_r(a - b), _r(100 * (a - b) / b, 2)) if a and b else (None, None)

    g_best, g_best_pct = gap(my["meilleur_tour_s"], best_any)
    g_avg, g_avg_pct = gap(my["tour_moyen_s"], best_avg)
    arrivee = mine["arrivee_officielle"] or mine["arrivee"]

    retained = MOMENTS.read(folder)
    found = events.compute(folder, trace)
    moments, clips = merge_moments(retained, detect(trace, events=found))
    captures = clip_captures(folder / "clips")
    full_race = FULL_RACE.read(folder)
    replay = REPLAY_ARCHIVE.read(folder)

    # carte du circuit
    circ = None
    heading = [compat.to_float(r.get("YawNorth")) for r in rows]
    if any(h is not None for h in heading):
        clean = [(lap["n"], lap["debut_s"], lap["fin_s"]) for lap in mine["tours"] if lap["propre"]]
        circ = circuit_mod.reconstruct(trace.t, trace.dist[me], heading, clean,
                                       circuit_mod.track_length_m(session.get("WeekendInfo")),
                                       [r.get("CamCarIdx") for r in rows] if "CamCarIdx" in rows[0] else None, me)

    if circ:
        circ["iracing"] = trace.iracing
    pos = positions_doc(trace, rows, header)
    meta = metadata(session, me, rows)
    # date de la course : celle du fichier replay (l'original, sinon l'archive,
    # copiée avec sa date), à défaut celle de la trace
    date = None
    for cand in ((replay or {}).get("origine"), (replay or {}).get("replay_archive")):
        if cand:
            pth = Path(cand) if Path(cand).is_absolute() else root / cand
            if pth.exists():
                date = pth.stat().st_mtime
                break
    date = date or trace_path.stat().st_mtime
    rel = lambda name: _rel(folder / name, root)  # noqa: E731

    course = {
        "format": FORMAT, "version": VERSION, "id": folder.name,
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
        "date": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(date)),
        **meta,
        "cles": {
            "week_end": f"{meta['serie']['saison_id']}-{meta['serie']['semaine']}"
            if meta["serie"]["saison_id"] is not None else None,
            "combo": f"{meta['circuit']['id']}-{meta['voiture']['id']}"
            if meta["circuit"]["id"] is not None else None,
        },
        "pilote": {"car_idx": me, "nom": mine["nom"], "numero": mine["numero"], "user_id": mine["user_id"],
                   "irating": mine["irating"], "licence": mine["licence"]},
        "resultat": {
            "grille": mine["grille"], "arrivee": arrivee,
            "places_gagnees": (mine["grille"] - arrivee) if mine["grille"] and arrivee else None,
            "tours": len(mine["tours"]), "tours_course": race.laps, "incidents": mine["incidents"],
            **{k: my[k] for k in ("meilleur_tour_s", "tour_moyen_s", "regularite_s", "tour_theorique_s")},
            "meilleur_tour_course_s": best_any, "ecart_meilleur_tour_s": g_best, "ecart_meilleur_tour_pct": g_best_pct,
            "meilleur_tour_moyen_course_s": best_avg, "ecart_tour_moyen_s": g_avg, "ecart_tour_moyen_pct": g_avg_pct,
        },
        "chrono": {"depart_s": _r(race.start_s), "damier_s": _r(race.checkered_s),
                   "fin_trace_s": _r(trace.t[-1]), "tour_reference_s": _r(race.ref_lap_s)},
        "secteurs": {"source": sector_source, "debuts_pct": [round(s, 4) for s in starts]},
        "voitures": cars,
        "moments": moments,
        "clips": clip_entries(clips, captures, folder, root, full_race),
        "videos": videos(folder, root, full_race),
        "replay": None if not replay else {
            "fichier": replay.get("replay"), "archive": _rel(replay.get("replay_archive"), root),
            "sha256": replay.get("sha256"), "taille": replay.get("taille"),
        },
        "fichiers": {
            "trace": rel("trace.jsonl.gz"), "moments": rel("moments.json") if retained else None,
            "positions": rel(POSITIONS_FILE), "circuit": rel(CIRCUIT_FILE) if circ else None,
            "iracing_laps": rel(IRACING_LAPS.filename) if official else None,
        },
        "incidents_replay": [{"t": _r(t), "car_idx": c} for t, c in trace.markers],
    }
    return course, pos, circ, found


def extraire(folder: Path, say=print) -> dict:
    """Écrit course.json, positions.json.gz, circuit.json, events.json et met l'index à jour."""
    folder = Path(folder)
    course, pos, circ, found = build(folder)
    POSITIONS.write(folder, pos)
    if circ:
        CIRCUIT.write(folder, circ)
    EVENTS.write(folder, found)   # avant course.json, que is_up_to_date date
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


# ---------------------------------------------------------------- index et lecture

def thumbnail(c: dict) -> dict | None:
    """Image de la carte de la course dans l'appli : une vidéo brute (sans overlay) et l'instant à y
    montrer, celui du moment retenu le plus fort, hors départ et arrivée (demande de Quentin du
    20/12). À défaut, un autre clip filmé, puis le milieu de la course entière. None sans vidéo."""
    clips = {cl.get("id"): cl for cl in c.get("clips") or [] if cl.get("fichier")}

    def at(clip: dict, t) -> float:
        start = clip.get("video_debut_s") if clip.get("video_debut_s") is not None else clip.get("debut_s")
        # Au moins 1 s dans le clip : sa toute première image peut être noire ou un fondu.
        return round(max(1.0, t - start), 2) if t is not None and start is not None else 1.0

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
        return {"fichier": clip["fichier"], "instant_s": 5.0}
    full = (c.get("videos") or {}).get("course_entiere") or {}
    if full.get("fichier"):
        length = (full.get("video_fin_s") or 0) - (full.get("video_debut_s") or 0)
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
    for f in sorted(Path(courses_dir).glob(f"*/{COURSE_FILE}")):
        c = load(f.parent)
        if c:
            entries.append(index_entry(c))
    entries.sort(key=lambda e: e.get("date") or "", reverse=True)
    return INDEX.write(courses_dir, {"courses": entries})


def upgrade(course: dict) -> dict:
    """Met un course.json d'une version antérieure au format courant (voir
    iretro.formats.COURSE). FormatError (ValueError) s'il est plus récent."""
    return COURSE.check(course)


def load(folder: Path) -> dict | None:
    """Lit course.json (complété au format courant) ; None s'il est absent,
    illisible ou d'un autre format. FormatError (ValueError) s'il est d'une
    version majeure plus récente que l'outil : le dire plutôt que l'ignorer."""
    c = read_json(COURSE.path(folder))
    if not isinstance(c, dict) or c.get("format") != COURSE.name:
        return None
    return COURSE.check(c)


def load_positions(folder: Path) -> dict:
    return POSITIONS.load(folder)


# ---------------------------------------------------------------- ligne de commande

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses de iRacingRetro/courses")
    a = p.parse_args(argv)
    if a.tout:
        folders = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob("*/trace.jsonl.gz"))
    elif a.dossier:
        folders = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout")
    failed = 0
    for f in folders:
        try:
            extraire(f)
        except Exception as e:
            failed += 1
            print(f"Échec de l'extraction pour {f} : {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
