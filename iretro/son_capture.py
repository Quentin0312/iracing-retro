"""Son d'iRacing pendant la capture : enregistré, mais jamais joué dans les enceintes.

Brique indépendante. Ce qu'on a appris sur le PC (essais du 19/12) :
- la capture native d'iRacing enregistre la sortie audio PAR DÉFAUT de Windows ;
  couper iRacing ou la sortie par défaut rendrait la vidéo muette ou couperait tout le PC ;
- les réglages [Audio] d'app.ini ne suffisent pas : iRacing joue son son principal
  (XAudio2) sur la sortie par défaut quoi qu'ils disent ;
- le réglage « sortie par application » de Windows (iretro.routage_audio) déplace bien
  le son du simulateur, et lui seul, dès que sa session audio existe.

La solution, qui ne touche ni au son ni à l'affichage de Quentin :
1. une sortie audio virtuelle (pilote VB-CABLE, « CABLE Input ») que personne n'écoute ;
2. dès que le simulateur ouvre sa session audio, il est envoyé (lui seul) sur cette
   sortie par le réglage par application de Windows, puis surveillé : s'il s'entend encore
   sur une autre sortie, le journal la nomme et le réglage est reposé ;
3. iretro.enregistreur_son enregistre cette sortie pendant chaque capture, et le son est
   remis dans le clip, recalé sur l'image ;
4. avant de fermer le simulateur, `lacher` le rend à la sortie que Quentin lui avait choisie dans
   Windows, celle par défaut s'il n'en avait pas choisi. Il jouerait
   alors dans les enceintes : le replay est mis en pause juste avant, et le simulateur
   fermé aussitôt après (iretro.fermeture).

Windows retient ce réglage pour l'exécutable, et ne le laisse changer que pendant que le
simulateur tourne. Pour que Quentin n'ait jamais un iRacing muet quand il joue :
- l'état est noté dans iRacingRetro/etat/son.json avant tout réglage ;
- un gardien (processus détaché) attend la fin de la chaîne ; si le réglage est resté,
  il attend que le simulateur tourne (même au lancement suivant) et le remet aussitôt ;
- une entrée « RunOnce » relance ce gardien à la prochaine ouverture de session si le PC
  a été coupé net ; elle est retirée dès que tout est remis.

Sans sortie virtuelle installée, rien n'est modifié : le son sort comme avant.

Usage (diagnostic) :
  python -m iretro.son_capture            sortie virtuelle trouvée, état du réglage
  python -m iretro.son_capture --remettre attend le simulateur et remet son réglage
  python -m iretro.son_capture --essai [replay]   essai complet, simulateur fermé au départ :
      ouvre le replay, son sur la sortie virtuelle, capture un clip de 10 s, referme
      iRacing, remet le réglage, et vérifie le tout
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import config
from .common import DATA_DIR
from .fermeture import SIM_EXE
from .ffmpeg import chemin_ffmpeg
from .filet import lancer_gardien, pid_vivant, reparer_runonce, runonce
from .routage_audio import Sortie, lister_sorties

# Noms des sorties virtuelles reconnues, par ordre de préférence. IRETRO_SORTIE_SON
# (morceau du nom) permet d'en imposer une autre.
SORTIES_VIRTUELLES = (r"^CABLE Input", r"VB-Audio Virtual Cable", r"Virtual Audio Cable")
RUNONCE_NOM = "iRetroRemettreSon"


# ---------- fonctions pures (testées sans Windows) ----------
def choisir_sortie(sorties: list[Sortie], defaut_id: str | None,
                   impose: str | None = None) -> Sortie | None:
    """La sortie virtuelle où envoyer iRacing, jamais celle par défaut (qui est
    écoutée, et que la capture enregistre déjà)."""
    candidates = [s for s in sorties if s.id != defaut_id]
    if impose:
        return next((s for s in candidates if impose.lower() in s.nom.lower()), None)
    for motif in SORTIES_VIRTUELLES:
        for s in candidates:
            if re.search(motif, s.nom, re.IGNORECASE):
                return s
    return None


# ---------- état noté (son.json) ----------
def _etat_path() -> Path:
    return DATA_DIR / "etat" / "son.json"


def lire_etat() -> dict | None:
    """None : rien de noté. {"sortie_id", "sortie", "impose", "origine"} sinon ({} si illisible)."""
    p = _etat_path()
    if not p.exists():
        return None
    try:
        etat = json.loads(p.read_text(encoding="utf-8"))
        return etat if isinstance(etat, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire_etat(etat: dict) -> None:
    p = _etat_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _effacer_etat() -> None:
    try:
        _etat_path().unlink()
    except FileNotFoundError:
        pass


def doit_rendre(etat: dict | None) -> bool:
    """Faut-il rendre le simulateur à la sortie par défaut ? Une note illisible compte
    comme un réglage posé (prudence)."""
    return etat is not None and (not etat or bool(etat.get("impose")))


# ---------- Windows ----------
def sim_pid() -> int | None:
    if sys.platform != "win32":
        return None
    import psutil
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == SIM_EXE.lower():
            return p.pid
    return None


def sim_ouvert() -> bool:
    return sim_pid() is not None


def _com_ici() -> None:
    """COM prêt dans le fil courant, fabrique du routage recréée pour lui."""
    import comtypes
    try:
        comtypes.CoInitializeEx(0)
    except OSError:
        pass
    from . import routage_audio
    routage_audio.reset_policy_factory()


def rendre(pid: int) -> bool:
    """Rend au simulateur `pid` la sortie que Quentin lui avait choisie dans Windows (« origine » de la note ; le
    plus souvent aucune : celle par défaut) et efface la note. True si fait. Débranchée depuis : par défaut."""
    from . import routage_audio
    origine = (lire_etat() or {}).get("origine") or ""
    for sortie in dict.fromkeys((origine, "")):
        try:
            routage_audio.imposer(pid, sortie)
            if routage_audio.lire(pid) == sortie:
                break
        except OSError:
            continue
    else:
        return False
    _effacer_etat()
    runonce(RUNONCE_NOM, "son_capture", ["--remettre"], False)
    return True


def _attendre_et_rendre(chaine_pid: int | None = None) -> None:
    """Gardien / RunOnce : attend la fin de la chaîne, puis, tant que la note dit que le
    réglage est posé, attend que le simulateur tourne avec une session audio et le rend."""
    from . import routage_audio
    _com_ici()
    while chaine_pid and pid_vivant(chaine_pid) and lire_etat() is not None:
        time.sleep(2.0)
    while True:
        etat = lire_etat()
        if etat is None:
            return
        autre = etat.get("chaine_pid")
        if autre and autre != os.getpid() and pid_vivant(autre):
            time.sleep(2.0)       # une chaîne tourne : c'est elle qui pose et rend le réglage
            continue
        if not doit_rendre(etat):
            _effacer_etat()
            runonce(RUNONCE_NOM, "son_capture", ["--remettre"], False)
            return
        pid = sim_pid()
        if pid and routage_audio.a_une_session(pid) and rendre(pid):
            return
        time.sleep(1.0)


ATTENTE_SIM_S = 0.2      # le simulateur n'est pas encore lancé
ESSAI_S = 0.05           # il l'est : Windows refuse le réglage jusqu'à sa première session audio
LECTURE_S = 3.0          # au-delà, le réglage d'avant est illisible : on filme sans le connaître
CONTROLE_S = 2.0         # réglage posé : est-il toujours là, et entend-on le simulateur ailleurs ?


class _Routeur(threading.Thread):
    """Pendant la chaîne : le simulateur part sur la sortie à l'instant où Windows l'accepte. Tout ce qui
    passe avant s'entend dans les enceintes : on essaie donc sans attendre de voir sa session audio, dont
    la recherche parcourt toutes les sorties. Ensuite, on vérifie qu'il n'est entendu nulle part ailleurs."""

    def __init__(self, sortie: Sortie, say):
        super().__init__(daemon=True, name="routeur-son")
        self.sortie, self.say = sortie, say
        self.arret = threading.Event()
        self.verrou = threading.Lock()   # plus rien n'est posé ni noté une fois `arreter` revenu
        self.pid = None              # simulateur suivi
        self.pose = False            # réglage accepté par Windows
        self.vu_a = 0.0
        self.du = False              # un réglage d'avant restait à rendre
        self.origine = ""            # sortie que Quentin avait choisie pour le simulateur dans Windows, à lui rendre
        self.erreur = None
        self.fuites: set[str] = set()

    def _noter(self, impose: bool) -> None:
        with self.verrou:
            if not self.arret.is_set():
                _ecrire_etat({"sortie_id": self.sortie.id, "sortie": self.sortie.nom, "impose": impose,
                              "origine": self.origine, "chaine_pid": os.getpid()})

    def _relever_origine(self) -> None:
        """Le réglage de Quentin, lu juste avant de poser le nôtre. Lève OSError tant que Windows ne le donne pas ;
        passé LECTURE_S, seulement tant que le simulateur n'a pas de session audio : il peut être lent à l'ouvrir, et
        poser le nôtre sans avoir lu le sien le perdrait. Déjà sur notre sortie : un reste d'un traitement sans note, jamais son choix."""
        from . import routage_audio
        try:
            lue = routage_audio.lire(self.pid)
        except OSError:
            if time.monotonic() - self.vu_a < LECTURE_S or not routage_audio.a_une_session(self.pid):
                raise
            return
        lue = "" if lue == self.sortie.id else lue
        if lue != self.origine:
            self.origine = lue
            self._noter(True)

    def _imposer(self, *sorties: str) -> bool:
        """Les réglages demandés, l'un après l'autre ; False, sans rien poser, si la chaîne a fini."""
        from . import routage_audio
        with self.verrou:
            if self.arret.is_set():
                return False
            for s in sorties:
                routage_audio.imposer(self.pid, s)
        return True

    def arreter(self) -> None:
        """Le fil peut finir plus tard (sorties audio lentes à lister), mais il ne posera plus rien : le
        simulateur rendu à la sortie par défaut y reste."""
        self.arret.set()
        if self.verrou.acquire(timeout=3):       # un réglage en cours se termine
            self.verrou.release()
        self.join(3)

    def tour(self) -> float:
        """Un passage ; renvoie l'attente avant le suivant."""
        from . import routage_audio
        if self.pid is None or not pid_vivant(self.pid):
            pid = sim_pid()
            if self.pid is not None and not self.pose:
                self._noter(self.du)       # fermé avant d'avoir accepté le réglage : rien de plus à rendre
            self.pid, self.pose = pid, False
            if pid is None:
                return ATTENTE_SIM_S
            self.vu_a = time.monotonic()
            etat = lire_etat()
            self.du = doit_rendre(etat)
            self.origine = (etat or {}).get("origine") or "" if self.du else ""
            self._noter(True)              # avant le premier essai : la chaîne peut être tuée juste après
        if not self.pose:
            try:
                if not self.du:
                    self._relever_origine()
                if not self._imposer(self.sortie.id):
                    return CONTROLE_S
            except OSError as e:
                self.erreur = e
                return ESSAI_S
            self.pose = self.du = True     # posé : ce qu'on lit désormais est le nôtre
            self.say(f"Son : simulateur envoyé sur « {self.sortie.nom} » "
                     f"({time.monotonic() - self.vu_a:.1f} s après son démarrage).")
            return CONTROLE_S
        try:
            if routage_audio.lire(self.pid) != self.sortie.id:
                self.pose = False          # réglage perdu : reposé tout de suite
                return 0.0
        except OSError:
            return CONTROLE_S
        ailleurs = routage_audio.entendu_ailleurs(self.pid, self.sortie.id)
        if ailleurs and ailleurs not in self.fuites:
            self.fuites.add(ailleurs)      # une seule fois par sortie : chaque essai coupe un peu le son enregistré
            self.say(f"Son : le simulateur s'entend encore sur « {ailleurs} », réglage reposé.")
            try:                           # un aller-retour : le même réglage reposé ne déplace rien
                self._imposer("", self.sortie.id)
            except OSError:
                self.pose = False
        return CONTROLE_S

    def run(self):
        _com_ici()
        while not self.arret.is_set():
            try:
                attente = self.tour()
            except Exception as e:  # noqa: BLE001  (le fil doit vivre aussi longtemps que la chaîne)
                self.erreur, attente = e, ATTENTE_SIM_S
            self.arret.wait(attente)


