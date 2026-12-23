"""Lot du soir : traite tous les nouveaux replays sans personne devant le PC.

Pour chaque nouveau replay (du plus ancien au plus récent) :
  1. archive    copie du .rpy dans iRacingRetro/replays/ (l'original n'est jamais
                touché), avec courses/<replay>/replay.json (taille, empreinte) ;
  2. retro      la chaîne habituelle, `python -m iretro.retro --reprendre --sans-montage`
                (ouverture, lecture, moments forts) ;
  3. course     la course entière filmée une seule fois avec le plan de caméras de toute
                la course, dans le même passage du simulateur : les
                moments y sont découpés (prise unique, décision du 20/12).
                La vidéo montée des moments n'est plus faite la nuit, mais à la demande
                (décision de Quentin du 20/12) : `python -m iretro.plan_montage
                courses/<course>/moments.json courses/<course>/clips --monter` ;
  4. compression la vidéo de la course entière recompressée en HEVC sur la carte
                graphique, environ 10 fois plus légère (`python -m iretro.compression`) ;
                la copie vérifiée remplace l'originale (--garder-original pour la garder) ;
  5. extraction les données de la course pour l'appli (`python -m iretro.course_data`),
                sans le simulateur ;
  6. analyse    l'analyse de performance (`python -m iretro.perf`) : virages, tour
                théorique, comparaison aux autres. Son échec n'empêche pas la course
                d'être « faite » : elle est refaite au lot suivant ;
  7. telemetrie la télémétrie de ma voiture (.ibt) rattachée à la course et découpée
                par virage (`python -m iretro.telemetrie`) : freinage, vitesse mini,
                remise des gaz, meilleur passage contre pire. Sautée (« ignoree »)
                s'il n'y a pas de .ibt pour cette course ; son échec n'empêche pas
                non plus la course d'être « faite » ;
  8. evenements les événements de ma course (`python -m iretro.events`, events.json), une
                fois par course, après l'extraction, l'analyse et la télémétrie qui les
                précisent. Son échec n'empêche pas la course d'être « faite » : seule cette
                étape est refaite au lot suivant.
Puis, en option, le PC s'éteint (avec 5 minutes pour annuler : `shutdown /a`),
seulement si le lot a eu des replays à traiter.

Quels replays : ceux du dossier des replays d'iRacing modifiés depuis le début du
dernier lot (le premier soir : depuis minuit), plus ceux qui ont échoué les soirs
précédents. Chaque course est lancée dans un processus à part : si elle échoue ou
dépasse le temps limite, iRacing est refermé et le lot passe à la suivante. Une
course ratée est retentée les soirs suivants (3 essais), en reprenant là où elle
s'était arrêtée. Aucune vidéo n'est jamais supprimée.

Si le simulateur est ouvert au lancement (course en cours), le lot attend qu'il
soit fermé (2 h au plus), sans jamais le fermer.

Une étape qui ne donne plus signe de vie (rien au journal, aucun fichier de la course ni du
dossier vidéo d'iRacing modifié depuis `[lot] silence_max_min`) est arrêtée net, la cause au
journal ; la capture est alors retentée une fois. Un lot mort en route (processus tué, PC coupé)
laisse son replay « en cours » : le lot suivant le voit, referme le simulateur s'il lit un replay,
remet écran et son, jette la vidéo et le son partiels et reprend la course.

Tout est noté dans iRacingRetro/lot/ : etat.json (où en est chaque replay, format
`iretro.batch-state`) et journal/<date>.log (ce qui s'est passé). L'état, le verrou et la demande
d'arrêt se lisent par `iretro.batch_state`, l'interface publique du lot : le serveur et la page
Analyses n'importent jamais ce module.

Usage :
  python -m iretro.lot                       traiter les nouveaux replays
  python -m iretro.lot --eteindre            ... puis éteindre le PC
  python -m iretro.lot --simulation          dire ce qui serait fait, sans rien faire
  python -m iretro.lot --replay "nom.rpy"    un replay précis (même déjà fait : reprise)
  python -m iretro.lot --depuis 2026-12-18   les replays depuis cette date
  python -m iretro.lot --etat                où en est chaque replay
  python -m iretro.lot --detache [options]   le lancer à part, sans fenêtre : il survit au terminal
                                             ou à la session qui le lance (toujours ainsi depuis
                                             une session de Claude sur le PC)
  python -m iretro.lot --replay "nom.rpy" --essai
                                             essai court : quelques clips seulement et
                                             2 minutes de course entière, sans toucher à l'état
Le déclenchement chaque soir se règle avec `python -m iretro.planification`.
"""
from __future__ import annotations

import argparse
import copy
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Collection
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":
    # Un déplacement du dossier des données coupé en route (PC éteint) est fini ou annulé d'abord :
    # `common.DATA_DIR`, lu à l'import ci-dessous, désignerait sinon un dossier vide ou incomplet.
    from .data_move import recover
    recover()

from . import batch_state
from .batch_state import Lock as Verrou
from .common import DATA_DIR, REPO_DIR
from .config import config
from .formats import REPLAY_ARCHIVE, is_filmed, needs_compression

# Réglages de la section [lot] de config.toml : relus à l'usage (config().lot), jamais figés ici.
DELAI_EXTINCTION_S = 300
MODULE_EXTRACTION = "iretro.course_data"
MODULE_ANALYSE = "iretro.perf"
MODULE_TELEMETRIE = "iretro.telemetrie"
MODULE_EVENEMENTS = "iretro.events"
CODE_SANS_TELEMETRIE = 2            # code de iretro.telemetrie : aucun .ibt pour la course
CODE_COURSE_RATEE = 3               # code de retro : moments forts faits, course entière ratée

OK, ECHEC, IGNOREE, ABSENT = batch_state.OK, batch_state.FAILED, batch_state.SKIPPED, batch_state.MISSING


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------- dossiers ----------
def dossier_lot() -> Path:
    d = DATA_DIR / "lot"
    d.mkdir(parents=True, exist_ok=True)
    return d


