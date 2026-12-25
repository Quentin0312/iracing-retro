"""Parcourt le replay ouvert en accéléré et écrit la trace de la course.

Le replay de la session de course est lu du début à la fin en x16 ; à chaque
nouvelle image de télémétrie, les tableaux CarIdx* sont écrits dans un fichier
.jsonl.gz au format de l'enregistreur (docs/moments-forts.md). Les marqueurs
d'incident du replay sont ensuite relevés avec replay_search(next_incident).

Prérequis : iRacing ouvert sur un replay (python -m iretro.launch_replay).

Usage : python -m iretro.scan_replay [-o trace.jsonl.gz] [--vitesse 16]
"""
from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

from . import compat
from .common import camera_groups, connect, data_dir, player_car
from .trace import NoRaceReplay, without_race

# Format de la trace : 1.1 ajoute le bloc « iracing » (version du simulateur)
# et la liste des variables disponibles. Les traces sans « version » sont des 1.0.
TRACE_FORMAT = "iretro.trace"
TRACE_VERSION = "1.1"

CAR_VARS = [
    "CarIdxLap", "CarIdxLapCompleted", "CarIdxLapDistPct", "CarIdxPosition", "CarIdxClassPosition",
    "CarIdxOnPitRoad", "CarIdxTrackSurface", "CarIdxLastLapTime", "CarIdxBestLapTime", "CarIdxEstTime",
    "CarIdxF2Time",
]
SCALAR_VARS = ["SessionTime", "SessionNum", "SessionState", "SessionFlags", "ReplayFrameNum", "ReplayFrameNumEnd"]
# Télémétrie de la voiture suivie par la caméra (calée sur ma voiture pendant
# la lecture) : sert à reconstituer le tracé du circuit (iretro/circuit.py).
# Chaque variable n'est lue que si le simulateur la fournit.
CAMERA_CAR_VARS = ["CamCarIdx", "Speed", "Yaw", "YawNorth", "VelocityX", "VelocityY", "Alt",
                   "Lat", "Lon", "LatAccel", "LongAccel"]
# Conditions de piste (pour expliquer les écarts de chrono).
CONDITION_VARS = ["AirTemp", "TrackTempCrew", "TrackTemp", "TrackWetness", "Skies", "WindVel", "WindDir",
                  "Precipitation"]
SESSION_KEYS = ["WeekendInfo", "SessionInfo", "DriverInfo", "SplitTimeInfo"]


def _read(ir, name):
    """Une variable ou une section des infos de session ; None si iRacing ne
    la donne pas ou si elle est d'un type que le SDK ne sait pas lire."""
    try:
        return ir[name]
    except Exception:
        return None


def _installed_version() -> str | None:
    """Version du simulateur installé (celui qui lit le replay) : le replay
    ne la donne pas (WeekendInfo.BuildVersion vide)."""
    extra = []
    try:
        from .config import config
        outils = config().outils
        extra = [outils.simulateur]
        if outils.iracing_ui:
            extra += [Path(outils.iracing_ui).parent, Path(outils.iracing_ui).parent.parent]
    except Exception:  # config illisible : on cherche aux endroits habituels
        pass
    return compat.installed_version(compat.sim_dirs(extra=extra))


def _session(ir) -> dict:
    return {k: _read(ir, k) for k in SESSION_KEYS}


def race_session_num(ir) -> int:
    sessions = [s for s in compat.as_list(compat.get(_read(ir, "SessionInfo"), "Sessions")) if isinstance(s, dict)]
    for s in sessions:
        if str(s.get("SessionType", "")).lower() == "race":
            return s.get("SessionNum")
    return sessions[-1].get("SessionNum") if sessions else 0


def _stable(ir, t: float, wait_s: float = 0.5) -> bool:
    """Lecture en pause : le temps ne bouge plus, on est bien posé sur une image."""
    time.sleep(wait_s)
    t2 = ir["SessionTime"]
    return t2 is not None and abs(t2 - t) < 0.05


def seek(ir, session_num: int, time_s: float, settle_s: float = 2.0, timeout_s: float = 30.0) -> bool:
    """Se place à time_s dans la session et attend que le simulateur y soit
    vraiment (juste après le chargement, le premier saut peut être ignoré)."""
    deadline = time.time() + timeout_s
    while True:
        ir.replay_set_play_speed(0)
        ir.replay_search_session_time(session_num, int(max(0.0, time_s) * 1000))
        time.sleep(settle_s)
        t = ir["SessionTime"]
        if ir["SessionNum"] == session_num and t is not None:
            if abs(t - max(0.0, time_s)) < 2.0:
                return True
            # Début de session demandé, autre temps affiché, stable : iRacing est sur la première
            # image enregistrée. En pause, il peut y afficher un faux temps (491 s pour une course lue
            # depuis son départ, 19/12 et 22/12) : le vrai se lit lecture lancée (`recording_start`).
            if time_s <= 0 and t > 0 and _stable(ir, t):
                return True
        if time.time() > deadline:
            return False