_routeur: _Routeur | None = None


# ---------- points d'entrée de la chaîne ----------
def preparer(sim_deja_ouvert: bool = False, gardien: bool = True, say=print) -> Sortie | None:
    """Avant le lancement du simulateur. Renvoie la sortie virtuelle à enregistrer pendant
    les captures, ou None si le son reste comme avant. Si une sortie est renvoyée, appeler
    `lacher` juste avant de fermer le simulateur, puis `restaurer`."""
    global _routeur
    if sys.platform != "win32":
        return None
    if sim_deja_ouvert:
        say("Son : simulateur déjà ouvert, il garde sa sortie audio (son dans les enceintes).")
        return None
    try:
        from . import routage_audio
        if not routage_audio.disponible():
            say("Son : réglage par application indisponible sur ce Windows, son inchangé.")
            return None
        sorties, defaut = lister_sorties()
        sortie = choisir_sortie(sorties, defaut, config().capture.sortie_son)
    except Exception as e:  # noqa: BLE001
        say(f"Son : sorties audio illisibles ({e}), son inchangé.")
        return None
    if sortie is None and choisir_sortie(sorties, None, config().capture.sortie_son):
        say("Son : la sortie virtuelle est la sortie par défaut de Windows, iRacing y joue déjà et sa capture l'enregistre.")
        return None
    if sortie is None:
        say("Son : pas de sortie audio virtuelle (VB-CABLE) : le son d'iRacing sortira "
            "dans les enceintes.")
        return None
    etat = lire_etat()
    # La chaîne se déclare : un gardien resté d'un plantage attend qu'elle ait fini.
    _ecrire_etat({**(etat or {}), "sortie_id": sortie.id, "sortie": sortie.nom,
                  "impose": doit_rendre(etat), "chaine_pid": os.getpid()})
    runonce(RUNONCE_NOM, "son_capture", ["--remettre"], True)
    if gardien:
        lancer_gardien("son_capture", ["--gardien"], say)
    _routeur = _Routeur(sortie, say)
    _routeur.start()
    say(f"Son : iRacing jouera sur « {sortie.nom} », non écouté, enregistré pour les vidéos.")
    return sortie


