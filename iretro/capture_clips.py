"""Capture chaque clip de la détection avec la capture vidéo native d'iRacing.

Pour chaque clip de moments.json : se place un peu avant le début, cache
l'interface, choisit la caméra prévue sur ma voiture, lance la capture, lit en
x1 en changeant de caméra selon le plan, arrête la capture à la fin. Le fichier
produit par iRacing (Documents/iRacing/videos) est déplacé dans le dossier des
clips sous le nom c01.mp4, c02.mp4… et captures.json note le temps de session
réel de chaque début de capture (format attendu par iretro.plan_montage).

Prérequis : iRacing ouvert sur le replay, capture vidéo activée (vidCaptureEnable=1).

Usage : python -m iretro.capture_clips moments.json CLIPS [--clips c01,c03]
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from .common import IRACING_VIDEOS, connect

VIDEO_EXT = (".mp4", ".avi", ".mkv")
PREROLL_S = 2.0
# La capture démarre AVANCE_S avant le début du clip, sur une caméra « repère » ; au
# début du clip on passe sur la caméra prévue : cette coupe, retrouvée dans la vidéo,
# date la première image (iretro.synchro). Doit couvrir le retard de démarrage de la
# capture d'iRacing (jusqu'à 1,3 s mesuré).
AVANCE_S = 1.6
# Sans coupe retrouvée : retard typique entre l'ordre de capture et la 1re image.
RETARD_TYPIQUE_S = 0.13


def _files(d: Path) -> dict[Path, float]:
    if not d.exists():
        return {}
    return {p: p.stat().st_mtime for p in d.iterdir() if p.suffix.lower() in VIDEO_EXT}


def _wait_new_file(d: Path, before: dict, timeout: float = 60.0) -> Path | None:
    """Attend le nouveau fichier vidéo et que sa taille ne bouge plus."""
    deadline = time.time() + timeout
    cand, last_size, stable_since = None, -1, None
    while time.time() < deadline:
        new = [p for p, m in _files(d).items() if p not in before or m > before[p]]
        if new:
            cand = max(new, key=lambda p: p.stat().st_mtime)
            size = cand.stat().st_size
            if size == last_size and size > 0:
                if stable_since and time.time() - stable_since > 2:
                    return cand
                stable_since = stable_since or time.time()
            else:
                last_size, stable_since = size, None
        time.sleep(0.5)
    return cand



def jeter_capture_interrompue(vdir: Path, before: dict, partiels: list[Path], say=print) -> None:
    """Capture arrêtée à la demande (bouton Arrêter de la page Analyses) : la vidéo partielle
    qu'iRacing laisse dans son dossier et le son partiel sont supprimés, rien ne traîne ;
    la reprise refilme ce moment. Ce qui était fini avant (clips déjà rangés) est gardé."""
    _wait_new_file(vdir, before, timeout=20)          # iRacing finit d'écrire le fichier
    jetes = [p for p, m in _files(vdir).items() if p not in before or m > before[p]]
    for f in [*jetes, *partiels]:
        for _ in range(10):
            try:
                f.unlink(missing_ok=True)
                break
            except OSError:                           # encore ouvert par iRacing
                time.sleep(1)
        else:
            say(f"  {f.name} : morceau non supprimé (fichier occupé).")
    say("  Capture interrompue à la demande : vidéo et son partiels supprimés.")

def _group_nums(ir) -> dict[str, int]:
    groups = (ir["CameraInfo"] or {}).get("Groups", [])
    return {str(g.get("GroupName", "")).lower(): g.get("GroupNum") for g in groups}


def _switch(ir, car_number: str, group: str, nums: dict[str, int], say=print) -> None:
    from .highlights import is_forbidden
    if is_forbidden(group):
        say(f"  caméra « {group} » interdite (TV ou vue lointaine), on garde la précédente")
        return
    num = nums.get(group.lower())
    if num is None:
        say(f"  caméra « {group} » absente, on garde la précédente")
        return
    ir.cam_switch_num(car_number, num, 0)


def capture_clip(ir, clip: dict, session_num: int, car_number: str, dest: Path, say=print,
                 son: str | None = None) -> dict | None:
    """son : nom de la sortie audio virtuelle où joue iRacing (iretro.son_capture) ;
    elle est enregistrée pendant la capture et remise dans le clip. None : le son
    de la capture d'iRacing est gardé tel quel."""
    import irsdk
    from contextlib import nullcontext
    from .enregistreur_son import Enregistreur, remettre_son
    from .synchro import LATENCE_CAMERA_S, camera_repere, trouver_coupe
    nums = _group_nums(ir)
    plan = clip.get("camera_plan") or [{"from_s": clip["start_s"], "to_s": clip["end_s"], "group": "Chase"}]
    from .scan_replay import seek
    seek(ir, session_num, clip["start_s"] - PREROLL_S)
    groupes = [g.get("GroupName", "") for g in (ir["CameraInfo"] or {}).get("Groups", [])]
    repere = camera_repere(plan[0]["group"], groupes)
    if repere and repere.lower() in nums:
        ir.cam_switch_num(car_number, nums[repere.lower()], 0)
    else:
        _switch(ir, car_number, plan[0]["group"], nums, say)
    state = ir["CamCameraState"] or 0
    ir.cam_set_state(state | irsdk.CameraState.ui_hidden)
    time.sleep(1.0)

    vdir = IRACING_VIDEOS
    before = _files(vdir)
    ir.replay_set_play_speed(1)
    # démarrer la capture au début du clip
    enreg = Enregistreur(son, dest / f"{clip['id']}.wav") if son else nullcontext()
    t_coupe = s_coupe = None
    try:
        with enreg:
            while (ir["SessionTime"] or 0) < clip["start_s"] - AVANCE_S:
                time.sleep(0.005)
            t_ordre = time.perf_counter()
            ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
            try:
                t_start = ir["SessionTime"]
                if repere:
                    while (ir["SessionTime"] or 0) < clip["start_s"]:
                        time.sleep(0.002)
                    _switch(ir, car_number, plan[0]["group"], nums, say)
                    t_coupe, s_coupe = time.perf_counter(), ir["SessionTime"]
                current = plan[0]["group"]
                deadline = time.time() + (clip["end_s"] - clip["start_s"]) + 30
                while time.time() < deadline:
                    t = ir["SessionTime"] or 0
                    if t >= clip["end_s"]:
                        break
                    seg = next((p for p in plan if p["from_s"] <= t < p["to_s"]), None)
                    if seg and seg["group"] != current:
                        _switch(ir, car_number, seg["group"], nums, say)
                        current = seg["group"]
                    time.sleep(0.02)
            finally:
                ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)   # même sur une erreur
                time.sleep(0.5)  # le son de la fin du clip
    except KeyboardInterrupt:
        jeter_capture_interrompue(vdir, before, [dest / f"{clip['id']}.wav"] if son else [], say)
        raise
    ir.replay_set_play_speed(0)
    f = _wait_new_file(vdir, before)
    if f is None:
        say(f"  {clip['id']} : aucun fichier vidéo produit (capture vidéo activée dans iRacing ?)")
        return None
    target = dest / f"{clip['id']}{f.suffix.lower()}"
    if target.exists():                                # jamais supprimer une vidéo : l'ancienne est renommée
        target.rename(target.with_name(f"{target.stem}-{time.strftime('%Y%m%d-%H%M%S')}{target.suffix}"))
    shutil.move(str(f), target)
    # Dater la première image : par la coupe de repère, sinon par le retard typique.
    v_coupe = trouver_coupe(target, t_coupe - t_ordre, AVANCE_S) if t_coupe is not None else None
    if v_coupe is not None:
        debut_s = float(s_coupe) + LATENCE_CAMERA_S - v_coupe
        t_image0 = t_coupe + LATENCE_CAMERA_S - v_coupe
        synchro = "coupe"
    else:
        debut_s = float(t_start) + RETARD_TYPIQUE_S
        t_image0 = t_ordre + RETARD_TYPIQUE_S
        synchro = "estimee"
        say(f"  {clip['id']} : coupe de repère introuvable, début de la vidéo estimé (± 0,3 s)")
    if son and enreg.prise is None:
        say(f"  {clip['id']} : son non enregistré ({enreg.erreur}), le clip garde celui de la capture.")
    elif son:
        try:
            remettre_son(target, enreg.prise, t_image0, retard_s=0.0)
        except RuntimeError as e:
            say(f"  {clip['id']} : {e} (le clip garde le son de la capture d'iRacing)")
    return {"fichier": target.name, "debut_s": round(debut_s, 3), "synchro": synchro}


