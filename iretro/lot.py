"""Lot du soir : traite tous les nouveaux replays sans personne devant le PC.

Pour chaque nouveau replay (du plus ancien au plus récent) :
  1. archive    copie du .rpy dans iRacingRetro/replays/ (l'original n'est jamais
                touché), avec courses/<replay>/replay.json (taille, empreinte) ;
  2. retro      la chaîne habituelle, `python -m iretro.retro --reprendre --sans-montage`
                (ouverture, lecture, moments forts) ;
  3. course     la course entière filmée une seule fois avec le plan de caméras de toute
                la course, dans le même passage du simulateur (`--course-entiere`) : les
                moments y sont découpés (prise unique, décision du 20/12).
                La vidéo montée des moments n'est plus faite la nuit, mais à la demande
                (décision de Quentin du 20/12) : `python -m iretro.plan_montage
                courses/<course>/moments.json courses/<course>/clips --monter` ;
  4. compression la vidéo de la course entière recompressée en HEVC sur la carte
                graphique, environ 10 fois plus légère (`python -m iretro.compression`) ;
                la copie vérifiée remplace l'originale (--garder-original pour la garder) ;
  5. extraction les données de la course pour l'appli (`python -m iretro.course_data`),
                sans le simulateur ; sautée tant que ce module n'existe pas ;
  6. analyse    l'analyse de performance (`python -m iretro.perf`) : virages, tour
                théorique, comparaison aux autres. Son échec n'empêche pas la course
                d'être « faite » : elle est refaite au lot suivant ;
  7. telemetrie la télémétrie de ma voiture (.ibt) rattachée à la course et découpée
                par virage (`python -m iretro.telemetrie`) : freinage, vitesse mini,
                remise des gaz, meilleur passage contre pire. Sautée (« ignoree »)
                s'il n'y a pas de .ibt pour cette course ; son échec n'empêche pas
                non plus la course d'être « faite ».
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

Tout est noté dans iRacingRetro/lot/ : etat.json (où en est chaque replay) et
journal/<date>.log (ce qui s'est passé).

Usage :
  python -m iretro.lot                       traiter les nouveaux replays
  python -m iretro.lot --eteindre            ... puis éteindre le PC
  python -m iretro.lot --simulation          dire ce qui serait fait, sans rien faire
  python -m iretro.lot --replay "nom.rpy"    un replay précis (même déjà fait : reprise)
  python -m iretro.lot --depuis 2026-12-18   les replays depuis cette date
  python -m iretro.lot --etat                où en est chaque replay
  python -m iretro.lot --replay "nom.rpy" --essai
                                             essai court : quelques clips seulement et
                                             2 minutes de course entière, sans toucher à l'état
Le déclenchement chaque soir se règle avec `python -m iretro.planification`.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from .common import DATA_DIR, REPO_DIR
from .config import config
from .filet import pid_vivant

# Réglables dans la section [lot] de config.toml.
MAX_ESSAIS = config().lot.max_essais
DUREE_MAX_COURSE_S = config().lot.duree_max_course_h * 3600   # au-delà, la course est arrêtée et retentée un autre soir
ATTENTE_SIM_MAX_S = config().lot.attente_sim_max_h * 3600     # simulateur ouvert au lancement : attente maximale
ESPACE_MIN_GO = config().lot.espace_min_go                    # en dessous, on ne lance plus de capture
DELAI_EXTINCTION_S = 300
MODULE_EXTRACTION = "iretro.course_data"
MODULE_ANALYSE = "iretro.perf"
MODULE_TELEMETRIE = "iretro.telemetrie"
CODE_SANS_TELEMETRIE = 2            # code de iretro.telemetrie : aucun .ibt pour la course
CODE_COURSE_RATEE = 3               # code de retro : moments forts faits, course entière ratée

OK, ECHEC, IGNOREE, ABSENT = "ok", "echec", "ignoree", "module absent"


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


class Arrete(Exception):
    """Quentin a demandé l'arrêt de l'analyse : la course est remise comme avant, le lot s'arrête."""


