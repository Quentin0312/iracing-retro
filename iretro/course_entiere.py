"""Filme la course entière avec une seule caméra qui suit ma voiture.

En plus des clips des moments forts, la course complète est capturée en x1
avec la capture native d'iRacing, pour pouvoir revoir n'importe quel passage
sans rouvrir le replay (décision du 19/12). Vidéo brute, sans overlay, jamais
supprimée.

Sorties, dans le dossier de la course (iRacingRetro/courses/<replay>/) :
  course_entiere.mp4    la vidéo (course_entiere-02.mp4… si iRacing coupe la capture)
  course_entiere.json   de quoi la synchroniser avec les données :
    {"version": 1, "fichier": "courses/<replay>/course_entiere.mp4",
     "debut_s": <SessionTime de la 1re image>, "fin_s": <SessionTime à l'arrêt>,
     "camera": "Chase", "car_number": "12", "session_num": 2,
     "segments": [{"fichier": ..., "debut_s": ..., "fin_s": ...}]}
  Les chemins sont relatifs à la racine iRacingRetro/.

La capture s'arrête `marge_apres_damier_s` (config, 15 s) après mon passage sous le damier
(`fin_de_capture`), pas à la fin du replay ; `fin_s` du manifeste est alors cet instant.

Prérequis : iRacing ouvert sur le replay, capture vidéo activée.

Usage : python -m iretro.course_entiere DOSSIER_DE_LA_COURSE [--camera Chase]
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from .common import DATA_DIR, IRACING_VIDEOS, connect
from .config import config

FICHIER_JSON = "course_entiere.json"
NOM_VIDEO = "course_entiere"
CAMERA_PAR_DEFAUT = config().capture.camera_course   # réglable : [capture] camera_course
ARRET_SI_FIGE_S = 5.0        # le temps n'avance plus : fin du replay
VERIF_CAMERA_S = 2.0         # remet la caméra sur ma voiture si elle a bougé


# ---------- fonctions pures (testées sans iRacing) ----------
def nom_segment(i: int, suffixe: str) -> str:
    """1 -> course_entiere.mp4, 2 -> course_entiere-02.mp4"""
    return f"{NOM_VIDEO}{suffixe}" if i == 1 else f"{NOM_VIDEO}-{i:02d}{suffixe}"


def relatif(p: Path, racine: Path = None) -> str:
    """Chemin relatif à la racine iRacingRetro/, avec des « / » (absolu s'il est ailleurs)."""
    racine = racine or DATA_DIR
    try:
        return p.resolve().relative_to(racine.resolve()).as_posix()
    except ValueError:
        return p.resolve().as_posix()


def manifeste(segments: list[dict], camera: str, car_number: str, session_num: int, complete: bool = True) -> dict:
    """complete : False pour un essai coupé avant la fin de la course."""
    return {"version": 1, "fichier": segments[0]["fichier"], "debut_s": segments[0]["debut_s"],
            "fin_s": segments[-1]["fin_s"], "camera": camera, "car_number": car_number,
            "session_num": session_num, "complete": complete, "segments": segments}


def fin_de_capture(race: dict | None, marge_s: float) -> float | None:
    """SessionTime où arrêter la capture : mon passage sous le damier (ou le damier s'il n'est
    pas connu pour moi) plus une marge. None si les données ne disent rien : on filme alors
    jusqu'à la fin du replay, comme avant."""
    race = race or {}
    reperes = [x for x in (race.get("finish_s"), race.get("checkered_s")) if x is not None]
    return max(reperes) + marge_s if reperes else None


def deja_faite(dossier: Path) -> bool:
    """La course entière est déjà filmée : manifeste présent et vidéos là."""
    f = dossier / FICHIER_JSON
    if not f.exists():
        return False
    try:
        m = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if m.get("complete") is False:          # essai court : la vraie course reste à filmer
        return False
    d, f_ = m.get("debut_s"), m.get("fin_s")
    if d is not None and f_ is not None and f_ <= d:   # manifeste faux (début périmé, essai du 19/12)
        return False
    return bool(m.get("segments")) and all((dossier / Path(s["fichier"]).name).exists() for s in m["segments"])


def choisir_camera(voulue: str, groupes: dict[str, int]) -> str | None:
    """Groupe à utiliser : celui demandé s'il existe et est autorisé, sinon Chase,
    sinon la première caméra autorisée (jamais TV ni vue lointaine)."""
    from .highlights import is_forbidden
    for cand in (voulue, CAMERA_PAR_DEFAUT, "Far Chase", "Rear Chase"):
        if cand and not is_forbidden(cand) and cand.lower() in groupes:
            return cand.lower()
    return next((g for g in groupes if not is_forbidden(g)), None)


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
    return vals[-1] if vals else None


# ---------- iRacing ----------
def _nouveaux(d: Path, avant: dict) -> list[Path]:
    from .capture_clips import _files
    return sorted((p for p, m in _files(d).items() if p not in avant or m > avant[p]), key=lambda p: p.stat().st_mtime)


def capture_ratee(m: dict | None, essai: bool = False) -> bool:
    """La course entière est à refilmer : rien de filmé, ou capture coupée (simulateur perdu,
    vidéo illisible). Un essai volontairement court (--course-max-min) n'est pas un échec."""
    return m is None or (not m.get("complete", True) and not essai)


def filmer(ir, dossier: Path, camera: str = CAMERA_PAR_DEFAUT, car_number: str = None,
           session_num: int = None, say=print, max_s: float = None, son: str | None = None,
           arret_s: float | None = None) -> dict | None:
    """Capture la session de course du début à la fin (ou max_s secondes, pour un essai).
    arret_s : SessionTime où s'arrêter (peu après le damier, voir fin_de_capture) ; sans, fin du replay.
    son : sortie audio virtuelle où joue iRacing (iretro.son_capture), enregistrée et
    remise dans la vidéo. Renvoie le manifeste, ou None."""
    import irsdk
    from contextlib import nullcontext
    from .enregistreur_son import Enregistreur, duree_video, remettre_son
    from .synchro import LATENCE_CAMERA_S, camera_repere, trouver_coupe
    from .capture_clips import _files, _group_nums, _wait_new_file
    from .scan_replay import race_session_num, seek
    from .common import player_car

    dossier.mkdir(parents=True, exist_ok=True)
    sn = race_session_num(ir) if session_num is None else session_num
    car_number = str(car_number or player_car(ir).get("car_number") or "")
    groupes = _group_nums(ir)
    nom_cam = choisir_camera(camera, groupes)
    if not car_number or nom_cam is None:
        say("Course entière : voiture ou caméra introuvable.")
        return None
    num_cam = groupes[nom_cam]
    say(f"Course entière : caméra {nom_cam}, voiture n°{car_number}.")

    if not seek(ir, sn, 0):
        say("Course entière : impossible de se placer au début de la course.")
        return None
    ir.cam_switch_num(car_number, num_cam, 0)
    ir.cam_set_state((ir["CamCameraState"] or 0) | irsdk.CameraState.ui_hidden)
    time.sleep(1.0)
    car_idx = ir["CamCarIdx"]
    # Caméra repère au début, puis coupe vers la caméra prévue à un instant connu :
    # date la 1re image (la capture démarre avec un retard variable, iretro.synchro).
    repere = camera_repere(nom_cam, list(groupes))
    if repere:
        ir.cam_switch_num(car_number, groupes[repere.lower()], 0)
        time.sleep(0.3)

    vdir = IRACING_VIDEOS
    avant = _files(vdir)
    ir.replay_set_play_speed(1)
    # Juste après un saut, SessionTime garde un moment l'ancienne valeur (essai du
    # 19/12 : 491 s lu alors que la vidéo partait de 0 s). On attend qu'il avance
    # vraiment à vitesse normale avant de lancer la capture et de noter le début.
    attendre_temps_frais(lambda: ir["SessionTime"])
    enreg = Enregistreur(son, dossier / f"{NOM_VIDEO}.wav") if son else nullcontext()
    enreg.__enter__()
    capture_lancee = False
    t_ordre = time.perf_counter()
    debut = t_coupe = s_coupe = fin = None
    coupe = interrompu = False
    try:
        t_ordre = time.perf_counter()
        ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
        capture_lancee = True
        debut = ir["SessionTime"]
        if repere:
            time.sleep(1.6)
            ir.cam_switch_num(car_number, num_cam, 0)
            t_coupe, s_coupe = time.perf_counter(), ir["SessionTime"]
        t_prec, fige_depuis, verif = debut, time.time(), time.time()
        t0 = time.time()
        prochain_point = t0 + 300
        while True:
            t, num = ir["SessionTime"], ir["SessionNum"]
            if num is not None and num != sn:
                break                                  # session suivante : la course est finie
            if t is not None and t != t_prec:
                t_prec, fige_depuis = t, time.time()
            elif time.time() - fige_depuis > ARRET_SI_FIGE_S:
                if not getattr(ir, "is_connected", True):
                    say("Course entière : simulateur perdu en cours de capture, course à refilmer.")
                    coupe = True
                break                                  # fin du replay (ou simulateur perdu)
            if arret_s is not None and t is not None and t >= arret_s:
                say(f"Course entière : arrivée passée, arrêt à {int(t // 60)} min {int(t % 60):02d} s de session.")
                break                                  # course finie : le reste du replay n'est pas filmé
            if max_s and time.time() - t0 > max_s:
                say(f"Course entière : arrêt au bout de {max_s / 60:.0f} min (essai).")
                coupe = True
                break
            if time.time() - verif > VERIF_CAMERA_S:
                verif = time.time()
                if ir["CamGroupNumber"] != num_cam or (car_idx is not None and ir["CamCarIdx"] != car_idx):
                    ir.cam_switch_num(car_number, num_cam, 0)
            if time.time() > prochain_point and t is not None:
                prochain_point += 300
                say(f"  course entière : {int(t // 60)} min de course filmées")
            time.sleep(0.1)
    except KeyboardInterrupt:
        interrompu = True
        raise
    finally:
        # Toujours arrêter la capture et l'enregistreur, même sur une erreur ou un Ctrl+C.
        try:
            fin = ir["SessionTime"]
            if capture_lancee:
                ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)
                time.sleep(0.5)
            ir.replay_set_play_speed(0)
        finally:
            enreg.__exit__(None, None, None)
        if interrompu:          # bouton Arrêter : ni vidéo ni son partiels qui traînent
            from .capture_clips import jeter_capture_interrompue
            jeter_capture_interrompue(vdir, avant, [dossier / f"{NOM_VIDEO}.wav"] if son else [], say)

    dernier = _wait_new_file(vdir, avant, timeout=180)
    fichiers = _nouveaux(vdir, avant) or ([dernier] if dernier else [])
    if not fichiers:
        say("Course entière : aucun fichier vidéo produit (capture vidéo activée dans iRacing ?)")
        return None
    segments = []
    for i, f in enumerate(fichiers, 1):
        cible = dossier / nom_segment(i, f.suffix.lower())
        if cible.exists():                             # jamais écraser une vidéo
            cible = dossier / f"{cible.stem}-{time.strftime('%Y%m%d-%H%M%S')}{cible.suffix}"
        shutil.move(str(f), cible)
        segments.append({"fichier": relatif(cible), "debut_s": None, "fin_s": None})
    # La capture native ne dit pas où chaque morceau commence : seul le premier est connu,
    # daté par la coupe de repère si on la retrouve.
    premier = dossier / Path(segments[0]["fichier"]).name
    v_coupe = trouver_coupe(premier, t_coupe - t_ordre, 1.6) if t_coupe is not None else None
    if v_coupe is not None:
        debut = float(s_coupe) + LATENCE_CAMERA_S - v_coupe
        t_image0 = t_coupe + LATENCE_CAMERA_S - v_coupe
    else:
        t_image0 = t_ordre + 0.13
        if repere:
            say("Course entière : coupe de repère introuvable, début estimé (± 0,3 s).")
    segments[0]["debut_s"] = round(float(debut), 3) if debut is not None else None
    segments[0]["synchro"] = "coupe" if v_coupe is not None else "estimee"
    if son and enreg.prise is None:
        say(f"Course entière : son non enregistré ({enreg.erreur}).")
    elif son:
        # Les morceaux se suivent sans trou : chacun commence où le précédent finit.
        t = t_image0
        for sg in segments:
            f = dossier / Path(sg["fichier"]).name
            d = duree_video(f)
            try:
                remettre_son(f, enreg.prise, t, retard_s=0.0, garder_wav=True)
            except RuntimeError as e:
                say(f"Course entière : {e}")
            if d is None:
                break
            t += d
        enreg.prise.wav.unlink(missing_ok=True)
    segments[-1]["fin_s"] = round(float(fin), 3) if fin is not None else None
    illisibles = [sg["fichier"] for sg in segments if duree_video(dossier / Path(sg["fichier"]).name) is None]
    if illisibles:
        # Capture interrompue (simulateur fermé ou planté) : vidéo sans index, illisible.
        # Un fichier corrompu ne se garde pas (décision de Quentin du 20/12 : la règle « ne
        # jamais supprimer de vidéo » vaut pour les vidéos lisibles). La course reste à refilmer.
        for f in illisibles:
            (dossier / Path(f).name).unlink(missing_ok=True)
        say(f"Course entière : vidéo illisible supprimée ({', '.join(Path(f).name for f in illisibles)}), "
            "course à refilmer.")
        coupe = True
    m = manifeste(segments, nom_cam, car_number, sn, complete=not coupe)
    m["camera"] = next((g for g in (ir["CameraInfo"] or {}).get("Groups", [])
                        if str(g.get("GroupName", "")).lower() == nom_cam), {}).get("GroupName", nom_cam)
    (dossier / FICHIER_JSON).write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    say(f"Course entière : {len(segments)} fichier(s), {(time.time() - t0) / 60:.0f} min de capture.")
    return m


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path)
    p.add_argument("--camera", default=CAMERA_PAR_DEFAUT)
    a = p.parse_args()
    ir = connect(timeout_s=10)
    if ir is None:
        raise SystemExit("iRacing ne répond pas : ouvrir le replay d'abord.")
    if filmer(ir, a.dossier, a.camera) is None:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