def capture_all(ir, detection: dict, dest: Path, only: set[str] | None = None, say=print,
                son: str | None = None) -> dict:
    """son : voir capture_clip."""
    from .scan_replay import race_session_num
    dest.mkdir(parents=True, exist_ok=True)
    sn = detection.get("race", {}).get("session_num")
    if sn is None:
        sn = race_session_num(ir)
    car_number = str(detection["player"].get("car_number") or "")
    if not car_number:
        from .common import player_car
        car_number = str(player_car(ir).get("car_number"))
    out_file = dest / "captures.json"
    captures = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else {}
    clips = [c for c in detection["clips"] if not only or c["id"] in only]
    for i, clip in enumerate(clips, 1):
        say(f"Clip {clip['id']} ({i}/{len(clips)}) : {clip['start_s']:.0f}-{clip['end_s']:.0f} s, "
            f"{clip['duration_s']:.0f} s")
        res = capture_clip(ir, clip, sn, car_number, dest, say, son=son)
        if res:
            captures[clip["id"]] = res
            out_file.write_text(json.dumps(captures, indent=2, ensure_ascii=False), encoding="utf-8")
    return captures


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("moments", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--clips", dest="only", help="ids à capturer, séparés par des virgules")
    a = p.parse_args()
    ir = connect(timeout_s=10)
    if ir is None:
        raise SystemExit("iRacing ne répond pas : ouvrir le replay d'abord.")
    detection = json.loads(a.moments.read_text(encoding="utf-8"))
    only = set(a.only.split(",")) if a.only else None
    caps = capture_all(ir, detection, a.clips, only)
    print(f"{len(caps)} clips capturés dans {a.clips}")


if __name__ == "__main__":
    main()