def fichier_arret() -> Path:
    """Posé par la page Analyses (iretro.analyses_actions.stop), lu par le lot entre deux secondes."""
    return dossier_lot() / "arret.demande"


def arret_demande() -> bool:
    return fichier_arret().exists()


# ---------- état (fonctions pures, testées sans Windows) ----------
def charger_etat(f: Path) -> dict:
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            f.replace(f.with_suffix(f".illisible-{int(time.time())}.json"))   # gardé pour diagnostic
    return {"version": 1, "dernier_lot": None, "replays": {}}


def sauver_etat(f: Path, etat: dict) -> None:
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


ETAPES_AVANCEMENT = ("archive", "capture", "compression", "extraction", "analyse", "telemetrie")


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


def debut_du_jour(ts: float) -> float:
    d = datetime.fromtimestamp(ts)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def selectionner(replays: list[tuple[str, float]], etat: dict, depuis: float, max_essais: int = MAX_ESSAIS) -> list[str]:
    """Replays à traiter, du plus ancien au plus récent.
    replays : (nom, date de modification). Nouveaux = modifiés depuis `depuis` et jamais
    terminés ; plus ceux qui ont échoué et n'ont pas épuisé leurs essais."""
    choisis = []
    for nom, mtime in sorted(replays, key=lambda r: r[1]):
        e = etat["replays"].get(nom)
        if e is None:
            if mtime >= depuis:
                choisis.append(nom)
        elif e.get("statut") not in ("fait", "abandonne") and e.get("essais", 0) < max_essais:
            choisis.append(nom)
    return choisis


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
                   course_max_min: float | None = None) -> list[str]:
    # Vidéo montée des moments : à la demande, plus la nuit (décision de Quentin du 20/12)
    cmd = [sys.executable, "-m", "iretro.retro", nom, "--reprendre", "--sans-montage"]
    if course_entiere:
        cmd += ["--course-entiere", "--camera-course", camera]
        if course_max_min:
            cmd += ["--course-max-min", str(course_max_min)]
    if score_min is not None:
        cmd += ["--score-min", str(score_min)]
    return cmd


def extraction_a_jour(dossier: Path) -> bool:
    """course.json plus récent que tout ce dont il est tiré (règle du module d'extraction)."""
    try:
        from .course_data import is_up_to_date
        return bool(is_up_to_date(dossier))
    except ImportError:
        pass
    cj = dossier / "course.json"
    if not cj.exists():
        return False
    sources = [dossier / n for n in ("trace.jsonl.gz", "moments.json", "clips/captures.json",
                                         "course_entiere.json", "replay.json")]
    return all(not s.exists() or s.stat().st_mtime <= cj.stat().st_mtime for s in sources)


def course_filmee(dossier: Path) -> bool:
    """La course entière est bien filmée : manifeste complet, vidéos présentes."""
    from .course_entiere import deja_faite
    return deja_faite(dossier)


def a_compresser(dossier: Path) -> bool:
    """La course entière existe et un de ses segments n'est pas encore compressé."""
    from .compression import deja_compresse
    from .formats import FULL_RACE
    m = FULL_RACE.read(dossier)
    return m is not None and any(not deja_compresse(s) for s in m.get("segments") or [])


def module_extraction_present() -> bool:
    try:
        return importlib.util.find_spec(MODULE_EXTRACTION) is not None
    except ImportError:
        return False


