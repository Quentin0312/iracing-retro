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
   sortie par le réglage par application de Windows ;
3. iretro.enregistreur_son enregistre cette sortie pendant chaque capture, et le son est
   remis dans le clip, recalé sur l'image ;
4. avant de fermer le simulateur, `lacher` le rend à la sortie par défaut.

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
from dataclasses import dataclass
from pathlib import Path

from .config import config
from .common import DATA_DIR
from .filet import lancer_gardien, pid_vivant, reparer_runonce, runonce

SIM_EXE = "iRacingSim64DX11.exe"
# Noms des sorties virtuelles reconnues, par ordre de préférence. IRETRO_SORTIE_SON
# (morceau du nom) permet d'en imposer une autre.
SORTIES_VIRTUELLES = (r"^CABLE Input", r"VB-Audio Virtual Cable", r"Virtual Audio Cable")
RUNONCE_NOM = "iRetroRemettreSon"


@dataclass(frozen=True)
class Sortie:
    id: str        # id Windows : {0.0.0.00000000}.{guid}
    nom: str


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
    """None : rien de noté. {"sortie_id", "sortie", "impose"} sinon ({} si illisible)."""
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
def lister_sorties() -> tuple[list[Sortie], str | None]:
    """(sorties audio actives, id de la sortie par défaut)."""
    if sys.platform != "win32":
        return [], None
    import comtypes
    from pycaw.constants import CLSID_MMDeviceEnumerator
    from pycaw.pycaw import IMMDeviceEnumerator
    from pycaw.utils import AudioUtilities
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator,
                                     comtypes.CLSCTX_INPROC_SERVER)
    try:
        defaut = enum.GetDefaultAudioEndpoint(0, 0).GetId()  # eRender, eConsole
    except comtypes.COMError:
        defaut = None
    coll = enum.EnumAudioEndpoints(0, 1)  # eRender, DEVICE_STATE_ACTIVE
    sorties = []
    for i in range(coll.GetCount()):
        try:
            d = AudioUtilities.CreateDevice(coll.Item(i))
            sorties.append(Sortie(d.id, d.FriendlyName or ""))
        except Exception:  # noqa: BLE001
            continue
    return sorties, defaut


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
    """Rend le simulateur `pid` à la sortie par défaut et efface la note. True si fait."""
    from . import routage_audio
    try:
        routage_audio.imposer(pid, "")
        if routage_audio.lire(pid):
            return False
    except OSError:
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


class _Routeur(threading.Thread):
    """Pendant la chaîne : dès que le simulateur a une session audio, il part sur la sortie."""

    def __init__(self, sortie: Sortie, say):
        super().__init__(daemon=True, name="routeur-son")
        self.sortie, self.say = sortie, say
        self.arret = threading.Event()
        self.pid = None
        self.erreur = None

    def run(self):
        from . import routage_audio
        _com_ici()
        verifie = 0.0
        while not self.arret.is_set():
            pid = sim_pid()
            if pid and pid == self.pid and time.time() - verifie > 2.0:
                verifie = time.time()            # toujours en place ? (sinon on le repose)
                try:
                    if routage_audio.lire(pid) != self.sortie.id:
                        self.pid = None
                except OSError:
                    pass
            if pid and pid != self.pid and routage_audio.a_une_session(pid):
                try:
                    _ecrire_etat({"sortie_id": self.sortie.id, "sortie": self.sortie.nom, "impose": True,
                                  "chaine_pid": os.getpid()})
                    routage_audio.imposer(pid, self.sortie.id)
                    self.pid = pid
                    self.say(f"Son : simulateur envoyé sur « {self.sortie.nom} ».")
                except OSError as e:
                    self.erreur = e
                    time.sleep(1.0)
            self.arret.wait(0.2)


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
        _routeur.arret.set()
        _routeur.join(3)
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
        say("Son : simulateur rendu à la sortie par défaut.")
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
    from .capture_clips import capture_clip
    from .common import data_dir, player_car
    from .enregistreur_son import Enregistreur, read_wav
    from .fermeture import fermer_iracing, instantane
    from .launch_replay import open_replay
    from .scan_replay import race_session_num, seek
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
        sn = race_session_num(ir)
        seek(ir, sn, 0)
        t0 = float(ir["SessionTime"] or 0)
        from datetime import datetime
        clip = {"id": f"essai-{datetime.now():%Y%m%d-%H%M%S}", "start_s": t0 + 150, "end_s": t0 + 160, "duration_s": 10,
                "camera_plan": [{"from_s": t0 + 150, "to_s": t0 + 160, "group": "Chase"}]}
        voiture = str(player_car(ir).get("car_number"))
        ir.replay_set_play_speed(1)
        time.sleep(2)
        print("Sessions audio (sortie, programme, crête) :", sessions_par_sortie())
        # En parallèle : ce que joue la sortie par défaut (= les enceintes), pour vérifier
        # qu'iRacing n'y passe pas.
        with Enregistreur(None, dest / "enceintes.wav") as enceintes:
            res = capture_clip(ir, clip, sn, voiture, dest, son=sortie.nom)
        fuite = enceintes.prise
    finally:
        from .fenetres_ui import liberer, remettre_appli
        lacher(say=print)
        fermer_iracing(avant, ir, say=print, avant_appli=liberer)
        remettre_appli(say=print)
        time.sleep(2)
        if ini_ecran:
            restaurer_ecran(say=print)
        restaurer(say=print)
    print("Résultat de la capture :", res)
    ff = config().outils.ffmpeg or "ffmpeg"
    if not res:
        raise SystemExit("Pas de clip capturé.")
    video = dest / res["fichier"]
    r = subprocess.run([ff, "-hide_banner", "-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    print("Son du clip :", "; ".join(l.split("] ", 1)[-1] for l in r.stderr.splitlines() if "_volume" in l))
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
