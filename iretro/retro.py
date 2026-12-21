"""Rétrospective complète d'une course, sans clic.

Enchaîne : ouverture du replay (application iRacing), lecture en accéléré
pour extraire les données, détection des moments forts, filmage, puis montage
de la vidéo finale.

Prise unique (décision du 20/12, réglage [capture] prise_unique, par défaut) : avec
--course-entiere, la course est filmée une seule fois, avec le plan de caméras de
toute la course (moments.json, race_camera_plan), et les moments sont découpés dans
cette vidéo : plus de clips filmés à part. Une course déjà filmée clip par clip
garde ses clips. Si iRacing lâche en plein filmage, aucun moment n'est monté : la
course est refilmée à la reprise (--reprendre, lot du soir suivant). Sans
--course-entiere, ou avec prise_unique = false, chaque clip est filmé à part,
comme avant. Le lot du soir passe --sans-montage : la vidéo montée des moments se
fait à la demande (décision de Quentin du 20/12), par cette commande ou par
`python -m iretro.plan_montage moments.json clips --monter`.

La vidéo finale va dans iRacingRetro/videos/<nom du replay>.mp4,
avec toutes les autres. Les données de travail vont dans
iRacingRetro/courses/<nom du replay>/ : trace.jsonl.gz, moments.json,
course_entiere.mp4 et .json, clips/ (plan.json ; c01.mp4…, captures.json
pour les clips filmés à part).

iRacing est refermé dès qu'il n'est plus utile (après la capture, avant le
montage), et aussi en cas d'erreur. Seuls les programmes que la chaîne a
ouverts elle-même sont fermés : un simulateur déjà ouvert (--deja-ouvert)
reste ouvert, et rien n'est fermé si une voiture est en piste.

Usage :
  python -m iretro.retro                    le replay le plus récent
  python -m iretro.retro "oulton_park8.rpy"  un replay précis
  python -m iretro.retro --deja-ouvert      utiliser le replay déjà ouvert dans le simulateur
  python -m iretro.retro --score-min 40     ne garder que les moments les plus forts
  python -m iretro.retro --course-entiere  filmer la course entière, d'où sont découpés les moments
Options pour reprendre une étape : --sans-scan (réutilise trace.jsonl.gz),
--sans-capture (réutilise les clips filmés à part), --sans-montage.
--reprendre : saute tout ce qui est déjà fait (trace, clips déjà capturés,
course entière, vidéo finale), pour relancer une course qui a échoué.
--garder-iracing : ne pas refermer iRacing à la fin.
--ecran principal : ne pas utiliser l'écran virtuel (par défaut, s'il existe un
écran virtuel 16/9, iRacing s'y ouvre en fond et la capture sort en 16/9 :
voir iretro.ecran_capture).
--son enceintes : laisser iRacing jouer dans les enceintes (par défaut, s'il existe
une sortie audio virtuelle comme VB-CABLE, iRacing y joue le temps du traitement,
elle est enregistrée et remise dans les clips : voir iretro.son_capture).
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from .common import arret_propre, connect, data_dir, lower_priority, videos_dir
from .config import config
from . import formats
from .formats import MONTAGE_PLAN, clip_captures, is_filmed


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def clips_mal_filmes(clips_dir: Path, fichiers: dict[str, str], sonder=None) -> set[str]:
    """Clips déjà capturés qui ne sont pas filmés comme la chaîne le fait aujourd'hui
    (voir ``montage.capture_conforme``). Sans ffprobe, aucun n'est écarté."""
    from .montage import capture_conforme, trouver_outils
    if sonder is None:
        try:
            sonder = trouver_outils(None, "x264", False).sonder
        except SystemExit as e:
            log(f"Qualité des clips non vérifiée : {e}")
            return set()
    voulues = config().capture.images_par_s
    mauvais = set()
    for cid, nom in fichiers.items():
        try:
            info = sonder(clips_dir / nom)
        except RuntimeError:
            mauvais.add(cid)            # illisible : à refilmer
            continue
        if not capture_conforme(info, voulues):
            mauvais.add(cid)
    return mauvais