# ---------- archivage ----------
def empreinte(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def archiver(source: Path, archives: Path, course: Path) -> dict:
    """Copie le replay dans les archives (jamais de déplacement ni d'écrasement)
    et écrit replay.json dans le dossier de la course."""
    archives.mkdir(parents=True, exist_ok=True)
    course.mkdir(parents=True, exist_ok=True)
    sha = empreinte(source)
    cible = archives / source.name
    if cible.exists() and empreinte(cible) != sha:
        # même nom, contenu différent : on garde les deux
        cible = archives / f"{source.stem}-{datetime.fromtimestamp(source.stat().st_mtime):%Y%m%d-%H%M%S}{source.suffix}"
    if not cible.exists():
        tmp = cible.with_suffix(".rpy.part")
        shutil.copy2(source, tmp)
        if empreinte(tmp) != sha:
            tmp.unlink()
            raise OSError(f"copie de {source.name} corrompue")
        tmp.replace(cible)
    info = {"version": 1, "replay": source.name,
            "replay_archive": cible.relative_to(archives.parent).as_posix(),
            "origine": str(source), "taille": source.stat().st_size, "sha256": sha,
            "archive_le": datetime.now().isoformat(timespec="seconds")}
    rj = course / "replay.json"
    ancien = json.loads(rj.read_text(encoding="utf-8")) if rj.exists() else None
    if not ancien or ancien.get("sha256") != sha or ancien.get("replay_archive") != info["replay_archive"]:
        rj.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info


# ---------- exécution ----------
def lancer(cmd: list[str], delai_s: float) -> int:
    """Lance une commande et recopie sa sortie (écran et journal, via sys.stdout).
    Renvoie son code de sortie (-1 si arrêtée pour dépassement du temps)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    flags = 0x00000200 if sys.platform == "win32" else 0        # CREATE_NEW_PROCESS_GROUP
    p = subprocess.Popen(cmd, cwd=REPO_DIR, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", creationflags=flags)

    def recopier():
        for ligne in p.stdout:
            sys.stdout.write("    " + ligne)
            sys.stdout.flush()

    t = threading.Thread(target=recopier, daemon=True)
    t.start()
    fin = time.monotonic() + delai_s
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
    t.join(timeout=10)
    return code


def tuer(p: subprocess.Popen) -> None:
    """Arrêt net d'une étape et de ce qu'elle a lancé (les gardiens d'iretro.filet remettent le son)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.kill()
    p.wait()


def interrompre(p: subprocess.Popen, delai_s: float | None = None) -> None:
    """Arrêt propre d'une étape : CTRL+BREAK à son groupe de processus (KeyboardInterrupt dans la
    chaîne, voir common.arret_propre : iRacing refermé, son et écran remis), arrêt net au-delà du délai."""
    log("Arrêt demandé : l'étape en cours se termine proprement…")
    delai_s = DELAI_ARRET_PROPRE_S if delai_s is None else delai_s
    try:
        p.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
    except OSError as err:           # pas de console partagée : on ne peut pas le prévenir
        log(f"Arrêt propre impossible ({err}) : arrêt net.")
        tuer(p)
        return
    try:
        p.wait(timeout=delai_s)
    except subprocess.TimeoutExpired:
        log(f"L'étape ne s'est pas arrêtée en {delai_s:.0f} s : arrêt net.")
        tuer(p)


def sim_ouvert() -> bool:
    from .fermeture import SIM_EXE, processus
    return SIM_EXE.lower() in processus()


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
        if not sim_ouvert():
            log("Simulateur fermé, on commence dans 1 minute.")
            time.sleep(60)
            return True
    return False


def espace_libre_go() -> float:
    return shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent).free / 1e9


def extraire(nom: str) -> str:
    if not module_extraction_present():
        return ABSENT
    d = dossier_course(nom)
    if not (d / "trace.jsonl.gz").exists():
        return ECHEC
    if extraction_a_jour(d):
        return OK
    log(f"Extraction des données de {nom}…")
    code = lancer([sys.executable, "-m", MODULE_EXTRACTION, str(d)], 1800)
    return OK if code == 0 else ECHEC


def analyse_a_jour(dossier: Path) -> bool:
    try:
        from .perf import a_jour
    except ImportError:
        return True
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
    try:
        from .telemetrie import a_jour
    except ImportError:
        return True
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


def traiter(nom: str, source: Path, etat: dict, a, sauver=None) -> dict:
    from .fermeture import fermer_iracing
    e = etat["replays"].setdefault(nom, {"essais": 0, "etapes": {}})
    e["essais"] = e.get("essais", 0) + 1
    e["dernier_essai"] = datetime.now().isoformat(timespec="seconds")
    e["statut"] = "en_cours"
    et = e.setdefault("etapes", {})
    t0 = time.time()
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
        code = lancer(commande_retro(nom, not a.sans_course_entiere, a.camera_course, a.score_min,
                                     getattr(a, "course_max_min", None)),
                      a.duree_max_h * 3600)
        et.update(etapes_apres_retro(code, not a.sans_course_entiere))
        if code not in (0, CODE_COURSE_RATEE):
            e["erreur"] = f"chaîne retro : code {code}"
        # filet de sécurité si la chaîne a planté sans refermer iRacing
        fermer_iracing(avant, None, say=log)
        try:                     # et sans remettre les réglages d'écran d'iRacing (écran virtuel)
            from .ecran_capture import restaurer
            restaurer(say=log)
        except ImportError:
            pass
        except Exception as err:  # noqa: BLE001
            log(f"Réglages d'écran d'iRacing non restaurés : {err}")
        note(finie="capture")

    d = dossier_course(nom)
    if et.get("course") == OK and a_compresser(d):
        note("compression")
        log("Compression de la course entière…")
        cmd = [sys.executable, "-m", "iretro.compression", str(d)] + (["--garder-original"] if getattr(a, "garder_original", False) else [])
        et["compression"] = OK if lancer(cmd, 3 * 3600) == 0 else ECHEC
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
        note(finie="telemetrie")
    note()
    e["statut"] = statut_final(et)
    if e["statut"] == "fait":
        e.pop("erreur", None)
    elif e["essais"] >= MAX_ESSAIS:
        e["statut"] = "abandonne"
    e["duree_min"] = round((time.time() - t0) / 60, 1)
    return e


def rattraper_extractions(etat: dict) -> None:
    """Courses terminées dont l'extraction attendait son module, ou n'est plus à jour."""
    if not module_extraction_present():
        return
    for nom, e in etat["replays"].items():
        if arret_demande():
            return
        avant = copy.deepcopy(e)
        rattraper_une(nom, e)
        if arret_demande():           # étape interrompue : ni échec noté, ni rien de changé
            etat["replays"][nom] = avant
            return


def rattraper_une(nom: str, e: dict) -> None:
    """Les données d'une course terminée remises à jour (extraction, analyse, télémétrie)."""
    if e.get("etapes", {}).get("retro") == OK and not extraction_a_jour(dossier_course(nom)):
        e["etapes"]["extraction"] = extraire(nom)
    if e.get("etapes", {}).get("extraction") == OK and not analyse_a_jour(dossier_course(nom)):
        e["etapes"]["analyse"] = analyser(nom)
    # « ignoree » (pas de .ibt) est retenté aussi : le dossier des .ibt a pu être corrigé ou
    # complété depuis ; c'est rapide, le rattachement ne lit d'abord que les en-têtes
    if e.get("etapes", {}).get("extraction") == OK and not telemetrie_a_jour(dossier_course(nom)):
        e["etapes"]["telemetrie"] = telemetrie(nom)


def eteindre(simulation: bool = False) -> None:
    msg = "Lot du soir iRacing terminé : extinction dans 5 minutes. Pour annuler : shutdown /a"
    log(msg)
    if not simulation and sys.platform == "win32":
        subprocess.run(["shutdown", "/s", "/t", str(DELAI_EXTINCTION_S), "/c", msg])


VERROU_PERIME_S = 12 * 3600


def lire_verrou(f: Path) -> dict | None:
    """Le lot qui tourne, d'après son verrou : {"pid", "started", "replays"} ; None s'il n'y en a pas ou
    s'il est abandonné (plus de 12 h, ou son processus n'existe plus : lot arrêté ou planté).
    Lu aussi par la page Analyses (docs/format-lot-etat.md).
    Un ancien verrou ne contient que le pid : started et replays sont alors inconnus."""
    try:
        age = time.time() - f.stat().st_mtime
        texte = f.read_text(encoding="utf-8")
    except OSError:
        return None
    if age >= VERROU_PERIME_S:
        return None
    try:
        doc = json.loads(texte)
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        doc = {"pid": int(texte) if texte.strip().isdigit() else None}
    if isinstance(doc.get("pid"), int) and not pid_vivant(doc["pid"]):
        return None
    replays = doc.get("replays")
    return {"pid": doc.get("pid"), "started": doc.get("started"),
            "replays": [str(r) for r in replays] if isinstance(replays, list) else []}


class Verrou:
    """Empêche deux lots en même temps (un verrou de plus de 12 h est considéré abandonné).
    Il dit aussi quels replays ce lot va traiter, pour que la page Analyses montre tout de suite la
    course lancée en cours, avant même que son traitement commence (attente d'iRacing, archivage)."""

    def __init__(self, f: Path, replays: list[str] | None = None):
        self.f = f
        self.replays = list(replays or [])

    def __enter__(self):
        if lire_verrou(self.f) is not None:
            raise SystemExit(f"Un lot tourne déjà (verrou {self.f}).")
        doc = {"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"), "replays": self.replays}
        self.f.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return self

    def __exit__(self, *exc):
        self.f.unlink(missing_ok=True)