def lacher(say=print) -> bool:
    """Juste avant de fermer le simulateur : il retrouve la sortie par défaut.
    True si rien ne reste à remettre."""
    global _routeur
    if _routeur is not None:
        _routeur.arreter()
        _routeur = None
    if sys.platform != "win32":
        return True
    etat = lire_etat()
    if not doit_rendre(etat):
        return True
    pid = sim_pid()
    if pid is None:
        return False
    _com_ici()
    if rendre(pid):
        say("Son : simulateur rendu à sa sortie d'avant.")
        return True
    say("Son : réglage du simulateur non remis, le gardien s'en chargera.")
    return False


def restaurer(say=print) -> bool:
    """Après la chaîne : plus rien de noté si le réglage n'a jamais été posé ou a été
    rendu. Sinon (simulateur fermé sans `lacher`), le gardien le remettra au prochain
    lancement d'iRacing. True si tout est en ordre."""
    if sys.platform != "win32":
        return True
    if sim_ouvert():
        return lacher(say)
    etat = lire_etat()
    if etat is None:
        runonce(RUNONCE_NOM, "son_capture", ["--remettre"], False)
        return True
    if not doit_rendre(etat):
        _effacer_etat()
        runonce(RUNONCE_NOM, "son_capture", ["--remettre"], False)
        return True
    say("Son : le réglage d'iRacing sera remis dès son prochain lancement (gardien actif).")
    lancer_gardien("son_capture", ["--attendre"], say)
    return False


