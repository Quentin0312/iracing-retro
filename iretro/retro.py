"""Rétrospective complète d'une course, sans clic.

Enchaîne : ouverture du replay (application iRacing), lecture en accéléré
pour extraire les données, détection des moments forts, filmage, puis montage
de la vidéo finale.

Une seule façon de filmer (prise unique, décision du 20/12 ; l'ancien filmage clip par clip a été
retiré le 22/12) : la course est filmée une fois, avec le plan de caméras de toute la course
(moments.json, race_camera_plan), et les moments sont découpés dans cette vidéo. Une course filmée
clip par clip avant le 20/12 garde ses clips, que le montage sait encore lire. Si iRacing lâche en
plein filmage, rien n'est monté : la course est refilmée à la reprise (--reprendre, lot du soir
suivant). Le lot du soir passe --sans-montage : la vidéo montée des moments se fait à la demande
(décision de Quentin du 20/12), par cette commande ou par
`python -m iretro.plan_montage moments.json clips --monter`.

La vidéo finale va dans iRacingRetro/videos/<nom du replay>.mp4,
avec toutes les autres. Les données de travail vont dans
iRacingRetro/courses/<nom du replay>/ : trace.jsonl.gz, moments.json,
course_entiere.mp4 et .json, clips/plan.json.

iRacing est refermé dès qu'il n'est plus utile (après la capture, avant le
montage), et aussi en cas d'erreur. Seuls les programmes que la chaîne a
ouverts elle-même sont fermés : un simulateur déjà ouvert (--deja-ouvert)
reste ouvert, et rien n'est fermé si une voiture est en piste.

Usage :
  python -m iretro.retro                    le replay le plus récent
  python -m iretro.retro "oulton_park8.rpy"  un replay précis
  python -m iretro.retro --deja-ouvert      utiliser le replay déjà ouvert dans le simulateur
  python -m iretro.retro --score-min 40     ne garder que les moments les plus forts
Options pour reprendre une étape : --sans-scan (réutilise trace.jsonl.gz),
--sans-capture (ne filme pas : données et moments seulement, ou course déjà filmée), --sans-montage.
--reprendre : saute tout ce qui est déjà fait (trace, course filmée, vidéo
finale), pour relancer une course qui a échoué. Une course déjà filmée depuis un
autre fichier de replay ne l'est pas deux fois (code de sortie 8) : voir iretro.same_race.
--garder-iracing : ne pas refermer iRacing à la fin.
--ecran principal : ne pas utiliser l'écran virtuel (par défaut, s'il existe un
écran virtuel 16/9, iRacing s'y ouvre en fond et la capture sort en 16/9 :
voir iretro.ecran_capture).
Écran : iRacing s'ouvre à l'écran même si Quentin joue dans son casque VR ; sans preuve qu'il
s'y ouvre, rien n'est filmé (code de sortie 7) : voir iretro.iracing.display_mode.
Son : iRacing joue sur la sortie audio virtuelle (VB-CABLE) le temps du traitement, elle est
enregistrée et remise dans la vidéo : voir iretro.son_capture.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from . import same_race
from .awake import keep_awake
from .common import arret_propre, connect, data_dir, lower_priority, videos_dir
from .config import config
from .fermeture import SIM_EXE, mettre_en_pause
from .formats import FULL_RACE, MOMENTS, MONTAGE_PLAN, clip_captures, is_filmed
from .iracing import display_mode


CODE_SPECTATEUR = 5            # code de sortie : replay enregistré en spectateur, ma voiture n'y roule pas
CODE_SANS_COURSE = 6           # code de sortie : replay d'une séance sans course (essais libres…)
CODE_DEJA_FILMEE = 8           # code de sortie : course déjà filmée, depuis un autre fichier de replay


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def reprise(folder: Path, out: Path) -> tuple[bool, bool]:
    """Reprise d'une course : (course entière déjà bien filmée, vidéo des moments
    déjà montée). La vidéo montée ne compte que si elle est plus récente que la course filmée :
    sinon elle vient d'un autre essai (capture courte, montage interrompu), et elle est refaite.
    Une compression faite après le montage réécrit le manifeste : la vidéo est alors refaite à la
    reprise suivante, ce qui ne coûte que le montage."""
    from .course_entiere import FICHIER_JSON
    filmee = is_filmed(folder)
    try:
        montee = filmee and out.stat().st_mtime >= (folder / FICHIER_JSON).stat().st_mtime
    except OSError:
        montee = False
    return filmee, montee


def clips_deja_filmes(folder: Path) -> bool:
    """Course d'avant la prise unique : jamais filmée en entier, mais tous ses clips l'ont été à part.
    Elle les garde : la reprendre ne refait que le montage."""
    if FULL_RACE.read(folder) is not None:
        return False
    clips = (MOMENTS.read(folder) or {}).get("clips") or []
    filmes = clip_captures(folder / "clips")
    return bool(clips) and all((folder / "clips" / (filmes.get(c["id"]) or {}).get("fichier", "?")).is_file() for c in clips)


def nom_de_course(replay: str) -> str:
    """Le dossier de la course de ce replay : comme le lot, iRacing ayant pu réutiliser le nom du fichier."""
    from . import batch_state
    from .common import DATA_DIR
    from .launch_replay import replay_dir
    noms = batch_state.identify([replay_dir() / replay], batch_state.load_state(DATA_DIR / "lot"), DATA_DIR)
    return Path(next(iter(noms), replay)).stem


def main(argv=None):
    arret_propre()               # bouton Arrêter : iRacing, son et écran remis par le finally ci-dessous
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("replay", nargs="?", help="nom ou chemin du .rpy (défaut : le plus récent)")
    p.add_argument("--course", help="nom de la course (son dossier), s'il diffère du nom du replay")
    p.add_argument("--deja-ouvert", action="store_true", help="le simulateur a déjà le replay ouvert")
    p.add_argument("--score-min", type=int, default=25)
    p.add_argument("--sans-scan", action="store_true")
    p.add_argument("--sans-capture", action="store_true", help="ne pas filmer la course")
    p.add_argument("--sans-montage", action="store_true")
    camera = config().capture.camera_course
    p.add_argument("--camera-course", default=camera,
                   help=f"caméra par défaut du plan (défaut : {camera}, réglable dans config.toml)")
    p.add_argument("--course-max-min", type=float, help="essai : ne filmer que N minutes de la course")
    p.add_argument("--reprendre", action="store_true", help="sauter les étapes déjà faites")
    p.add_argument("--garder-iracing", action="store_true", help="ne pas refermer iRacing à la fin")
    p.add_argument("--ecran", choices=["auto", "principal"], default="auto",
                   help="auto : écran virtuel 16/9 s'il existe ; principal : réglages d'iRacing inchangés")
    a = p.parse_args(argv)
    lower_priority()

    from .launch_replay import open_replay, resolve_replay
    name = resolve_replay(a.replay) if not a.deja_ouvert else (a.replay or "replay-ouvert")
    folder = data_dir("courses") / (a.course or (Path(name).stem if a.deja_ouvert else nom_de_course(name)))
    folder.mkdir(parents=True, exist_ok=True)
    trace_path, moments_path, clips_dir = folder / "trace.jsonl.gz", folder / "moments.json", folder / "clips"
    log(f"Dossier : {folder}")

    out = videos_dir() / f"{folder.name}.mp4"
    if a.reprendre:
        a.sans_scan = a.sans_scan or trace_path.exists()
        filmee, montee = reprise(folder, out)
        if filmee:
            a.sans_capture = True
            log("Course entière déjà filmée.")
        elif clips_deja_filmes(folder):
            a.sans_capture = True
            log("Clips déjà filmés à part : la course n'est pas refilmée.")
        if montee:
            a.sans_montage = True
            log(f"Vidéo déjà montée : {out}")

    from .fermeture import fermer_iracing, instantane
    from .trace import load
    # Trace déjà lue : relue avant d'ouvrir iRacing, qui ne sert à rien pour un replay de spectateur.
    trace = load(trace_path) if a.sans_scan else None
    avant = instantane()          # ce qui était déjà ouvert ne sera jamais fermé
    needs_sim = not (a.sans_scan and a.sans_capture)
    ir = None
    sortie_son = None
    ecran_ui = None              # écran virtuel où iRacing s'est ouvert
    course_ratee = False
    ini_modifies = False
    t0 = time.time()
    keep_awake(screen=needs_sim)  # sans souris ni clavier, Windows éteindrait l'écran puis mettrait le PC en veille
    try:
        if needs_sim:
            ir = connect(timeout_s=5) if a.deja_ouvert else None
            if ir is None:
                from .ecran_capture import CODE_SANS_ECRAN, EcranVirtuelAbsent, preparer
                from .launch_replay import process_running
                try:
                    ini_modifies = preparer(a.ecran, sim_deja_ouvert=process_running(SIM_EXE), say=log)
                except EcranVirtuelAbsent as e:
                    log(str(e))
                    raise SystemExit(CODE_SANS_ECRAN) from e
                from .son_capture import preparer as preparer_son
                sortie_son = preparer_son(process_running(SIM_EXE), say=log)
                # Écran virtuel en service : l'application iRacing y est tenue aussi.
                from .ecran_capture import choisir_ecran, lister_ecrans
                ecran_ui = choisir_ecran(lister_ecrans()) if ini_modifies and a.ecran != "principal" else None
                try:
                    ir = open_replay(a.replay, say=log, ecran=ecran_ui)
                except display_mode.NotOnMonitor as e:
                    log(str(e))
                    raise SystemExit(display_mode.CODE_NOT_ON_MONITOR) from e
            if ir is None:
                raise SystemExit("Impossible d'ouvrir le replay.")

        if trace is None:
            from .scan_replay import scan
            scan(ir, trace_path, say=log)
            log(f"Trace : {trace_path}")
            trace = load(trace_path)

        # Les événements de la course d'abord : les moments filmés en sont choisis, sur le replay et le
        # verdict d'iRacing seuls, comme à l'extraction. Pas écrits ici : events.json est écrit par
        # l'étape des événements du lot, après l'analyse et la télémétrie qui le précisent.
        from . import events
        from .course_entiere import fin_de_course
        from .highlights import detect, filter_score, summary
        evenements = events.for_moments(folder, trace)
        result = filter_score(detect(trace, events=evenements), a.score_min)
        fin_course_s = fin_de_course(result.get("race"), trace.retired_s(trace.player))
        if a.reprendre and not a.sans_capture:
            same_race.check(folder, trace, fin_course_s, say=log)
        MOMENTS.write(moments_path, result)
        log("Moments forts :\n" + summary(result))

        id_son = sortie_son.id if sortie_son else None
        if not a.sans_capture:
            from .course_entiere import capture_ratee, filmer, marge_de_fin
            from .fenetre_sim import remplir
            if ecran_ui is not None:
                remplir(ecran_ui, say=log)
            m = filmer(ir, folder, a.camera_course, result["player"].get("car_number"),
                       result.get("race", {}).get("session_num"), say=log, son=id_son,
                       max_s=a.course_max_min * 60 if a.course_max_min else None,
                       fin_course_s=fin_course_s, marge_s=marge_de_fin(fin_course_s, result["moments"]),
                       plan=result.get("race_camera_plan"),
                       taille=(ecran_ui.largeur, ecran_ui.hauteur) if ecran_ui else None)
            if capture_ratee(m, essai=bool(a.course_max_min)):
                log("Attention : la course entière n'a pas été filmée en entier.")
                course_ratee = True
    finally:
        # iRacing ne sert plus : on le referme avant le montage, qui a besoin de la machine.
        # Application iRacing remise à sa place d'origine (réduite) une fois le simulateur
        # fermé et juste avant de la fermer : elle enregistre la position que Quentin lui connaît.
        from .fenetres_ui import liberer, rouvrir

        def avant_appli(**k):
            if display_mode.pending():         # choix écran ou casque VR pas encore rendu : il se règle dans l'appli
                rouvrir()
                display_mode.try_restore(say=log)
            liberer(**k)
        if sortie_son and not a.garder_iracing:
            from .son_capture import lacher
            mettre_en_pause(ir)     # rendu aux enceintes, il ne doit plus rien jouer
            lacher(say=log)         # simulateur rendu à la sortie par défaut avant sa fermeture
        if not a.garder_iracing:
            fermer_iracing(avant, ir, say=log, avant_appli=avant_appli)
        else:
            avant_appli(attente_s=0)
        from .fenetres_ui import remettre_appli
        remettre_appli(say=log)     # appli fermée : sa position d'origine dans config.json
        # iRacing réécrit ses ini en se fermant : on remet ceux de Quentin après.
        # S'il reste ouvert (--garder-iracing), la copie d'origine est gardée et
        # remise au prochain lancement de la chaîne.
        if ini_modifies and not a.garder_iracing:
            from .ecran_capture import restaurer
            restaurer(say=log)
        # Note du réglage audio effacée ; simulateur laissé ouvert (--garder-iracing) : il est
        # rendu à la sortie par défaut tout de suite, le son de la suite irait aux enceintes.
        if sortie_son:
            from .son_capture import restaurer as restaurer_son
            restaurer_son(say=log)
        keep_awake()                # l'écran peut s'éteindre pendant le montage

    if course_ratee and not a.sans_montage:
        # Les moments sont dans la course entière, coupée ou perdue. Rien n'est monté ;
        # la reprise refilme la course puis monte la vidéo.
        log("Vidéo des moments forts non montée : la course entière est à refilmer.")
        a.sans_montage = True
    if not a.sans_montage and FULL_RACE.read(folder) is None and not clip_captures(clips_dir):
        log("Course pas filmée : pas de vidéo des moments forts.")
        a.sans_montage = True
    if not a.sans_montage:
        from .common import DATA_DIR
        from .montage import monter
        from .plan_montage import construire
        plan, warnings = construire(result, clips_dir, FULL_RACE.read(folder), DATA_DIR)
        for w in warnings:
            log(f"Attention : {w}")
        clips_dir.mkdir(parents=True, exist_ok=True)
        plan_path = MONTAGE_PLAN.write(clips_dir, plan)
        monter(plan_path, out)
        log(f"Vidéo : {out}")
    log(f"Terminé en {(time.time() - t0) / 60:.1f} min.")
    if course_ratee:
        raise SystemExit(3)   # course entière à refaire, et la vidéo des moments forts


def lancer(argv=None) -> None:
    """`main`, avec un code de sortie à lui pour un replay qui n'est pas une course à moi (spectateur, essais
    libres) ou dont la course est déjà filmée : le lot l'écarte sans le retenter."""
    from .trace import NoRaceReplay, SpectatorReplay
    codes = {SpectatorReplay: CODE_SPECTATEUR, NoRaceReplay: CODE_SANS_COURSE, same_race.AlreadyFilmed: CODE_DEJA_FILMEE}
    try:
        main(argv)
    except tuple(codes) as e:   # iRacing, son et écran déjà remis par main
        log(f"Rien à analyser : {e}")
        raise SystemExit(codes[type(e)]) from None


if __name__ == "__main__":
    try:
        lancer()
    except KeyboardInterrupt:      # bouton Arrêter : iRacing, son et écran déjà remis par main
        log("Capture interrompue à la demande.")
        raise SystemExit(130) from None