def dossier_course(nom: str) -> Path:
    return DATA_DIR / "courses" / Path(nom).stem


def dossier_archives() -> Path:
    return DATA_DIR / "replays"


# ---------- arrêt demandé (bouton Arrêter de la page Analyses) ----------
CODE_ARRETE = -2                  # code d'une étape interrompue à la demande
DELAI_ARRET_PROPRE_S = 120        # temps laissé à l'étape pour refermer iRacing et tout remettre


class SansEcran(Exception):
    """L'écran virtuel n'apparaît pas : aucune course ne peut être filmée, et aucune n'y est pour rien."""


class Arrete(Exception):
    """Quentin a demandé l'arrêt de l'analyse : la course est remise comme avant, le lot s'arrête."""


def fichier_arret() -> Path:
    """Posé par la page Analyses (iretro.analyses_actions.stop), lu par le lot entre deux secondes."""
    return batch_state.stop_file(dossier_lot())


def arret_demande() -> bool:
    return fichier_arret().exists()


# ---------- état (fonctions pures, testées sans Windows) ----------
# Lecture et écriture de etat.json, choix des courses, verrou : iretro.batch_state.
def noter_avancement(e: dict, courante: str | None = None, finie: str | None = None, sauver=None, maintenant=None) -> None:
    """Avancement du replay en cours, lu par la page Analyses (docs/format-lot-etat.md) :
    e["progress"] = {"current": étape en cours ou None, "current_since": heure de début,
    "finished": {étape: heure de fin}}. Sauvé tout de suite : l'état reste lisible pendant le lot."""
    p = e.setdefault("progress", {"current": None, "current_since": None, "finished": {}})
    ts = (maintenant or datetime.now()).isoformat(timespec="seconds")
    if finie:
        p["finished"][finie] = ts
    if courante != p.get("current") or finie:
        p["current"], p["current_since"] = courante, (ts if courante else None)
    if sauver:
        sauver()


def statut_final(etapes: dict) -> str:
    """fait : tout ce qui demande le simulateur est fait (l'extraction peut attendre son module)."""
    if all(etapes.get(k) in (OK, IGNOREE) for k in ("archive", "retro", "course")) \
            and etapes.get("compression", IGNOREE) in (OK, IGNOREE) \
            and etapes.get("extraction") in (OK, ABSENT, IGNOREE):
        return "fait"
    return "echec"


def etapes_apres_retro(code: int, course_demandee: bool) -> dict:
    """Code de sortie de retro -> état des étapes retro et course."""
    if code == 0:
        return {"retro": OK, "course": OK if course_demandee else IGNOREE}
    if code == CODE_COURSE_RATEE:
        return {"retro": OK, "course": ECHEC}
    return {"retro": ECHEC, "course": ECHEC if course_demandee else IGNOREE}


def commande_retro(nom: str, course_entiere: bool, camera: str, score_min: int | None,
                   course_max_min: float | None = None, fichier: str | None = None) -> list[str]:
    """`nom` : le nom de la course ; `fichier` : celui du replay, s'il diffère (nom réutilisé par iRacing)."""
    # Vidéo montée des moments : à la demande, plus la nuit (décision de Quentin du 20/12)
    cmd = [sys.executable, "-m", "iretro.retro", nom, "--reprendre", "--sans-montage"]
    if fichier and fichier != nom:
        cmd[3:4] = [fichier, "--course", Path(nom).stem]
    if not course_entiere:
        cmd += ["--sans-capture"]
    else:
        cmd += ["--camera-course", camera]
        if course_max_min:
            cmd += ["--course-max-min", str(course_max_min)]
    if score_min is not None:
        cmd += ["--score-min", str(score_min)]
    return cmd


def extraction_a_jour(dossier: Path) -> bool:
    """course.json plus récent que tout ce dont il est tiré (règle du module d'extraction)."""
    from .course_data import is_up_to_date
    return bool(is_up_to_date(dossier))


def course_filmee(dossier: Path) -> bool:
    """La course entière est bien filmée : manifeste complet, vidéos présentes."""
    return is_filmed(dossier)


def a_compresser(dossier: Path) -> bool:
    """La course entière existe et un de ses segments n'est pas encore compressé."""
    return needs_compression(dossier)


# ---------- archivage ----------
def archiver(source: Path, archives: Path, course: Path) -> dict:
    """Copie le replay dans les archives (jamais de déplacement ni d'écrasement)
    et écrit replay.json dans le dossier de la course."""
    archives.mkdir(parents=True, exist_ok=True)
    course.mkdir(parents=True, exist_ok=True)
    sha = batch_state.fingerprint(source)
    cible = archives / source.name
    if cible.exists() and batch_state.fingerprint(cible) != sha:
        # même nom, contenu différent : on garde les deux
        cible = archives / batch_state.dated_name(source.name, source.stat().st_mtime)
    if not cible.exists():
        tmp = cible.with_suffix(".rpy.part")
        shutil.copy2(source, tmp)
        if batch_state.fingerprint(tmp) != sha:
            tmp.unlink()
            raise OSError(f"copie de {source.name} corrompue")
        tmp.replace(cible)
    info = {"replay": source.name,
            "replay_archive": cible.relative_to(archives.parent).as_posix(),
            "origine": str(source), "taille": source.stat().st_size, "sha256": sha,
            "archive_le": datetime.now().isoformat(timespec="seconds")}
    ancien = REPLAY_ARCHIVE.read(course)
    if not ancien or ancien.get("sha256") != sha or ancien.get("replay_archive") != info["replay_archive"]:
        REPLAY_ARCHIVE.write(course, info)
    return info


# ---------- exécution ----------
NEW_GROUP = 0x00000200       # CREATE_NEW_PROCESS_GROUP : l'étape reçoit CTRL+BREAK sans le lot
NO_WINDOW = 0x08000000       # CREATE_NO_WINDOW : console cachée, aucune fenêtre sur l'écran de Quentin


def sans_fenetre() -> int:
    """Drapeaux d'une commande courte (taskkill, shutdown) : jamais de fenêtre."""
    return NO_WINDOW if sys.platform == "win32" else 0