FIRST_SAMPLE_MARGIN_S = 30.0   # au-delà, un premier temps lu est une valeur d'avant le saut, pas la lecture
NO_DATA_TIMEOUT_S = 10.0       # aucune image de la course lue pendant ce temps : la lecture ne démarre pas


def attendre_temps_frais(lire, delai_s: float = 15.0, pas_s: float = 0.05, horloge=time.time, dormir=time.sleep) -> float | None:
    """Attend que le temps de session avance à vitesse normale : trois lectures
    successives qui changent, chaque écart entre 0 et 1 s. Renvoie la dernière
    valeur (None si rien de cohérent avant le délai)."""
    fin = horloge() + delai_s
    vals = []
    while horloge() < fin:
        t = lire()
        if t is not None and (not vals or t != vals[-1]):
            vals.append(t)
            vals = vals[-3:]
            if len(vals) == 3 and all(0 < b - a < 1.0 for a, b in zip(vals, vals[1:])):
                return t
        dormir(pas_s)
    return None


def recording_start(ir, session_num: int) -> float:
    """Temps de session où l'enregistrement de la course commence : autour de 0 en général, plus loin si le
    replay n'a gardé que la fin de la course. Lu lecture lancée, jamais en pause : sur la première image,
    iRacing affiche un faux temps tant qu'elle ne défile pas (491 s au lieu de 1,4 s le 22/12).
    Un temps lointain est relu après un second saut : le premier a pu être ignoré. Laisse le replay en
    pause sur sa première image."""
    seen = []
    while len(seen) < 3:
        if not seek(ir, session_num, 0):
            raise RuntimeError("impossible de se placer au début de la session de course")
        if seen and (seen[-1] <= FIRST_SAMPLE_MARGIN_S or len(seen) > 1 and abs(seen[-1] - seen[-2]) < 5):
            return seen[-1]
        ir.replay_set_play_speed(1)
        t = attendre_temps_frais(lambda: ir["SessionTime"], delai_s=NO_DATA_TIMEOUT_S, horloge=time.time, dormir=time.sleep)
        ir.replay_set_play_speed(0)
        if t is None:
            break
        seen.append(t)
    raise RuntimeError("aucune image de la course n'a pu être lue dans le replay : la lecture n'avance pas")


def scan(ir, out: Path, speed: int = 16, say=print) -> Path:
    sn = race_session_num(ir)
    names = list(ir.var_headers_names or [])
    # nom habituel → nom sous lequel ce simulateur la donne (variables
    # renommées : compat.ALIASES) ; une variable absente n'est pas lue
    car_map = compat.resolve_vars(CAR_VARS, names)
    scalar_map = compat.resolve_vars(SCALAR_VARS + CAMERA_CAR_VARS + CONDITION_VARS, names)
    car_vars, scalar_vars = list(car_map), list(scalar_map)
    session = _session(ir)
    if without_race(session):      # dit avant la lecture : rien à lire, ni trace à laisser
        raise NoRaceReplay("replay d'une séance sans course")
    header = {"type": "header", "format": TRACE_FORMAT, "version": TRACE_VERSION,
              "iracing": compat.iracing_info(session, compat.sdk_version(ir), _installed_version()),
              "player": player_car(ir), "car_vars": car_vars, "scalar_vars": scalar_vars,
              "available_vars": sorted(names),
              "camera_groups": camera_groups(ir), "race_session_num": sn,
              "session": session}
    missing = compat.missing_vars(names)
    if missing:
        say(f"  Attention : variables absentes de cette version d'iRacing : {', '.join(missing)}")
    say(f"Session de course : {sn}. Lecture du replay en x{speed}…")
    start = recording_start(ir, sn)
    if start > FIRST_SAMPLE_MARGIN_S:
        say(f"  Le replay ne commence qu'à {int(start // 60)} min {int(start % 60):02d} s de course : lecture à partir de là.")
    follow_player(ir, header["player"], say)
    rows = 0
    last_t = None
    stalled_since = time.time()
    t0 = time.time()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write(json.dumps(compat.json_safe(header)) + "\n")
        ir.replay_set_play_speed(speed)
        while True:
            ir.freeze_var_buffer_latest()
            st, num = ir["SessionTime"], ir["SessionNum"]
            if num is not None and num != sn and rows:
                ir.unfreeze_var_buffer_latest()
                break  # session suivante : fin de la course
            if rows == 0 and st is not None and not start - 5 <= st <= start + FIRST_SAMPLE_MARGIN_S:
                ir.unfreeze_var_buffer_latest()  # valeur affichée en pause, pas encore rafraîchie
                if time.time() - stalled_since > NO_DATA_TIMEOUT_S:
                    break
                time.sleep(1 / 120)
                continue
            if st is not None and st != last_t:
                row = {"type": "s"}
                row.update({v: _read(ir, src) for v, src in scalar_map.items()})
                row.update({v: _read(ir, src) for v, src in car_map.items()})
                ir.unfreeze_var_buffer_latest()
                f.write(json.dumps(compat.json_safe(row), separators=(",", ":")) + "\n")
                rows += 1
                last_t = st
                stalled_since = time.time()
                if rows % 2000 == 0:
                    say(f"  {int(st // 60)} min {int(st % 60):02d} s de course lues")
            else:
                ir.unfreeze_var_buffer_latest()
                # fin du replay : le temps n'avance plus pendant 5 s
                if time.time() - stalled_since > 5:
                    break
            if ir["ReplayFrameNumEnd"] is not None and ir["ReplayFrameNumEnd"] <= 1 and rows:
                break
            time.sleep(1 / 120)
        ir.replay_set_play_speed(0)
        say(f"Lecture terminée : {rows} échantillons en {time.time() - t0:.0f} s.")
        markers = incident_markers(ir, sn, say) if rows else []
        for mt, car in markers:
            f.write(json.dumps({"type": "incident", "SessionTime": mt, "CarIdx": car}) + "\n")
        # Infos de session relues à la fin : résultats officiels de la course.
        f.write(json.dumps(compat.json_safe({"type": "session", "session": _session(ir)})) + "\n")
    if rows == 0:      # jamais de trace vide : elle passerait pour une course lue
        tmp.unlink()
        raise RuntimeError("aucune image de la course n'a pu être lue dans le replay")
    tmp.replace(out)
    return out


