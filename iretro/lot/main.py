"""La commande `python -m iretro.lot` : ses options, le choix des courses, puis le lot (`batch`)."""
from __future__ import annotations

import argparse
import copy
import sys
import time
from datetime import datetime
from pathlib import Path

from .. import batch_state
from .. import lot as package
from ..config import config
from . import batch, paths, progress, recovery, steps


def lire_options(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m iretro.lot", description=package.__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--eteindre", action="store_true", help="éteindre le PC à la fin")
    p.add_argument("--simulation", action="store_true", help="dire ce qui serait fait, sans rien faire")
    p.add_argument("--replay", action="append", help="un replay précis (répétable)")
    p.add_argument("--depuis", help="AAAA-MM-JJ : replays modifiés depuis cette date")
    p.add_argument("--etat", action="store_true", help="afficher où en est chaque replay")
    p.add_argument("--sans-course-entiere", action="store_true", help="ne pas filmer la course entière")
    p.add_argument("--camera-course", default=config().capture.camera_course)
    p.add_argument("--garder-original", action="store_true",
                   help="garder aussi la vidéo originale de la course entière (sinon remplacée par la version compressée vérifiée)")
    p.add_argument("--score-min", type=int)
    p.add_argument("--duree-max-h", type=float, default=config().lot.duree_max_course_h,
                   help="temps maximal pour une course, en heures (défaut 4)")
    p.add_argument("--essai", action="store_true",
                   help="essai court : moments les plus forts seulement, 2 min de course entière")
    p.add_argument("--sans-rattrapage", action="store_true",
                   help="ne pas remettre à jour à la fin les données des autres courses déjà faites")
    p.add_argument("--detache", action="store_true",
                   help="lancer le lot à part, sans fenêtre : il continue même si ce terminal ou la session "
                        "qui le lance se ferme")
    a = p.parse_args(argv)
    a.course_max_min = None
    if a.essai and not a.detache:
        if not a.replay:
            raise SystemExit("--essai demande --replay.")
        a.course_max_min = 2
        a.score_min = a.score_min if a.score_min is not None else 70
    return a


def sans_detache(argv: list[str]) -> list[str]:
    """Les options du lot détaché : `--detache` retiré, même abrégé (`--det`, accepté par argparse),
    sinon le lot lancé se relancerait sans fin."""
    return [x for x in argv if not (len(x) > 3 and "--detache".startswith(x))]


def lancer_detache(options: list[str]) -> int:
    """`--detache` : le lot démarre à part (WMI, console cachée) et survit à ce qui l'a lancé.
    Une session de Claude sur le PC le lance toujours ainsi, jamais comme son propre sous-processus :
    à sa fin, elle le tuerait avec tout ce qu'il a lancé, en pleine capture (lot du 21/12)."""
    from .. import planification
    from ..filet import demarrer_detache
    pid = demarrer_detache(planification.lot_command(options), cwd=planification.code_dir(), console=True)
    if pid is None:
        print("Le lot n'a pas pu démarrer.")
        return 1
    print(f"Lot lancé à part (processus {pid}) : il continue même si cette fenêtre se ferme. "
          f"Suivi : {paths.dossier_lot() / 'journal'} ou python -m iretro.lot --etat")
    return 0


def choisir(a: argparse.Namespace, etat: dict, replays: dict[str, Path]) -> list[str]:
    """Les courses à traiter : celles de --replay (remises à zéro dans l'état), sinon les nouvelles et les ratées."""
    if a.replay:
        return _demandees(a.replay, etat, replays)
    depuis = datetime.strptime(a.depuis, "%Y-%m-%d").timestamp() if a.depuis else batch_state.since(etat, time.time())
    return batch_state.select([(n, r.stat().st_mtime) for n, r in replays.items()], etat, depuis)


def _demandees(noms: list[str], etat: dict, replays: dict[str, Path]) -> list[str]:
    from ..launch_replay import replay_dir, resolve_replay
    cles = {f.name: n for n, f in replays.items()}
    fichiers = [r if r in replays else resolve_replay(r) for r in noms]   # un nom de course ou un fichier
    choisis = [n if n in replays else cles.get(n, n) for n in fichiers]
    manquants = [n for n in choisis if n not in replays]
    if manquants:
        raise SystemExit(f"Introuvable dans {replay_dir()} : {', '.join(manquants)}")
    for n in choisis:            # forcé : une nouvelle chance, même déjà fait ou abandonné
        if n in etat["replays"]:
            etat["replays"][n]["statut"] = batch_state.RETRY
            etat["replays"][n]["essais"] = 0
            etat["replays"][n].pop("duree_min", None)
    return choisis


def simuler(a: argparse.Namespace, etat: dict, choisis: list[str]) -> None:
    """--simulation : ce qui serait fait."""
    from ..launch_replay import replay_dir
    print(f"Dossier des replays : {replay_dir()}")
    print(f"Sorties : {paths.DATA_DIR}")
    print(f"{len(choisis)} replay(s) à traiter :" if choisis else "Aucun replay à traiter.")
    for n in choisis:
        e = etat["replays"].get(n)
        print(f"  {n}" + (f"  (reprise, essai {e.get('essais', 0) + 1})" if e else ""))
    print(f"Espace libre : {paths.espace_libre_go():.0f} Go")
    if a.eteindre:
        print("Le PC s'éteindrait ensuite (5 minutes pour annuler).")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    a = lire_options(argv)
    if a.detache:
        return lancer_detache(sans_detache(argv))

    from ..launch_replay import list_replays
    fichier_etat = paths.dossier_lot() / ("essai.json" if a.essai else "etat.json")
    etat = batch_state.load_state(fichier_etat)
    if a.etat:
        progress.afficher_etat(etat)
        return 0
    morts = recovery.lots_morts(etat)      # lus avant que --replay ne change les statuts
    replays = batch_state.identify(list_replays(), etat, paths.DATA_DIR)
    avant = copy.deepcopy(etat["replays"])     # remis tel quel pour une course arrêtée à la demande
    choisis = choisir(a, etat, replays)
    if a.essai and (gardees := [n for n in choisis if steps.analyse_a_garder(paths.dossier_course(n))]):
        raise SystemExit(f"Essai refusé : il remplacerait l'analyse de {', '.join(gardees)}. Prendre une course "
                         "jamais analysée, ou un dossier de données à part (variable IRETRO_DIR).")
    if a.simulation:
        simuler(a, etat, choisis)
        return 0
    return batch.derouler(batch.Lot(a, fichier_etat, etat, replays, choisis, avant, morts))