def a_une_console() -> bool:
    """Le lot est-il rattaché à une console (terminal, ou console cachée de la tâche du soir et du
    bouton Analyser) ? Hors Windows, la question ne se pose pas."""
    if sys.platform != "win32":
        return True
    import ctypes
    liste = (ctypes.c_uint32 * 1)()
    return ctypes.windll.kernel32.GetConsoleProcessList(liste, 1) > 0


def drapeaux_etape(windows: bool, console: bool) -> int:
    """Drapeaux de lancement d'une étape. Avec une console, l'étape la partage (visible ou cachée,
    elle n'ouvre rien) et reçoit CTRL+BREAK par son groupe. Sans console (lot lancé par pythonw,
    ou par une session sans terminal), Windows ouvrirait une nouvelle fenêtre pour chaque étape :
    elle reçoit une console cachée à elle (CREATE_NO_WINDOW), que `ctrl_break` rejoint le temps
    de l'arrêt propre."""
    if not windows:
        return 0
    return NEW_GROUP if console else NEW_GROUP | NO_WINDOW


def ctrl_break(p: subprocess.Popen) -> None:
    """Envoie CTRL+BREAK au groupe de l'étape. Si le lot n'a pas de console, il rejoint un instant
    la console cachée de l'étape pour le faire (Windows ne l'envoie qu'aux processus de la même
    console), sans se l'envoyer à lui-même. OSError si c'est impossible."""
    if sys.platform != "win32":
        p.send_signal(signal.SIGINT)
        return
    if a_une_console():
        p.send_signal(signal.CTRL_BREAK_EVENT)
        return
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    if not k.AttachConsole(p.pid):
        raise OSError(ctypes.get_last_error(), "console de l'étape inaccessible")
    try:
        k.SetConsoleCtrlHandler(None, True)
        if not k.GenerateConsoleCtrlEvent(signal.CTRL_BREAK_EVENT, p.pid):
            raise OSError(ctypes.get_last_error(), "CTRL+BREAK refusé")
    finally:
        k.FreeConsole()
        k.SetConsoleCtrlHandler(None, False)


CODE_FIGEE = -3                   # code d'une étape arrêtée net parce qu'elle ne donnait plus signe de vie
VERIF_SILENCE_S = 30.0            # le chien de garde regarde les fichiers surveillés à ce rythme


IGNORES_PAR_LE_CHIEN = (".wav",)  # le son s'enregistre tout seul, même si la capture est bloquée


def signe_de_vie(chemins: Collection[Path]) -> tuple[int, int, float]:
    """(nombre, taille totale, dernière modification) des fichiers sous ces dossiers (sous-dossiers
    compris), hors .wav : elle change dès qu'un fichier apparaît, grossit ou est réécrit. La taille
    compte aussi : sous Windows, la date d'un fichier encore ouvert en écriture peut tarder."""
    n, taille, modif = 0, 0, 0.0
    for racine in chemins:
        for dossier, _, fichiers in os.walk(racine):
            for f in fichiers:
                if f.lower().endswith(IGNORES_PAR_LE_CHIEN):
                    continue
                try:
                    st = os.stat(os.path.join(dossier, f))
                except OSError:
                    continue
                n, taille, modif = n + 1, taille + st.st_size, max(modif, st.st_mtime)
    return n, taille, modif


def silence_s(maintenant: float, derniere_ligne: float, dernier_changement: float) -> float:
    """Depuis combien de secondes l'étape ne donne plus signe de vie : ni ligne écrite au journal,
    ni changement des fichiers surveillés (`signe_de_vie` : la compression fait grossir sa vidéo,
    iRacing la sienne)."""
    return maintenant - max(derniere_ligne, dernier_changement)