def reprise_prise_unique(folder: Path, out: Path) -> tuple[bool, bool]:
    """Reprise d'une course en prise unique : (course entière déjà bien filmée, vidéo des moments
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


def main(argv=None):
    arret_propre()               # bouton Arrêter : iRacing, son et écran remis par le finally ci-dessous
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("replay", nargs="?", help="nom ou chemin du .rpy (défaut : le plus récent)")
    p.add_argument("--deja-ouvert", action="store_true", help="le simulateur a déjà le replay ouvert")
    p.add_argument("--score-min", type=int, default=25)
    p.add_argument("--sans-scan", action="store_true")
    p.add_argument("--sans-capture", action="store_true")
    p.add_argument("--sans-montage", action="store_true")
    p.add_argument("--course-entiere", action="store_true", help="filmer aussi la course entière")
    camera = config().capture.camera_course
    p.add_argument("--camera-course", default=camera,
                   help=f"caméra de la course entière (défaut : {camera}, réglable dans config.toml)")
    p.add_argument("--course-max-min", type=float, help="essai : ne filmer que N minutes de la course entière")
    p.add_argument("--reprendre", action="store_true", help="sauter les étapes déjà faites")
    p.add_argument("--garder-iracing", action="store_true", help="ne pas refermer iRacing à la fin")
    p.add_argument("--ecran", choices=["auto", "principal"], default="auto",
                   help="auto : écran virtuel 16/9 s'il existe ; principal : réglages d'iRacing inchangés")
    p.add_argument("--son", choices=["virtuel", "enceintes"], default=config().capture.son,
                   help="virtuel : iRacing joue sur une sortie virtuelle non écoutée, enregistrée")
    a = p.parse_args(argv)
    lower_priority()

    from .launch_replay import open_replay, resolve_replay
    name = resolve_replay(a.replay) if not a.deja_ouvert else (a.replay or "replay-ouvert")
    folder = data_dir("courses") / Path(name).stem
    folder.mkdir(parents=True, exist_ok=True)
    trace_path, moments_path, clips_dir = folder / "trace.jsonl.gz", folder / "moments.json", folder / "clips"
    log(f"Dossier : {folder}")

    out = videos_dir() / f"{folder.name}.mp4"
    deja_captures, mal_filmes = set(), set()
    # Prise unique : les moments sont découpés dans la course entière, aucun clip n'est filmé à part.
    unique = a.course_entiere and config().capture.prise_unique
    if unique:
        a.sans_capture = True
    if a.reprendre and unique:
        a.sans_scan = a.sans_scan or trace_path.exists()
        filmee, montee = reprise_prise_unique(folder, out)
        if filmee:
            a.course_entiere = False
            log("Course entière déjà filmée.")
        if montee:
            a.sans_montage = True
            log(f"Vidéo déjà montée : {out}")
    elif a.reprendre:
        if trace_path.exists():
            a.sans_scan = True
        caps = clip_captures(clips_dir)
        if caps:
            deja_captures = {k for k, v in caps.items() if (clips_dir / v.get("fichier", "")).is_file()}
            mal_filmes = clips_mal_filmes(clips_dir, {k: caps[k]["fichier"] for k in deja_captures})
            if mal_filmes:
                # Clips d'un essai filmé autrement (petite fenêtre, 30 i/s : course de 17h40
                # du 19/12) : ils sont refilmés et le montage refait, au lieu d'être gardés.
                log(f"Clips pas filmés en 16/9 à {config().capture.images_par_s} i/s, à refaire : "
                    + ", ".join(sorted(mal_filmes)))
                deja_captures -= mal_filmes
        if a.course_entiere and is_filmed(folder):
            a.course_entiere = False
            log("Course entière déjà filmée.")
        prevus = set()
        if a.sans_scan and moments_path.exists():
            prevus = {c["id"] for c in formats.MOMENTS.load(moments_path).get("clips", [])}
        if out.exists() and prevus <= deja_captures and not mal_filmes:
            a.sans_montage = a.sans_capture = True
            log(f"Vidéo déjà montée : {out}")
        elif out.exists() and mal_filmes:
            log("Vidéo montée avec des clips mal filmés : refaite.")
        elif out.exists():
            # Montage fait avec une partie des clips seulement (essai court, 20/12) : il manque
            # des clips, on les capture et on refait le montage.
            log(f"Vidéo montée sans tous les clips ({len(prevus - deja_captures)} manquant(s)) : refaite.")
        elif prevus:
            if prevus <= deja_captures:
                a.sans_capture = True
                log("Clips déjà tous capturés.")

    from .fermeture import fermer_iracing, instantane
    avant = instantane()          # ce qui était déjà ouvert ne sera jamais fermé
    needs_sim = not (a.sans_scan and a.sans_capture) or a.course_entiere
    ir = None
    sortie_son = None
    course_ratee = False
    ini_modifies = False
    t0 = time.time()
    try:
        if needs_sim:
            ir = connect(timeout_s=5) if a.deja_ouvert else None
            if ir is None:
                from .ecran_capture import preparer
                from .launch_replay import process_running
                ini_modifies = preparer(a.ecran, sim_deja_ouvert=process_running("iRacingSim64DX11.exe"), say=log)
            if ir is None and a.son == "virtuel":
                from .son_capture import preparer as preparer_son
                sortie_son = preparer_son(process_running("iRacingSim64DX11.exe"), say=log)
            elif ir is None:
                from .son_capture import restaurer as restaurer_son
                restaurer_son(say=log)  # reste d'un traitement interrompu
            if ir is None:
                # Écran virtuel en service : l'application iRacing y est tenue aussi.
                from .ecran_capture import choisir_ecran, lister_ecrans
                ecran_ui = choisir_ecran(lister_ecrans()) if ini_modifies else None
                ir = open_replay(a.replay, say=log, ecran=ecran_ui)
            if ir is None:
                raise SystemExit("Impossible d'ouvrir le replay.")

        if not a.sans_scan:
            from .scan_replay import scan
            scan(ir, trace_path, say=log)
            log(f"Trace : {trace_path}")

        # Les événements de la course d'abord : les moments filmés en sont choisis. Calculés ici sans
        # être écrits : events.json est écrit par l'étape des événements du lot, après l'analyse et la
        # télémétrie qui le précisent (les événements filmés, eux, ne dépendent que du replay).
        from . import events
        from .formats import MOMENTS
        from .highlights import detect, filter_score, summary
        from .trace import load
        trace = load(trace_path)
        evenements = events.compute(folder, trace)
        result = filter_score(detect(trace, events=evenements), a.score_min)
        MOMENTS.write(moments_path, result)
        log("Moments forts :\n" + summary(result))

        nom_son = sortie_son.nom if sortie_son else None
        if not a.sans_capture:
            from .capture_clips import capture_all
            a_faire = {c["id"] for c in result["clips"]} - deja_captures
            if a_faire:
                if deja_captures:
                    log(f"{len(deja_captures)} clips déjà capturés, reste {len(a_faire)}.")
                capture_all(ir, result, clips_dir, only=a_faire, say=log, son=nom_son)

        if a.course_entiere:
            from .course_entiere import capture_ratee, filmer, fin_de_capture
            m = filmer(ir, folder, a.camera_course, result["player"].get("car_number"),
                       result.get("race", {}).get("session_num"), say=log, son=nom_son,
                       max_s=a.course_max_min * 60 if a.course_max_min else None,
                       arret_s=fin_de_capture(result.get("race"), config().capture.marge_apres_damier_s),
                       plan=result.get("race_camera_plan") if unique else None)
            if capture_ratee(m, essai=bool(a.course_max_min)):
                log("Attention : la course entière n'a pas été filmée en entier.")
                course_ratee = True
    finally:
        # iRacing ne sert plus : on le referme avant le montage, qui a besoin de la machine.
        # Application iRacing remise à sa place d'origine (réduite) une fois le simulateur
        # fermé et juste avant de la fermer : elle enregistre la position que Quentin lui connaît.
        from .fenetres_ui import liberer
        if sortie_son and not a.garder_iracing:
            from .son_capture import lacher
            lacher(say=log)         # simulateur rendu à la sortie par défaut avant sa fermeture
        if not a.garder_iracing:
            fermer_iracing(avant, ir, say=log, avant_appli=liberer)
        else:
            liberer(attente_s=0)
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

    if unique and course_ratee and not a.sans_montage:
        # Prise unique : les moments sont dans la course entière, coupée ou perdue. Rien n'est monté ;
        # la reprise refilme la course puis monte la vidéo.
        log("Vidéo des moments forts non montée : la course entière est à refilmer.")
        a.sans_montage = True
    if not a.sans_montage:
        from .common import DATA_DIR
        from .formats import FULL_RACE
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
        raise SystemExit(3)   # course entière à refaire (et, en prise unique, la vidéo des moments forts)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:      # bouton Arrêter : iRacing, son et écran déjà remis par main
        log("Capture interrompue à la demande.")
        raise SystemExit(130) from None