def reparer_filet(say=print) -> None:
    """Entrée RunOnce du son laissée par une chaîne tuée net, dont le script a disparu : reposée si
    le réglage d'iRacing reste à remettre, retirée sinon (iretro.filet.reparer_runonce)."""
    fait = reparer_runonce(RUNONCE_NOM, "son_capture", ["--remettre"], doit_rendre(lire_etat()))
    if fait:
        say(f"Son : remise à l'ouverture de session {fait}.")


def sessions_par_sortie(duree_s: float = 3.0) -> list[tuple[str, str, float]]:
    """[(sortie, programme, crête 0..1 sur duree_s)] : quel programme joue quoi, où."""
    import comtypes
    import psutil
    from pycaw.pycaw import IAudioMeterInformation, IAudioSessionControl2, IAudioSessionManager2
    from pycaw.utils import AudioUtilities
    sessions = []
    for d in AudioUtilities.GetAllDevices(0, 1):  # eRender, actives
        try:
            mgr = d._dev.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
            en = mgr.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            for j in range(en.GetCount()):
                ctl = en.GetSession(j)
                pid = ctl.QueryInterface(IAudioSessionControl2).GetProcessId()
                if not pid:
                    continue
                try:
                    nom = psutil.Process(pid).name()
                except psutil.Error:
                    nom = str(pid)
                sessions.append([d.FriendlyName, nom, ctl.QueryInterface(IAudioMeterInformation), 0.0])
        except Exception:  # noqa: BLE001
            continue
    fin = time.time() + duree_s
    while time.time() < fin:
        for s in sessions:
            try:
                s[3] = max(s[3], float(s[2].GetPeakValue()))
            except Exception:  # noqa: BLE001
                pass
        time.sleep(0.05)
    return [(a, b, round(c, 3)) for a, b, _, c in sessions]