def lancer(cmd: list[str], delai_s: float, surveiller: Collection[Path] = (), silence_max_s: float | None = None) -> int:
    """Lance une commande et recopie sa sortie (écran et journal, via sys.stdout).
    Renvoie son code de sortie (-1 si arrêtée pour dépassement du temps).
    Chien de garde (étapes longues, qui donnent `surveiller`) : si l'étape n'écrit plus rien au
    journal et ne modifie plus aucun fichier sous `surveiller` pendant `silence_max_s` (défaut :
    `[lot] silence_max_min`), elle est figée : arrêtée net, code CODE_FIGEE, la cause au journal.
    Les étapes courtes (extraction, analyse) n'ont que leur temps limite."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    flags = drapeaux_etape(sys.platform == "win32", a_une_console())
    if not surveiller:
        silence_max_s = None
    elif silence_max_s is None:
        silence_max_s = config().lot.silence_max_min * 60
    p = subprocess.Popen(cmd, cwd=REPO_DIR, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", creationflags=flags)
    vie = {"t": time.time(), "ligne": "", "fichiers": signe_de_vie(surveiller), "t_fichiers": time.time()}

    def recopier():
        for ligne in p.stdout:
            vie["t"], vie["ligne"] = time.time(), ligne.strip() or vie["ligne"]
            try:
                sys.stdout.write("    " + ligne)
                sys.stdout.flush()
            except (OSError, ValueError):
                pass      # continuer à lire quoi qu'il arrive : un tuyau plein bloquerait l'étape

    t = threading.Thread(target=recopier, daemon=True)
    t.start()
    fin = time.monotonic() + delai_s
    prochaine_verif = time.monotonic() + VERIF_SILENCE_S
    while True:
        try:
            code = p.wait(timeout=1)
            break
        except subprocess.TimeoutExpired:
            pass
        if arret_demande():
            interrompre(p)
            code = CODE_ARRETE
            break
        if time.monotonic() >= fin:
            log(f"Temps limite dépassé ({delai_s / 3600:.1f} h) : arrêt de la course.")
            tuer(p)
            code = -1
            break
        if time.monotonic() >= prochaine_verif:
            prochaine_verif = time.monotonic() + VERIF_SILENCE_S
            batch_state.touch_lock(dossier_lot())     # le lot vit (verrou jamais pris pour abandonné)
            signe = signe_de_vie(surveiller)
            if signe != vie["fichiers"]:
                vie["fichiers"], vie["t_fichiers"] = signe, time.time()
            muet = silence_s(time.time(), vie["t"], vie["t_fichiers"])
            if silence_max_s and muet >= silence_max_s:
                log(f"Étape figée : rien écrit au journal ni aucun fichier modifié depuis {muet / 60:.0f} min "
                    f"(dernière ligne : « {vie['ligne'][:160]} »). Arrêt net.")
                tuer(p)
                code = CODE_FIGEE
                break
    t.join(timeout=10)
    return code


def tuer(p: subprocess.Popen) -> None:
    """Arrêt net d'une étape et de ce qu'elle a lancé (les gardiens d'iretro.filet remettent le son)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=sans_fenetre())
    else:
        p.kill()
    p.wait()


def interrompre(p: subprocess.Popen, delai_s: float | None = None) -> None:
    """Arrêt propre d'une étape : CTRL+BREAK à son groupe de processus (KeyboardInterrupt dans la
    chaîne, voir common.arret_propre : iRacing refermé, son et écran remis), arrêt net au-delà du délai."""
    log("Arrêt demandé : l'étape en cours se termine proprement…")
    delai_s = DELAI_ARRET_PROPRE_S if delai_s is None else delai_s
    try:
        ctrl_break(p)
    except OSError as err:           # console injoignable : on ne peut pas le prévenir
        log(f"Arrêt propre impossible ({err}) : arrêt net.")
        tuer(p)
        return
    try:
        p.wait(timeout=delai_s)
    except subprocess.TimeoutExpired:
        log(f"L'étape ne s'est pas arrêtée en {delai_s:.0f} s : arrêt net.")
        tuer(p)


def sim_ouvert() -> bool:
    from .fermeture import sim_ouvert as ouvert
    return ouvert()


def attendre_sim_ferme(max_s: float) -> bool:
    if not sim_ouvert():
        return True
    log("Le simulateur est ouvert (course en cours ?) : le lot attend qu'il soit fermé.")
    fin = time.time() + max_s
    while time.time() < fin:
        for _ in range(60):              # 5 min, en restant à l'écoute du bouton Arrêter
            if arret_demande():
                return False
            time.sleep(5)
        batch_state.touch_lock(dossier_lot())
        if not sim_ouvert():
            log("Simulateur fermé, on commence dans 1 minute.")
            time.sleep(60)
            return True
    return False


def espace_libre_go() -> float:
    return shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent).free / 1e9


def extraire(nom: str) -> str:
    d = dossier_course(nom)
    if not (d / "trace.jsonl.gz").exists():
        return ECHEC
    if extraction_a_jour(d):
        return OK
    log(f"Extraction des données de {nom}…")
    code = lancer([sys.executable, "-m", MODULE_EXTRACTION, str(d)], 1800)
    return OK if code == 0 else ECHEC


def analyse_a_jour(dossier: Path) -> bool:
    from .perf import a_jour
    return a_jour(dossier)


def analyser(nom: str) -> str:
    """Analyse de performance, une fois les données extraites."""
    d = dossier_course(nom)
    if not (d / "course.json").exists():
        return ECHEC
    if analyse_a_jour(d):
        return OK
    log(f"Analyse de performance de {nom}…")
    code = lancer([sys.executable, "-m", MODULE_ANALYSE, str(d)], 900)
    return OK if code == 0 else ECHEC


def telemetrie_a_jour(dossier: Path) -> bool:
    from .telemetrie import a_jour
    return a_jour(dossier)


def telemetrie(nom: str) -> str:
    """Télémétrie de ma voiture découpée par virage, une fois les données extraites."""
    d = dossier_course(nom)
    if not (d / "course.json").exists():
        return ECHEC
    if telemetrie_a_jour(d):
        return OK
    log(f"Télémétrie de {nom}…")
    code = lancer([sys.executable, "-m", MODULE_TELEMETRIE, str(d)], 900)
    return OK if code == 0 else (IGNOREE if code == CODE_SANS_TELEMETRIE else ECHEC)


def evenements_a_jour(dossier: Path) -> bool:
    from .events import is_up_to_date
    return is_up_to_date(dossier)


def evenements(nom: str) -> str:
    """Événements de ma course (events.json), une fois l'extraction, l'analyse et la télémétrie faites."""
    d = dossier_course(nom)
    if not (d / "course.json").exists():
        return ECHEC
    if evenements_a_jour(d):
        return OK
    log(f"Événements de {nom}…")
    code = lancer([sys.executable, "-m", MODULE_EVENEMENTS, str(d)], 900)
    return OK if code == 0 else ECHEC


# ---------- reprise après une capture tuée en route ou un lot mort ----------
def debut_etape(e: dict) -> float | None:
    """Début (time.time) de l'étape en cours notée dans l'avancement du replay, None si inconnu."""
    since = (e.get("progress") or {}).get("current_since")
    try:
        return datetime.fromisoformat(since).timestamp() if since else None
    except (TypeError, ValueError):
        return None


def lots_morts(etat: dict) -> list[tuple[str, str | None, float | None]]:
    """Replays laissés « en cours » par un lot dont le processus a disparu (tué avec la session qui
    l'avait lancé, PC coupé) : (nom, étape en cours, début de l'étape). À lire avant toute
    modification de l'état, et à traiter seulement une fois le verrou pris (aucun lot vivant)."""
    return [(n, (e.get("progress") or {}).get("current"), debut_etape(e))
            for n, e in etat["replays"].items() if e.get("statut") == batch_state.RUNNING]