class Double:
    """Écrit à la fois à l'écran et dans le journal."""

    def __init__(self, *flux):
        self.flux = flux

    def write(self, s):
        for f in self.flux:
            f.write(s)

    def flush(self):
        for f in self.flux:
            f.flush()


def afficher_etat(etat: dict) -> None:
    print(f"Dernier lot : {etat.get('dernier_lot') or 'jamais'}")
    for nom, e in sorted(etat["replays"].items(), key=lambda kv: kv[1].get("dernier_essai", "")):
        et = ", ".join(f"{k} {v}" for k, v in e.get("etapes", {}).items())
        print(f"  {e.get('statut', '?'):10} {nom}  ({e.get('essais', 0)} essai(s) ; {et})"
              + (f"  -> {e['erreur']}" if e.get("erreur") else ""))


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
    p.add_argument("--duree-max-h", type=float, default=DUREE_MAX_COURSE_S / 3600,
                   help="temps maximal pour une course, en heures (défaut 4)")
    p.add_argument("--essai", action="store_true",
                   help="essai court : moments les plus forts seulement, 2 min de course entière")
    a = p.parse_args(argv)
    a.course_max_min = None
    if a.essai:
        if not a.replay:
            raise SystemExit("--essai demande --replay.")
        a.course_max_min = 2
        a.score_min = a.score_min if a.score_min is not None else 70

    from .launch_replay import list_replays, replay_dir
    fichier_etat = dossier_lot() / ("essai.json" if a.essai else "etat.json")
    etat = charger_etat(fichier_etat)
    if a.etat:
        return afficher_etat(etat)

    replays = {r.name: r for r in list_replays()}
    avant_lot = copy.deepcopy(etat["replays"])     # remis tel quel pour une course arrêtée à la demande
    if a.replay:
        from .launch_replay import resolve_replay
        choisis = [resolve_replay(r) for r in a.replay]
        manquants = [n for n in choisis if n not in replays]
        if manquants:
            raise SystemExit(f"Introuvable dans {replay_dir()} : {', '.join(manquants)}")
        for n in choisis:            # forcé : une nouvelle chance, même déjà fait ou abandonné
            if n in etat["replays"]:
                etat["replays"][n]["statut"] = "echec"
                etat["replays"][n]["essais"] = 0
    else:
        if a.depuis:
            depuis = datetime.strptime(a.depuis, "%Y-%m-%d").timestamp()
        elif etat.get("dernier_lot"):
            depuis = datetime.fromisoformat(etat["dernier_lot"]).timestamp()
        else:
            depuis = debut_du_jour(time.time())
        choisis = selectionner([(n, r.stat().st_mtime) for n, r in replays.items()], etat, depuis)

    if a.simulation:
        print(f"Dossier des replays : {replay_dir()}")
        print(f"Sorties : {DATA_DIR}")
        print(f"{len(choisis)} replay(s) à traiter :" if choisis else "Aucun replay à traiter.")
        for n in choisis:
            e = etat["replays"].get(n)
            print(f"  {n}" + (f"  (reprise, essai {e.get('essais', 0) + 1})" if e else ""))
        print(f"Espace libre : {espace_libre_go():.0f} Go")
        print(f"Extraction des données : {'oui' if module_extraction_present() else 'module pas encore installé'}")
        if a.eteindre:
            print("Le PC s'éteindrait ensuite (5 minutes pour annuler).")
        return

    debut = datetime.now()
    jdir = dossier_lot() / "journal"
    jdir.mkdir(parents=True, exist_ok=True)
    with Verrou(dossier_lot() / "lot.verrou", choisis), \
            (jdir / f"{debut:%Y-%m-%d_%H%M}.log").open("a", encoding="utf-8") as journal:
        ecran = sys.stdout
        sys.stdout = Double(ecran, journal)
        fichier_arret().unlink(missing_ok=True)   # reste d'un arrêt d'avant : il ne vise pas ce lot
        arret = False
        try:
            log(f"Lot du soir : {len(choisis)} replay(s) à traiter.")
            if choisis and not attendre_sim_ferme(ATTENTE_SIM_MAX_S):
                log("Analyse arrêtée à la demande." if arret_demande() else
                    "Le simulateur est resté ouvert : lot reporté, PC laissé allumé.")
                return 2
            from .fermeture import instantane
            from .common import lower_priority
            lower_priority()
            a.avant_lot = instantane()   # ce qui était ouvert avant le lot n'est jamais fermé
            for i, nom in enumerate(choisis, 1):
                if espace_libre_go() < ESPACE_MIN_GO:
                    log(f"Moins de {ESPACE_MIN_GO} Go libres : lot arrêté, rien n'est supprimé.")
                    break
                if arret_demande():
                    arret = True
                    break
                log(f"=== {nom} ({i}/{len(choisis)}) ===")
                try:
                    e = traiter(nom, replays[nom], etat, a, sauver=lambda: sauver_etat(fichier_etat, etat))
                except Arrete:
                    # Course remise comme avant le lot : elle reprendra à la prochaine analyse, sans
                    # compter d'essai ; ce qui était déjà fait (clips, vidéo vérifiée) est gardé.
                    if nom in avant_lot:
                        etat["replays"][nom] = avant_lot[nom]
                    else:
                        etat["replays"].pop(nom, None)
                    sauver_etat(fichier_etat, etat)
                    log(f"Analyse arrêtée à la demande : {nom} reprendra à la prochaine analyse.")
                    arret = True
                    break
                except Exception as err:  # noqa: BLE001  (une course ne doit jamais arrêter le lot)
                    e = etat["replays"].setdefault(nom, {})
                    e["statut"] = "echec" if e.get("essais", 0) < MAX_ESSAIS else "abandonne"
                    e["erreur"] = f"{type(err).__name__} : {err}"
                    log(f"Erreur inattendue : {e['erreur']}")
                sauver_etat(fichier_etat, etat)
                log(f"{nom} : {e.get('statut')}" + (f" ({e['erreur']})" if e.get("erreur") else ""))
            if not arret:
                rattraper_extractions(etat)
                arret = arret_demande()
            if arret:     # ni rattrapage, ni nouvelle date de lot, ni extinction : Quentin est là
                if a.eteindre:
                    log("Analyse arrêtée : le PC reste allumé.")
                sauver_etat(fichier_etat, etat)
                return 3
            if not a.replay:
                etat["dernier_lot"] = debut.isoformat(timespec="seconds")
            sauver_etat(fichier_etat, etat)
            faits = sum(1 for n in choisis if etat["replays"].get(n, {}).get("statut") == "fait")
            log(f"Lot terminé en {(datetime.now() - debut).seconds / 60:.0f} min : "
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
