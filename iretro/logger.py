"""Enregistreur léger pendant la course.

SECOURS UNIQUEMENT : non utilisé par défaut, rien ne doit tourner pendant une course.

Lit la mémoire partagée d'iRacing quelques fois par seconde et écrit un fichier
.jsonl.gz par session : positions, tours et écarts de toutes les voitures, plus
quelques valeurs de ma voiture (essence, incidents, info spotter gauche/droite).
Aucune capture vidéo, priorité processus basse : l'impact attendu en VR est
négligeable, mais c'est à mesurer (voir --stats).

Usage : python -m iretro.logger [--hz 10] [--stats]
"""
import argparse
import gzip
import json
import signal
import time
from datetime import datetime

from .common import connect, data_dir, lower_priority, player_car

# Variables de toutes les voitures (tableaux indexés par CarIdx)
CAR_VARS = [
    "CarIdxLap", "CarIdxLapCompleted", "CarIdxLapDistPct", "CarIdxPosition",
    "CarIdxClassPosition", "CarIdxOnPitRoad", "CarIdxTrackSurface",
    "CarIdxLastLapTime", "CarIdxBestLapTime", "CarIdxEstTime", "CarIdxF2Time",
]
# Variables globales et de ma voiture
SCALAR_VARS = [
    "SessionTime", "SessionNum", "SessionState", "SessionFlags", "ReplayFrameNum",
    "IsReplayPlaying", "IsOnTrack", "CarLeftRight", "PlayerCarMyIncidentCount",
    "FuelLevel", "Speed", "Throttle", "Brake", "SteeringWheelAngle", "Gear",
    "LapCurrentLapTime", "LapDeltaToSessionBestLap", "TrackTempCrew", "AirTemp",
]
SESSION_KEYS = ["WeekendInfo", "SessionInfo", "DriverInfo"]

_stop = False


def _on_signal(*_):
    global _stop
    _stop = True


def snapshot_session(ir) -> dict:
    return {k: ir[k] for k in SESSION_KEYS}


def run(hz: float, stats: bool) -> None:
    lower_priority()
    signal.signal(signal.SIGINT, _on_signal)
    period = 1.0 / hz
    print("En attente d'iRacing...")
    while not _stop:
        ir = connect(timeout_s=30)
        if ir is None:
            continue
        log_session(ir, period, stats)
        ir.shutdown()


def log_session(ir, period: float, stats: bool) -> None:
    names = set(ir.var_headers_names)
    car_vars = [v for v in CAR_VARS if v in names]
    scalar_vars = [v for v in SCALAR_VARS if v in names]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = data_dir("logs") / f"session-{stamp}.jsonl.gz"
    print(f"Connecté. Écriture dans {path}")
    last_info = -1
    loop_costs = []
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"type": "header", "player": player_car(ir),
                            "car_vars": car_vars, "scalar_vars": scalar_vars,
                            "session": snapshot_session(ir)}) + "\n")
        while not _stop and ir.is_connected:
            t0 = time.perf_counter()
            ir.freeze_var_buffer_latest()
            if ir["IsReplayPlaying"]:
                ir.unfreeze_var_buffer_latest()
                time.sleep(1)  # on n'enregistre que la course en direct
                continue
            row = {"type": "s"}
            row.update({v: ir[v] for v in scalar_vars})
            row.update({v: ir[v] for v in car_vars})
            ir.unfreeze_var_buffer_latest()
            if ir.session_info_update != last_info:  # résultats, nouveaux pilotes...
                last_info = ir.session_info_update
                row["session"] = snapshot_session(ir)
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
            cost = time.perf_counter() - t0
            loop_costs.append(cost)
            if stats and len(loop_costs) % int(60 / period) == 0:
                avg = sum(loop_costs) / len(loop_costs) * 1000
                print(f"[stats] {len(loop_costs)} échantillons, {avg:.2f} ms en moyenne par lecture")
            time.sleep(max(0.0, period - cost))
    print(f"Session terminée : {path}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--hz", type=float, default=10, help="lectures par seconde (défaut 10)")
    p.add_argument("--stats", action="store_true", help="affiche le coût moyen d'une lecture chaque minute")
    a = p.parse_args()
    run(a.hz, a.stats)


if __name__ == "__main__":
    main()