def _essai(replay: str | None) -> None:
    from .common import data_dir
    from .course_entiere import filmer
    from .enregistreur_son import Enregistreur, read_wav
    from .fermeture import fermer_iracing, instantane
    from .launch_replay import open_replay
    if sim_ouvert():
        raise SystemExit("Fermer iRacing d'abord.")
    _, defaut_avant = lister_sorties()
    dest = data_dir("diagnostics") / "essai-son-virtuel"
    avant = instantane()
    from .ecran_capture import choisir_ecran, lister_ecrans
    from .ecran_capture import preparer as preparer_ecran, restaurer as restaurer_ecran
    ini_ecran = preparer_ecran("auto", say=print)   # en fond sur l'écran virtuel, en 16/9
    sortie = preparer(say=print)
    if sortie is None:
        if ini_ecran:
            restaurer_ecran(say=print)
        raise SystemExit("Pas de sortie virtuelle : rien à essayer.")
    ir = None
    fuite = None
    res = None
    try:
        ir = open_replay(replay, say=print, ecran=choisir_ecran(lister_ecrans()) if ini_ecran else None)
        if ir is None:
            raise SystemExit("Replay non ouvert.")
        ir.replay_set_play_speed(1)
        time.sleep(2)
        print("Sessions audio (sortie, programme, crête) :", sessions_par_sortie())
        # En parallèle : ce que joue la sortie par défaut (= les enceintes), pour vérifier
        # qu'iRacing n'y passe pas.
        with Enregistreur(None, dest / "enceintes.wav") as enceintes:
            # Le début de la course suffit : les moteurs tournent sur la grille.
            res = filmer(ir, dest, max_s=60, son=sortie.id)
        fuite = enceintes.prise
    finally:
        from .fenetres_ui import liberer, remettre_appli
        from .fermeture import mettre_en_pause
        mettre_en_pause(ir)
        lacher(say=print)
        fermer_iracing(avant, ir, say=print, avant_appli=liberer)
        remettre_appli(say=print)
        time.sleep(2)
        if ini_ecran:
            restaurer_ecran(say=print)
        restaurer(say=print)
    print("Résultat de la capture :", res)
    ff = chemin_ffmpeg()
    if not res:
        raise SystemExit("Aucune vidéo capturée.")
    video = dest / Path(res["fichier"]).name
    r = subprocess.run([ff, "-hide_banner", "-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, encoding="utf-8", errors="replace")
    print("Son de la vidéo :", "; ".join(l.split("] ", 1)[-1] for l in r.stderr.splitlines() if "_volume" in l))
    if fuite:
        import numpy as np
        x, _ = read_wav(fuite.wav)
        crete = float(np.abs(x).max()) if len(x) else 0.0
        print(f"Enceintes pendant la capture : crête {20 * np.log10(max(crete, 1e-6)):.1f} dBFS "
              "(très bas = iRacing ne passait pas par les enceintes ; une musique en cours compterait)")
        fuite.wav.unlink(missing_ok=True)
    print("Sortie par défaut inchangée :", lister_sorties()[1] == defaut_avant)
    print("Note de remise restante :", lire_etat() is not None)


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--remettre", action="store_true")
    g.add_argument("--gardien", type=int, help=argparse.SUPPRESS)
    g.add_argument("--attendre", type=int, help=argparse.SUPPRESS)
    g.add_argument("--essai", nargs="?", const="", default=None, metavar="REPLAY")
    a = p.parse_args(argv)
    if a.essai is not None:
        return _essai(a.essai or None)
    if a.gardien or a.attendre:
        return _attendre_et_rendre(a.gardien)
    if a.remettre:
        return _attendre_et_rendre()
    sorties, defaut = lister_sorties()
    for s in sorties:
        print(f"{s.nom}{'  (par défaut)' if s.id == defaut else ''}")
    choix = choisir_sortie(sorties, defaut, config().capture.sortie_son)
    print(f"Sortie virtuelle pour la capture : {choix.nom}" if choix
          else "Aucune sortie virtuelle : le son d'iRacing sortira dans les enceintes.")
    if doit_rendre(lire_etat()):
        print("Note : le simulateur est encore envoyé sur la sortie virtuelle ; il sera rendu "
              "à son prochain lancement (--remettre pour attendre et le faire maintenant).")


if __name__ == "__main__":
    main()
