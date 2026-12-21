"""Test technique : vérifie qu'on peut piloter un replay iRacing par script.

Prérequis : iRacing ouvert sur un replay de course (bouton Launch dans Replays),
avec la capture vidéo activée dans les options graphiques d'iRacing.

Le script enchaîne des tests et écrit un rapport JSON dans
iRacingRetro/diagnostics/. Il ne modifie rien dans iRacing à part la
caméra, la position et la vitesse du replay.

Usage : python -m iretro.probe_replay [--skip-capture]
"""
import argparse
import json
import shutil
import time
from datetime import datetime
from urllib import request

import irsdk

from .common import IRACING_VIDEOS, camera_groups, connect, data_dir, player_car
from .config import config

report = {"started": datetime.now().isoformat(), "tests": {}}


def record(name, ok, **details):
    report["tests"][name] = {"ok": ok, **details}
    print(f"[{'OK ' if ok else 'ÉCHEC'}] {name} {details if details else ''}")


def wait(s):
    time.sleep(s)


def race_session_num(ir):
    sessions = (ir["SessionInfo"] or {}).get("Sessions", [])
    for s in sessions:
        if str(s.get("SessionType", "")).lower() == "race":
            return s.get("SessionNum")
    return sessions[-1].get("SessionNum") if sessions else 0


def test_seek(ir, session_num, target_s):
    ir.replay_set_play_speed(0)
    ir.replay_search_session_time(session_num, int(target_s * 1000))
    wait(3)
    got = ir["SessionTime"]
    ok = got is not None and abs(got - target_s) < 2.0 and ir["SessionNum"] == session_num
    record(f"positionnement_{int(target_s)}s", ok, demande_s=target_s, obtenu_s=got, session=ir["SessionNum"])


def test_cameras(ir, car_number):
    results = []
    for g in camera_groups(ir):
        ir.cam_switch_num(car_number, g["num"], 0)
        wait(1.0)
        ok = ir["CamGroupNumber"] == g["num"] and ir["CamCarIdx"] == player_car(ir)["car_idx"]
        results.append({"groupe": g["name"], "num": g["num"], "ok": ok})
    record("cameras", all(r["ok"] for r in results) and bool(results), detail=results)


def test_screenshot(ir):
    ir.video_capture(irsdk.VideoCaptureMode.trigger_screen_shot)
    wait(2)
    record("capture_ecran_envoyee", True, note=f"vérifier {config().dossiers.iracing / 'screenshots'}")


def test_hide_ui(ir):
    state = ir["CamCameraState"] or 0
    ir.cam_set_state(state | irsdk.CameraState.ui_hidden)
    wait(1)
    new_state = ir["CamCameraState"] or 0
    record("masquer_interface", bool(new_state & irsdk.CameraState.ui_hidden), etat=new_state)


def test_speed_scan(ir, speed):
    t0 = ir["SessionTime"]
    p0 = ir["CarIdxLapDistPct"]
    ir.replay_set_play_speed(speed)
    wait(5)
    ir.replay_set_play_speed(0)
    wait(0.5)
    t1 = ir["SessionTime"]
    p1 = ir["CarIdxLapDistPct"]
    ratio = (t1 - t0) / 5.0 if t0 is not None and t1 is not None else None
    moved = p0 is not None and p1 is not None and p0 != p1
    record(f"lecture_x{speed}", bool(ratio and ratio > speed * 0.5 and moved),
           vitesse_mesuree=round(ratio, 2) if ratio else None, donnees_voitures_bougent=moved)


def test_spotter_var(ir, session_num, around_s=None):
    seen = set()
    if around_s is not None:  # se placer juste avant un incident, souvent une bataille
        ir.replay_search_session_time(session_num, int(max(0, around_s - 15) * 1000))
        wait(3)
    ir.replay_set_play_speed(1)
    end = time.time() + 25
    while time.time() < end:
        seen.add(ir["CarLeftRight"])
        wait(0.1)
    ir.replay_set_play_speed(0)
    record("spotter_gauche_droite_dans_replay", len(seen - {None, 0, 1}) > 0, valeurs_vues=sorted(v for v in seen if v is not None),
           note="si faux, rejouer près d'une bataille")


def test_incidents(ir, n=5):
    times = []
    for _ in range(n):
        before = ir["SessionTime"]
        ir.replay_search(irsdk.RpySrchMode.next_incident)
        wait(2)
        t = ir["SessionTime"]
        if t is None or (before is not None and t <= before):
            break
        times.append(round(t, 1))
    record("marqueurs_incident", bool(times), temps_s=times)


def test_capture(ir):
    vdir = IRACING_VIDEOS
    before = set(vdir.glob("*")) if vdir.exists() else set()
    ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
    ir.replay_set_play_speed(1)
    wait(6)
    ir.replay_set_play_speed(0)
    ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)
    wait(5)
    after = set(vdir.glob("*")) if vdir.exists() else set()
    # le clip de test est rangé avec le rapport, pas laissé dans le dossier d'iRacing
    dest = data_dir("diagnostics")
    new = []
    for f in after - before:
        target = dest / f"probe-{datetime.now():%Y%m%d-%H%M%S}{f.suffix.lower()}"
        shutil.move(str(f), target)
        new.append(str(target))
    record("capture_video_native", bool(new), fichiers=new, dossier=str(dest),
           note="écouter le fichier : spotter présent ou non ?")


def test_sim_status():
    try:
        txt = request.urlopen("http://127.0.0.1:32034/get_sim_status?object=simStatus", timeout=3).read().decode()
        record("service_local_iracing", True, reponse=txt[:300])
    except Exception as e:  # noqa: BLE001
        record("service_local_iracing", False, erreur=str(e))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--skip-capture", action="store_true")
    a = p.parse_args()

    test_sim_status()
    ir = connect(timeout_s=10)
    if ir is None:
        record("connexion", False, note="iRacing n'est pas lancé ou aucun replay ouvert")
        return finish()
    record("connexion", True, replay=bool(ir["IsReplayPlaying"]))
    me = player_car(ir)
    report["ma_voiture"] = me
    report["groupes_cameras"] = camera_groups(ir)
    sn = race_session_num(ir)
    report["session_course"] = sn

    test_seek(ir, sn, 60)
    test_hide_ui(ir)
    test_cameras(ir, me.get("car_number", "1"))
    test_screenshot(ir)
    test_speed_scan(ir, 1)
    test_speed_scan(ir, 16)
    test_seek(ir, sn, 30)
    test_incidents(ir)
    inc = report["tests"].get("marqueurs_incident", {}).get("temps_s") or [None]
    test_spotter_var(ir, sn, inc[0])
    if not a.skip_capture:
        test_seek(ir, sn, 90)
        test_capture(ir)
    ir.shutdown()
    finish()


def finish():
    out = data_dir("diagnostics") / f"probe-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = sum(t["ok"] for t in report["tests"].values())
    print(f"\n{ok}/{len(report['tests'])} tests réussis. Rapport : {out}")


if __name__ == "__main__":
    main()