def follow_player(ir, player: dict, say=print) -> None:
    """Cale la caméra sur ma voiture, pour que la télémétrie de la voiture
    suivie (vitesse, cap) soit la mienne pendant toute la lecture."""
    num = player.get("car_number")
    if not num:
        return
    try:
        from .cameras import is_forbidden
        groups = (ir["CameraInfo"] or {}).get("Groups", [])
        allowed = [g for g in groups if not is_forbidden(str(g.get("GroupName", "")))]
        chase = next((g for g in allowed if str(g.get("GroupName", "")).lower() == "chase"), None)
        group = (chase or (allowed[0] if allowed else {})).get("GroupNum")
        if group is not None:
            ir.cam_switch_num(str(num), group, 0)
    except Exception as e:  # la caméra n'est pas indispensable à la lecture
        say(f"  caméra non calée sur ma voiture : {e}")


MARKER_LEAD_S = 5.0            # iRacing pose le replay environ 5 s avant l'incident (10 courses, 22/12)
MARKER_WAIT_S = 4.0            # au-delà, le saut n'a mené nulle part : plus d'incident


def _place(ir) -> tuple[int | None, float | None, int | None, int | None]:
    """Où le replay est posé : (image, temps de session, session, voiture suivie par la caméra)."""
    ir.freeze_var_buffer_latest()
    try:
        return ir["ReplayFrameNum"], ir["SessionTime"], ir["SessionNum"], ir["CamCarIdx"]
    finally:
        ir.unfreeze_var_buffer_latest()


def _next_incident(ir, here: tuple) -> tuple | None:
    """Saute à l'incident suivant et attend d'y être posé : l'image ou la voiture a changé, puis ne bouge
    plus. None si rien n'a changé : il n'y en a plus."""
    import irsdk
    ir.replay_search(irsdk.RpySrchMode.next_incident)
    deadline = time.time() + MARKER_WAIT_S
    last, same = None, 0
    while time.time() < deadline:
        time.sleep(0.25)
        place = _place(ir)
        same = same + 1 if place == last else 0
        last = place
        if same >= 2 and (place[0], place[3]) != (here[0], here[3]):
            return place
    return None


def incident_markers(ir, sn: int, say=print, limit: int = 400) -> list[tuple[float, int | None]]:
    """Les incidents qu'iRacing a inscrits dans le replay de la course : (temps de session, voiture).

    L'avancée se juge à l'image et à la voiture, jamais au temps : en pause sur la première image, le temps
    affiché est faux (`recording_start`), et deux voitures qui se touchent peuvent avoir le même.

    Vu sur 10 vraies courses (22/12) : la caméra passe bien sur la voiture concernée ; une même perte de
    contrôle peut donner plusieurs marqueurs, à 5 s d'écart ; ce sont surtout des contacts et des pertes de
    contrôle, et il en manque plus d'un tiers. Un seul de mes 11 tours avec contact ou perte de contrôle en
    a : on ne peut pas s'y fier pour mes contacts."""
    recording_start(ir, sn)
    here = _place(ir)
    found = []
    while len(found) < limit:
        place = _next_incident(ir, here)
        if place is None or place[2] != sn or place[1] is None:
            break
        if found and None not in (place[0], here[0]) and place[0] < here[0]:
            break       # revenu en arrière : le tour des incidents est fait
        found.append((round(place[1] + MARKER_LEAD_S, 2), place[3]))
        here = place
    say(f"{len(found)} marqueurs d'incident.")
    return found


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-o", "--sortie", type=Path)
    p.add_argument("--vitesse", type=int, default=16)
    a = p.parse_args()
    ir = connect(timeout_s=10)
    if ir is None:
        raise SystemExit("iRacing ne répond pas : ouvrir un replay d'abord.")
    out = a.sortie or data_dir("traces") / f"trace-{time.strftime('%Y%m%d-%H%M%S')}.jsonl.gz"
    scan(ir, out, a.vitesse)
    print(f"Trace : {out}")


if __name__ == "__main__":
    main()