def jeter_capture_partielle(nom: str, depuis: float | None, raison: str) -> None:
    """Ce que la capture tuée a laissé, créé entre `depuis` et la fin au plus tard de son étape
    (temps limite d'une course) : la vidéo qu'iRacing a commencé à écrire (elle n'a pu ni l'arrêter
    ni la ranger), une vidéo de la course entière déjà rangée mais sans manifeste, le son partiel.
    Supprimés comme pour l'arrêt à la demande : la reprise refilme. Rien de ce qui est daté
    avant ou après (vidéo filmée plus tard par Quentin) n'est touché."""
    from .common import IRACING_VIDEOS
    from .formats import FULL_RACE
    from .iracing.videos import created, discard_interrupted_capture, new_files, snapshot, snapshot_at
    d = dossier_course(nom)
    if depuis is None or course_filmee(d):
        return
    jusqu_a = depuis + config().lot.duree_max_course_h * 3600 * 2 + 3600   # deux essais, et la marge
    avant = snapshot_at(IRACING_VIDEOS, depuis, jusqu_a)
    try:
        listees = {Path(sg.get("fichier", "")).name for sg in (FULL_RACE.read(d) or {}).get("segments", [])}
    except Exception:  # noqa: BLE001  (manifeste illisible : rien n'y est listé)
        listees = set()
    partiels = [f for f in [d / "course_entiere.wav"] if f.exists()]
    for f in snapshot(d):                     # rangée dans le dossier de la course, jamais datée
        try:
            if f.name.startswith("course_entiere") and f.name not in listees and depuis <= created(f) <= jusqu_a:
                partiels.append(f)
        except OSError:
            pass
    if new_files(IRACING_VIDEOS, avant) or partiels:
        discard_interrupted_capture(IRACING_VIDEOS, avant, partiels, say=log, reason=raison)


def lacher_son() -> None:
    """Simulateur encore ouvert, juste avant de le fermer : rendu à la sortie audio par défaut."""
    try:
        from .son_capture import lacher
        lacher(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Son d'iRacing non rendu avant fermeture : {err} (le gardien le remettra).")


def remettre_son_et_appli() -> None:
    """Ce que la chaîne remet en se terminant et que le lot ne remet pas déjà : sortie audio
    d'iRacing (sinon le gardien la remet à son prochain lancement) et place de l'appli iRacing."""
    try:
        from .son_capture import restaurer as restaurer_son
        restaurer_son(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Son d'iRacing non remis : {err} (le gardien le remettra).")
    try:
        from .fenetres_ui import remettre_appli_plus_tard
        remettre_appli_plus_tard(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Place de l'appli iRacing non remise : {err}")
    reparer_filets()


def reparer_filets() -> None:
    """Entrées RunOnce (son, appli iRacing, écran virtuel) d'une chaîne tuée net : reposées ou retirées si leur
    script a disparu, pour que Windows ne lance rien d'absent à l'ouverture de session."""
    import importlib
    for module in ("son_capture", "fenetres_ui", "ecran_capture"):
        try:
            importlib.import_module(f".{module}", __package__).reparer_filet(say=log)
        except Exception as err:  # noqa: BLE001
            log(f"Remise à l'ouverture de session non vérifiée ({module}) : {err}")


def remettre_apres_capture_tuee(nom: str, depuis: float) -> None:
    """Après une capture arrêtée net par le lot (figée ou temps dépassé), iRacing déjà refermé."""
    remettre_son_et_appli()
    jeter_capture_partielle(nom, depuis, "Capture arrêtée net")


def replay_hors_ligne(ir) -> bool:
    """Le simulateur lit un replay enregistré (ouvert hors ligne, comme le fait la chaîne), pas une
    session en direct, même regardée en replay."""
    try:
        mode = str(((ir["WeekendInfo"] or {}).get("SimMode")) or "").lower()
        return bool(ir["IsReplayPlaying"]) and mode == "replay" and not ir["IsOnTrack"]
    except Exception:  # noqa: BLE001  (connexion perdue : on ne sait pas)
        return False


def fermer_sim_orphelin() -> None:
    """iRacing resté ouvert par un lot mort. Le simulateur est refermé seulement s'il lit un replay
    hors ligne (jamais une session en direct). L'appli iRacing l'est seulement si la chaîne l'a
    ouverte et déplacée (`fenetres_ui.appli_deplacee`) : sinon, elle a pu l'être par Quentin.
    Sans réponse du SDK, on ne sait pas : tout reste ouvert (le lot attend alors que le simulateur
    soit fermé, comme pour une course)."""
    from .fenetres_ui import appli_deplacee
    from .fermeture import SIM_EXE, UI_EXE, fermer_iracing, processus, sim_ouvert
    garder = set() if appli_deplacee() else {UI_EXE}
    if sim_ouvert():
        from .common import connect
        ir = connect(timeout_s=10)
        if ir is None or not replay_hors_ligne(ir):
            log("iRacing est ouvert sans lire de replay hors ligne : laissé ouvert.")
            return
        lacher_son()
        fermer_iracing(garder, ir, say=log)
    elif not garder and UI_EXE.lower() in processus():
        fermer_iracing({SIM_EXE}, None, say=log)        # l'appli seule, ouverte par le lot mort


def reprendre_apres_lot_mort(etat: dict, morts: list[tuple[str, str | None, float | None]], sauver=None) -> None:
    """Remise en ordre de ce qu'un lot mort a laissé : simulateur ouvert sur un replay, réglages
    d'écran et son d'iRacing changés, vidéo et son partiels de la capture, replay resté « en cours »
    (il compte comme un essai raté et sera repris)."""
    if not morts:
        return
    for nom, etape, _ in morts:
        log(f"Le lot précédent s'est arrêté net pendant « {etape or 'une étape'} » de {nom} "
            "(processus disparu, rien de remis) : remise en ordre.")
    if any(etape == "capture" for _, etape, _ in morts):
        fermer_sim_orphelin()
        try:
            from .ecran_capture import restaurer
            restaurer(say=log)
        except Exception as err:  # noqa: BLE001
            log(f"Réglages d'écran d'iRacing non restaurés : {err}")
        remettre_son_et_appli()
    for nom, etape, debut in morts:
        if etape == "capture":
            jeter_capture_partielle(nom, debut, "Capture d'un lot arrêté net")
        e = etat["replays"].get(nom)
        if e is None:
            continue
        e["statut"] = batch_state.RETRY if e.get("essais", 0) < batch_state.max_tries() else batch_state.ABANDONED
        e["erreur"] = f"lot arrêté net pendant « {etape or 'une étape'} »"
        noter_avancement(e)
    if sauver:
        sauver()


def traiter(nom: str, source: Path, etat: dict, a, sauver=None) -> dict:
    from .fermeture import fermer_iracing
    e = etat["replays"].setdefault(nom, {"essais": 0, "etapes": {}})
    e["essais"] = e.get("essais", 0) + 1
    e["dernier_essai"] = datetime.now().isoformat(timespec="seconds")
    e["statut"] = "en_cours"
    et = e.setdefault("etapes", {})
    t0 = time.time()
    deja_min = e.get("duree_min") if e.get("essais", 0) > 1 and isinstance(e.get("duree_min"), (int, float)) else 0
    e["progress"] = {"current": None, "current_since": None, "finished": {}}
    def note(courante=None, finie=None):
        noter_avancement(e, courante, finie, sauver)
        if arret_demande():   # arrêt demandé : aucune étape de plus, et l'étape interrompue ne compte pas
            raise Arrete()

    note("archive")
    try:
        archiver(source, dossier_archives(), dossier_course(nom))
        et["archive"] = OK
    except OSError as err:
        et["archive"] = ECHEC
        e["erreur"] = f"archivage : {err}"
        log(f"Archivage impossible : {err}")
    note(finie="archive")

    avant = a.avant_lot
    essai = bool(getattr(a, "course_max_min", None))
    if et.get("course") == OK and not essai and not course_filmee(dossier_course(nom)):
        # État « fait » mais vidéo absente, illisible ou coupée (simulateur perdu en cours de
        # capture, essai du 20/12) : la course est à refilmer, pas à compresser.
        et["course"] = ECHEC
    if et.get("retro") == OK and et.get("course") in (OK, IGNOREE) and (dossier_course(nom) / "moments.json").exists():
        log("Moments forts et course entière déjà faits.")
    else:
        note("capture")
        from .common import IRACING_VIDEOS
        from .ecran_capture import CODE_SANS_ECRAN
        for essai_capture in (1, 2):
            debut_capture = time.time()
            code = lancer(commande_retro(nom, not a.sans_course_entiere, a.camera_course, a.score_min,
                                         getattr(a, "course_max_min", None), source.name),
                          a.duree_max_h * 3600, surveiller=[dossier_course(nom), IRACING_VIDEOS])
            tuee = code in (-1, CODE_FIGEE)      # arrêtée net : rien de ce que la chaîne remet en finissant
            if tuee:
                lacher_son()                     # simulateur rendu à la sortie par défaut avant sa fermeture
            # filet de sécurité si la chaîne a planté sans refermer iRacing
            fermer_iracing(avant, None, say=log)
            try:                     # et sans remettre les réglages d'écran d'iRacing (écran virtuel)
                from .ecran_capture import restaurer
                restaurer(say=log)
            except ImportError:
                pass
            except Exception as err:  # noqa: BLE001
                log(f"Réglages d'écran d'iRacing non restaurés : {err}")
            if tuee:
                remettre_apres_capture_tuee(nom, debut_capture)
            if code != CODE_FIGEE or essai_capture == 2:
                break
            log("Nouvel essai de la capture (la reprise garde ce qui est déjà fait).")
        if code == CODE_SANS_ECRAN:
            raise SansEcran()
        et.update(etapes_apres_retro(code, not a.sans_course_entiere))
        if code == CODE_FIGEE:
            e["erreur"] = "chaîne retro figée (aucun signe de vie), deux fois"
        elif code not in (0, CODE_COURSE_RATEE):
            e["erreur"] = f"chaîne retro : code {code}"
        note(finie="capture")

    d = dossier_course(nom)
    if et.get("course") == OK and a_compresser(d):
        note("compression")
        log("Compression de la course entière…")
        cmd = [sys.executable, "-m", "iretro.compression", str(d)] + (["--garder-original"] if getattr(a, "garder_original", False) else [])
        et["compression"] = OK if lancer(cmd, 3 * 3600, surveiller=[d]) == 0 else ECHEC   # la vidéo compressée grossit
    elif et.get("course") == OK:
        et["compression"] = OK
    else:
        et["compression"] = IGNOREE if et.get("course") == IGNOREE else ECHEC
    note(finie="compression")

    note("extraction")
    et["extraction"] = extraire(nom) if et.get("retro") == OK else ECHEC
    note(finie="extraction")
    if et["extraction"] == OK:
        note("analyse")
        et["analyse"] = analyser(nom)
        note("telemetrie", finie="analyse")
        et["telemetrie"] = telemetrie(nom)
        # quelques secondes, comptées dans la dernière étape de la barre d'avancement de la page Analyses
        et["evenements"] = evenements(nom)
        note(finie="telemetrie")
    note()
    e["statut"] = statut_final(et)
    if e["statut"] == "fait":
        e.pop("erreur", None)
    elif e["essais"] >= batch_state.max_tries():
        e["statut"] = "abandonne"
    # durée totale de la course : les essais précédents comptent aussi, pas seulement la reprise
    e["duree_min"] = round(deja_min + (time.time() - t0) / 60, 1)
    return e


def garder_en_attente(etat: dict, noms: list[str]) -> None:
    """Courses que ce lot ne traitera pas : une entrée à elles, pour rester à analyser."""
    for nom in noms:
        etat["replays"].setdefault(nom, {"essais": 0, "etapes": {}})
        log(f"  {nom} reprendra à la prochaine analyse.")


def rattraper_extractions(etat: dict, deja_vues: Collection[str] = ()) -> None:
    """Courses terminées dont les données ne sont plus à jour (extraction, analyse, télémétrie, événements).
    `deja_vues` : celles que ce lot vient de traiter, déjà à jour (sinon « Pas de télémétrie » deux fois)."""
    for nom, e in etat["replays"].items():
        if nom in deja_vues:
            continue
        if arret_demande():
            return
        avant = copy.deepcopy(e)
        rattraper_une(nom, e)
        if arret_demande():           # étape interrompue : ni échec noté, ni rien de changé
            etat["replays"][nom] = avant
            return


def rattraper_une(nom: str, e: dict) -> None:
    """Les données d'une course terminée remises à jour (extraction, analyse, télémétrie, événements)."""
    if e.get("etapes", {}).get("retro") == OK and not extraction_a_jour(dossier_course(nom)):
        e["etapes"]["extraction"] = extraire(nom)
    if e.get("etapes", {}).get("extraction") == OK and not analyse_a_jour(dossier_course(nom)):
        e["etapes"]["analyse"] = analyser(nom)
    # « ignoree » (pas de .ibt) est retenté aussi : le dossier des .ibt a pu être corrigé ou
    # complété depuis ; c'est rapide, le rattachement ne lit d'abord que les en-têtes
    if e.get("etapes", {}).get("extraction") == OK and not telemetrie_a_jour(dossier_course(nom)):
        e["etapes"]["telemetrie"] = telemetrie(nom)
    # en dernier : ils lisent l'analyse et la télémétrie ; seul un events.json périmé est refait
    if e.get("etapes", {}).get("extraction") == OK and not evenements_a_jour(dossier_course(nom)):
        e["etapes"]["evenements"] = evenements(nom)


def duree_min(debut: datetime, fin: datetime) -> float:
    """Durée d'un lot en minutes (`.seconds` oublierait les jours : un lot de 25 h en ferait 1)."""
    return (fin - debut).total_seconds() / 60


def eteindre(simulation: bool = False) -> None:
    msg = "Lot du soir iRacing terminé : extinction dans 5 minutes. Pour annuler : shutdown /a"
    log(msg)
    if not simulation and sys.platform == "win32":
        subprocess.run(["shutdown", "/s", "/t", str(DELAI_EXTINCTION_S), "/c", msg], creationflags=sans_fenetre())


# Verrou du lot (un seul lot à la fois) : iretro.batch_state (Verrou = batch_state.Lock).


class Double:
    """Écrit à la fois dans le journal et à l'écran.
    Le journal passe d'abord, et l'écran ne peut pas l'arrêter : un caractère qu'il refuse ou une
    console fermée coupait le journal pendant toute la capture (23/12)."""

    def __init__(self, journal, ecran):
        self.journal, self.ecran = journal, ecran

    def write(self, s):
        self.journal.write(s)
        try:
            self.ecran.write(s)
        except (OSError, ValueError):     # UnicodeEncodeError est une ValueError
            pass

    def flush(self):
        self.journal.flush()
        try:
            self.ecran.flush()
        except (OSError, ValueError):
            pass


def afficher_etat(etat: dict) -> None:
    print(f"Dernier lot : {etat.get('dernier_lot') or 'jamais'}")
    for nom, e in sorted(etat["replays"].items(), key=lambda kv: kv[1].get("dernier_essai", "")):
        et = ", ".join(f"{k} {v}" for k, v in e.get("etapes", {}).items())
        print(f"  {e.get('statut', '?'):10} {nom}  ({e.get('essais', 0)} essai(s) ; {et})"
              + (f"  -> {e['erreur']}" if e.get("erreur") else ""))


def sans_detache(argv: list[str]) -> list[str]:
    """Les options du lot détaché : `--detache` retiré, même abrégé (`--det`, accepté par argparse),
    sinon le lot lancé se relancerait sans fin."""
    return [x for x in argv if not (len(x) > 3 and "--detache".startswith(x))]


def lancer_detache(options: list[str]) -> int:
    """`--detache` : le lot démarre à part (WMI, console cachée) et survit à ce qui l'a lancé.
    Une session de Claude sur le PC le lance toujours ainsi, jamais comme son propre sous-processus :
    à sa fin, elle le tuerait avec tout ce qu'il a lancé, en pleine capture (lot du 21/12)."""
    from . import planification
    from .filet import demarrer_detache
    pid = demarrer_detache(planification.lot_command(options), cwd=planification.code_dir(), console=True)
    if pid is None:
        print("Le lot n'a pas pu démarrer.")
        return 1
    print(f"Lot lancé à part (processus {pid}) : il continue même si cette fenêtre se ferme. "
          f"Suivi : {dossier_lot() / 'journal'} ou python -m iretro.lot --etat")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
    p.add_argument("--detache", action="store_true",
                   help="lancer le lot à part, sans fenêtre : il continue même si ce terminal ou la session "
                        "qui le lance se ferme")
    a = p.parse_args(argv)
    if a.detache:
        return lancer_detache(sans_detache(sys.argv[1:] if argv is None else argv))
    a.course_max_min = None
    if a.essai:
        if not a.replay:
            raise SystemExit("--essai demande --replay.")
        a.course_max_min = 2
        a.score_min = a.score_min if a.score_min is not None else 70

    from .launch_replay import list_replays, replay_dir
    fichier_etat = dossier_lot() / ("essai.json" if a.essai else "etat.json")
    etat = batch_state.load_state(fichier_etat)
    if a.etat:
        return afficher_etat(etat)
    morts = lots_morts(etat)      # lus avant que --replay ne change les statuts

    replays = batch_state.identify(list_replays(), etat, DATA_DIR)    # nom de course -> fichier du replay
    avant_lot = copy.deepcopy(etat["replays"])     # remis tel quel pour une course arrêtée à la demande
    if a.replay:
        from .launch_replay import resolve_replay
        cles = {f.name: n for n, f in replays.items()}
        fichiers = [r if r in replays else resolve_replay(r) for r in a.replay]   # un nom de course ou un fichier
        choisis = [n if n in replays else cles.get(n, n) for n in fichiers]
        manquants = [n for n in choisis if n not in replays]
        if manquants:
            raise SystemExit(f"Introuvable dans {replay_dir()} : {', '.join(manquants)}")
        for n in choisis:            # forcé : une nouvelle chance, même déjà fait ou abandonné
            if n in etat["replays"]:
                etat["replays"][n]["statut"] = "echec"
                etat["replays"][n]["essais"] = 0
                etat["replays"][n].pop("duree_min", None)
    else:
        if a.depuis:
            depuis = datetime.strptime(a.depuis, "%Y-%m-%d").timestamp()
        else:
            depuis = batch_state.since(etat, time.time())
        choisis = batch_state.select([(n, r.stat().st_mtime) for n, r in replays.items()], etat, depuis)

    if a.simulation:
        print(f"Dossier des replays : {replay_dir()}")
        print(f"Sorties : {DATA_DIR}")
        print(f"{len(choisis)} replay(s) à traiter :" if choisis else "Aucun replay à traiter.")
        for n in choisis:
            e = etat["replays"].get(n)
            print(f"  {n}" + (f"  (reprise, essai {e.get('essais', 0) + 1})" if e else ""))
        print(f"Espace libre : {espace_libre_go():.0f} Go")
        if a.eteindre:
            print("Le PC s'éteindrait ensuite (5 minutes pour annuler).")
        return

    debut = datetime.now()
    jdir = dossier_lot() / "journal"
    jdir.mkdir(parents=True, exist_ok=True)
    with Verrou(dossier_lot() / "lot.verrou", choisis), \
            (jdir / f"{debut:%Y-%m-%d_%H%M}.log").open("a", encoding="utf-8") as journal:
        ecran = sys.stdout
        sys.stdout = Double(journal, ecran)
        fichier_arret().unlink(missing_ok=True)   # reste d'un arrêt d'avant : il ne vise pas ce lot
        arret = False
        traitees: set[str] = set()
        try:
            log(f"Lot du soir : {len(choisis)} replay(s) à traiter.")
            # Verrou pris : aucun autre lot ne vit, un replay « en cours » est celui d'un lot mort.
            reprendre_apres_lot_mort(etat, morts, sauver=lambda: batch_state.save_state(fichier_etat, etat))
            if sys.platform == "win32":
                reparer_filets()
            if choisis and not attendre_sim_ferme(config().lot.attente_sim_max_h * 3600):
                log("Analyse arrêtée à la demande." if arret_demande() else
                    "Le simulateur est resté ouvert : lot reporté, PC laissé allumé.")
                return 2
            from .fermeture import instantane
            from .common import lower_priority
            lower_priority()
            a.avant_lot = instantane()   # ce qui était ouvert avant le lot n'est jamais fermé
            for i, nom in enumerate(choisis, 1):
                espace_min = config().lot.espace_min_go
                if espace_libre_go() < espace_min:
                    log(f"Moins de {espace_min} Go libres : lot arrêté, rien n'est supprimé.")
                    # La date du lot va avancer : sans entrée à elles, ces courses ne seraient plus
                    # « nouvelles » et ne seraient jamais reprises.
                    garder_en_attente(etat, choisis[i - 1:])
                    break
                if arret_demande():
                    arret = True
                    break
                log(f"=== {nom} ({i}/{len(choisis)}) ===")
                traitees.add(nom)
                try:
                    e = traiter(nom, replays[nom], etat, a, sauver=lambda: batch_state.save_state(fichier_etat, etat))
                except Arrete:
                    # Course remise comme avant le lot : elle reprendra à la prochaine analyse, sans
                    # compter d'essai ; ce qui était déjà fait (clips, vidéo vérifiée) est gardé.
                    # (jamais vue avant : une entrée vierge, pas rien, sinon une course ancienne, plus
                    # « nouvelle » depuis minuit, sortirait de la file « À analyser »)
                    etat["replays"][nom] = avant_lot.get(nom) or {"essais": 0, "etapes": {}}
                    batch_state.save_state(fichier_etat, etat)
                    log(f"Analyse arrêtée à la demande : {nom} reprendra à la prochaine analyse.")
                    arret = True
                    break
                except SansEcran:             # panne du PC : aucun essai compté, et les suivantes rateraient aussi
                    log("L'écran virtuel n'apparaît pas : plus rien n'est filmé.")
                    etat["replays"][nom] = avant_lot.get(nom) or {"essais": 0, "etapes": {}}
                    garder_en_attente(etat, choisis[i - 1:])
                    batch_state.save_state(fichier_etat, etat)
                    break
                except Exception as err:  # noqa: BLE001  (une course ne doit jamais arrêter le lot)
                    e = etat["replays"].setdefault(nom, {})
                    e["statut"] = "echec" if e.get("essais", 0) < batch_state.max_tries() else "abandonne"
                    e["erreur"] = f"{type(err).__name__} : {err}"
                    log(f"Erreur inattendue : {e['erreur']}")
                batch_state.save_state(fichier_etat, etat)
                log(f"{nom} : {e.get('statut')}" + (f" ({e['erreur']})" if e.get("erreur") else ""))
            if not arret:
                rattraper_extractions(etat, traitees)
                arret = arret_demande()
            if arret:     # ni rattrapage, ni nouvelle date de lot, ni extinction : Quentin est là
                if a.eteindre:
                    log("Analyse arrêtée : le PC reste allumé.")
                batch_state.save_state(fichier_etat, etat)
                return 3
            if not a.replay:
                etat["dernier_lot"] = debut.isoformat(timespec="seconds")
            else:   # un seul replay : la date avance sans cacher ceux qui attendent encore
                attente = [r.stat().st_mtime for n, r in replays.items()
                           if n not in etat["replays"] and r.stat().st_mtime >= batch_state.since(etat, time.time())]
                limite = min([debut.timestamp(), *attente])
                etat["dernier_lot"] = datetime.fromtimestamp(limite).isoformat(timespec="seconds")
            batch_state.save_state(fichier_etat, etat)
            faits = sum(1 for n in choisis if etat["replays"].get(n, {}).get("statut") == "fait")
            log(f"Lot terminé en {duree_min(debut, datetime.now()):.0f} min : "
                f"{faits}/{len(choisis)} replay(s) traités.")
            if a.eteindre and choisis:
                eteindre()
            elif a.eteindre:
                log("Aucun replay traité : le PC reste allumé.")
        finally:
            fichier_arret().unlink(missing_ok=True)
            sys.stdout = ecran
    return 0


if __name__ == "__main__":
    sys.exit(main())
