"""Affichage d'iRacing pendant la capture : sur un écran virtuel 16/9, en fond.

Brique indépendante : elle ne fait que régler les fichiers ini d'iRacing avant le
lancement du simulateur, puis les remettre tels quels une fois iRacing fermé.

Avec un écran virtuel (pilote « Virtual Display Driver », par ex. 1920x1080 posé à
droite de l'écran principal), iRacing s'ouvre en fenêtre sans bordure sur cet écran
invisible : la capture native sort en 16/9 et le PC reste utilisable pendant ce temps
(le pilotage passe par le SDK, iRacing n'a pas besoin du focus ; essai du 19/12 :
1080p60 sans saccade, replay au rythme réel).

L'écran virtuel n'existe que pendant le filmage (demande de Quentin du 22/12 : un écran de plus en
permanence n'est pas propre, et peut coûter des images par seconde en VR). `preparer` le rattache au bureau
de Windows, à droite des vrais écrans et dans la résolution réglée ([capture] resolution : 1080, 1440 ou
2160) ; `restaurer` le retire. Le pilote reste installé. Un vrai écran n'est jamais changé. Si une taille
manque au pilote (vdd_settings.xml, voir README), le 1080p sert, avec un message.

Sans écran virtuel, l'affichage n'est pas touché : iRacing garde les réglages de Quentin.

Dans tous les cas, la capture vidéo d'iRacing est activée le temps du traitement
(app.ini, vidCaptureEnable) : désactivée, le simulateur ne charge pas son module de
capture et aucune vidéo ne sort. Le réglage d'origine est remis avec les autres.

Les ini sont lus par le simulateur à son lancement et réécrits à sa fermeture :
il faut donc appliquer avant `open_replay` et restaurer après `fermer_iracing`.
Une copie d'origine est gardée dans iRacingRetro/etat/ini-origine/ tant que la
chaîne tourne. Si la chaîne est tuée ou le PC coupé, un gardien et une entrée RunOnce
(iretro.filet) remettent les ini et retirent l'écran virtuel, une fois le simulateur fermé.

Usage :
  python -m iretro.ecran_capture             liste les écrans (diagnostic)
  python -m iretro.ecran_capture --essai     sans iRacing : l'écran virtuel apparaît dans chaque résolution, puis est retiré
  python -m iretro.ecran_capture --retirer   remet les ini et retire l'écran virtuel tout de suite
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from .common import DATA_DIR
from .config import RESOLUTIONS, config
from .filet import lancer_gardien, pid_vivant, reparer_runonce, runonce
from .ini_iracing import modifier_ini  # noqa: F401 (utilisé ici et par les tests)

IRACING_DOCS = config().dossiers.iracing
RENDERER_INI = "rendererDX11Monitor.ini"
APP_INI = "app.ini"
INI_FILES = (RENDERER_INI, APP_INI)

# app.ini [Video] videoImgSize : taille maximale de la capture native. D'après le commentaire d'iRacing
# dans app.ini : 0 = auto, 1 = 1920x1080, 2 = 1280x720, 3 = 854x480. Au-dessus du 1080p, il n'y a donc
# que « auto », qui doit suivre la taille de la fenêtre.
VIDEO_IMG_SIZE = {(1920, 1080): "1", (1280, 720): "2"}
VIDEO_IMG_AUTO = "0"
# app.ini [Video] videoFramerate : 0 = 60 i/s, 1 = 30 i/s. La capture native
# encode vers 75 Mbit/s en 1080p60 (1,1 Go pour 2 min). 60 i/s choisi par
# Quentin le 19/12 (vibreurs, rebonds) ; le poids est réglé par une
# recompression après coup, pas ici.
VIDEO_FRAMERATE = {60: "0", 30: "1"}
# app.ini [Video] vidCaptureEnable : 0 = iRacing ne charge pas son module de capture vidéo.
CAPTURE_ACTIVE = {"vidCaptureEnable": "1"}
IMAGES_PAR_S = config().capture.images_par_s   # réglable : [capture] images_par_s


@dataclass(frozen=True)
class Ecran:
    x: int
    y: int
    largeur: int
    hauteur: int
    principal: bool
    nom: str = ""
    virtuel: bool = False      # écran du pilote « Virtual Display Driver »

    @property
    def est_16_9(self) -> bool:
        return self.largeur * 9 == self.hauteur * 16


# ---------- fonctions pures (testées sans Windows) ----------
def choisir_ecran(ecrans: list[Ecran]) -> Ecran | None:
    """L'écran où envoyer iRacing : un écran secondaire en 16/9, le virtuel d'abord, sinon le plus grand.
    None s'il n'y en a pas (on ne change alors rien)."""
    candidats = [e for e in ecrans if not e.principal and e.est_16_9]
    return max(candidats, key=lambda e: (e.virtuel, e.largeur * e.hauteur), default=None)


def choisir_mode(modes: list[tuple[int, int, int]], hauteur: int) -> tuple[int, int, int] | None:
    """Le mode 16/9 (largeur, hauteur, Hz) de cette hauteur, au plus près de 60 Hz ; None s'il n'y en a pas."""
    largeur = hauteur * 16 // 9
    return min((m for m in modes if m[:2] == (largeur, hauteur)), key=lambda m: (abs(m[2] - 60), m[2]), default=None)


def reglages(ecran: Ecran | None, images_par_s: int = IMAGES_PAR_S) -> dict[str, tuple[str, dict[str, str]]]:
    """Les valeurs à écrire, par fichier : (section, {clé: valeur}). Sans écran virtuel, seulement
    la capture vidéo activée."""
    if ecran is None:
        return {APP_INI: ("Video", dict(CAPTURE_ACTIVE))}
    video = {**CAPTURE_ACTIVE, "videoFramerate": VIDEO_FRAMERATE[images_par_s]}
    video["videoImgSize"] = VIDEO_IMG_SIZE.get((ecran.largeur, ecran.hauteur), VIDEO_IMG_AUTO)
    return {
        RENDERER_INI: ("Display", {
            "fullScreen": "0", "border": "0", "windowedMaximized": "0",
            "windowedXPos": str(ecran.x), "windowedYPos": str(ecran.y),
            "windowedWidth": str(ecran.largeur), "windowedHeight": str(ecran.hauteur),
        }),
        APP_INI: ("Video", video),
    }


# ---------- écrans (Windows) ----------
class DEVMODEW(ctypes.Structure):
    """Structure de Windows, version écran (220 octets)."""
    _fields_ = [("dmDeviceName", ctypes.c_uint16 * 32), ("dmSpecVersion", ctypes.c_uint16),
                ("dmDriverVersion", ctypes.c_uint16), ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16),
                ("dmFields", ctypes.c_uint32), ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32), ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_int16), ("dmDuplex", ctypes.c_int16), ("dmYResolution", ctypes.c_int16),
                ("dmTTOption", ctypes.c_int16), ("dmCollate", ctypes.c_int16), ("dmFormName", ctypes.c_uint16 * 32),
                ("dmLogPixels", ctypes.c_uint16), ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32), ("dmReserve", ctypes.c_uint32 * 8)]


# DM_POSITION | DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY
DM_PLACE_ET_TAILLE = 0x00000020 | 0x00080000 | 0x00100000 | 0x00400000
CDS_NOTER = 0x00000001 | 0x10000000     # CDS_UPDATEREGISTRY | CDS_NORESET : noté, puis appliqué d'un coup
DELAI_ECRAN_S = 10.0                    # Windows met un instant à faire apparaître ou disparaître un écran
NOM_PILOTE = "virtual display"          # « Virtual Display Driver »


def lister_virtuels() -> list[str]:
    """Les noms (\\\\.\\DISPLAYn) des écrans du pilote virtuel, rattachés au bureau ou non."""
    if sys.platform != "win32":
        return []
    from ctypes import wintypes

    class DISPLAY_DEVICEW(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32), ("DeviceString", wintypes.WCHAR * 128),
                    ("StateFlags", wintypes.DWORD), ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]
    noms, i = [], 0
    while True:
        d = DISPLAY_DEVICEW()
        d.cb = ctypes.sizeof(d)
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(d), 0):
            return noms
        if NOM_PILOTE in d.DeviceString.lower():
            noms.append(d.DeviceName)
        i += 1


def lister_modes(nom: str) -> list[tuple[int, int, int]]:
    """Les modes (largeur, hauteur, Hz) que propose l'écran `nom`."""
    if sys.platform != "win32":
        return []
    modes, i, dm = set(), 0, DEVMODEW()
    dm.dmSize = ctypes.sizeof(dm)
    while ctypes.windll.user32.EnumDisplaySettingsW(nom, i, ctypes.byref(dm)):
        modes.add((dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency))
        i += 1
    return sorted(modes)


def changer_mode(nom: str, mode: tuple[int, int, int], x: int = 0, y: int = 0) -> bool:
    """Rattache l'écran `nom` au bureau dans ce mode (largeur, hauteur, Hz) et à cette place ; un mode
    (0, 0, 0) l'en retire. Fonction de Windows pour l'utilisateur courant : pas de fenêtre administrateur."""
    if sys.platform != "win32":
        return False
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(dm)
    dm.dmFields = DM_PLACE_ET_TAILLE
    dm.dmPositionX, dm.dmPositionY = x, y
    dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency = mode
    changer = ctypes.windll.user32.ChangeDisplaySettingsExW
    return changer(nom, ctypes.byref(dm), None, CDS_NOTER, None) == 0 and changer(None, None, None, 0, None) == 0


def lister_ecrans() -> list[Ecran]:
    if sys.platform != "win32":
        return []
    from ctypes import wintypes

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                    ("szDevice", wintypes.WCHAR * 32)]

    user32 = ctypes.windll.user32
    try:
        user32.SetProcessDPIAware()  # vraies tailles en pixels, pas mises à l'échelle
    except Exception:  # noqa: BLE001
        pass
    virtuels = lister_virtuels()
    ecrans: list[Ecran] = []
    MonitorEnumProc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                         ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def rappel(hmon, _hdc, _rect, _data):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            ecrans.append(Ecran(r.left, r.top, r.right - r.left, r.bottom - r.top,
                                bool(info.dwFlags & 1), info.szDevice, info.szDevice in virtuels))
        return 1

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(rappel), 0)
    return ecrans


# ---------- application / restauration ----------
def _sauvegarde_dir() -> Path:
    return DATA_DIR / "etat" / "ini-origine"


RUNONCE_ECRAN = "iRacingRetroEcran"


class EcranVirtuelAbsent(RuntimeError):
    """Le pilote est là mais son écran n'apparaît pas : filmer s'ouvrirait en plein sur l'écran de Quentin."""


def _attendre(condition, delai_s: float = DELAI_ECRAN_S):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois le délai passé."""
    fin = time.monotonic() + delai_s
    while not (valeur := condition()) and time.monotonic() < fin:
        time.sleep(0.25)
    return valeur


def poser_ecran(hauteur: int, say=print) -> Ecran | None:
    """Fait apparaître l'écran virtuel dans cette résolution, à droite des vrais écrans. None sans pilote
    virtuel ; EcranVirtuelAbsent si le pilote est là mais que son écran ne vient pas."""
    noms = lister_virtuels()
    if not noms:
        return None
    ecrans = lister_ecrans()
    presents = {e.nom: e for e in ecrans if e.virtuel}
    deja = next((e for e in presents.values() if e.est_16_9 and e.hauteur == hauteur), None)
    if deja:
        return deja
    vrais = [e for e in ecrans if not e.virtuel]
    x = max((e.x + e.largeur for e in vrais), default=0)
    y = next((e.y for e in vrais if e.x + e.largeur == x), 0)      # collé au dernier, bords hauts alignés
    noms.sort(key=lambda n: n not in presents)
    for h in dict.fromkeys((hauteur, 1080)):
        if h != hauteur:
            say(f"L'écran virtuel ne passe pas en {hauteur * 16 // 9}x{hauteur} (taille à ajouter dans "
                "vdd_settings.xml ?) : essai en 1920x1080.")
        for nom in noms:
            modes = lister_modes(nom)
            mode = choisir_mode(modes, h) if modes else (h * 16 // 9, h, 60)   # retiré, il peut ne rien annoncer
            if mode and changer_mode(nom, mode, x, y):
                vu = _attendre(lambda nom=nom: next((e for e in lister_ecrans() if e.nom == nom), None))
                if vu:               # taille du mode, en vrais pixels : Windows peut appliquer une mise à l'échelle
                    return replace(vu, largeur=mode[0], hauteur=mode[1])
    reste = choisir_ecran([e for e in lister_ecrans() if e.virtuel])
    if reste:
        return reste
    raise EcranVirtuelAbsent("L'écran virtuel n'apparaît pas : rien n'est filmé (le pilote Virtual Display Driver "
                             "est-il activé ?).")


def retirer_ecran(say=print) -> bool:
    """Retire l'écran virtuel du bureau de Windows. True s'il n'y en a plus."""
    presents = [e.nom for e in lister_ecrans() if e.virtuel]
    if not presents:
        return True
    for nom in presents:
        changer_mode(nom, (0, 0, 0))
    if _attendre(lambda: not any(e.virtuel for e in lister_ecrans())):
        say("Écran virtuel retiré.")
        return True
    say("L'écran virtuel n'a pas pu être retiré : nouvel essai à la prochaine ouverture de session.")
    return False


def _note() -> Path:
    """Écran virtuel et ini à remettre : {"pid": chaîne en cours}. Écrite avant de toucher à quoi que ce soit."""
    return DATA_DIR / "etat" / "ecran-capture.json"


def _chaine() -> int | None:
    """La chaîne qui a pris l'écran ; 0 si la note est illisible, None s'il n'y a rien à remettre."""
    try:
        return int(json.loads(_note().read_text(encoding="utf-8"))["pid"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def _poser_filet(say=print) -> None:
    _note().parent.mkdir(parents=True, exist_ok=True)
    _note().write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
    runonce(RUNONCE_ECRAN, "ecran_capture", ["--remettre"], True)    # PC coupé net
    lancer_gardien("ecran_capture", ["--gardien"], say)              # chaîne tuée


def _finir_ecran(say=print) -> bool:
    """Retire l'écran virtuel si la chaîne l'avait pris, puis enlève le filet. True s'il y avait à faire."""
    if _chaine() is None:
        return False
    if retirer_ecran(say):
        _note().unlink(missing_ok=True)
        runonce(RUNONCE_ECRAN, "ecran_capture", ["--remettre"], False)
    return True


def reparer_filet(say=print) -> None:
    """Entrée RunOnce de l'écran laissée par une chaîne tuée net, dont le script a disparu."""
    fait = reparer_runonce(RUNONCE_ECRAN, "ecran_capture", ["--remettre"], _chaine() is not None)
    if fait:
        say(f"Écran virtuel : remise à l'ouverture de session {fait}.")


def _attendre_puis_remettre(pid: int | None = None) -> None:
    """Gardien (pid : sa chaîne) ou RunOnce : attend la fin de la chaîne puis la fermeture du simulateur, dont
    la fenêtre passerait sinon sur l'écran de Quentin. Ne touche à rien si une autre chaîne a pris la suite."""
    from .fermeture import SIM_EXE
    from .launch_replay import process_running

    def a_moi() -> bool:
        chaine = _chaine()
        return chaine is not None and (pid is None or chaine == pid)
    while pid and a_moi() and pid_vivant(pid):
        time.sleep(2.0)
    while a_moi() and process_running(SIM_EXE):
        time.sleep(5.0)
    if a_moi():
        restaurer(say=lambda _m: None)


def restaurer(dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Remet les ini d'origine s'il en reste une copie, et retire l'écran virtuel. Simulateur fermé.
    True si quelque chose a été remis."""
    ini = _remettre_ini(dossier_iracing, say)
    return _finir_ecran(say) or ini


def _remettre_ini(dossier_iracing: Path, say=print) -> bool:
    sauv = _sauvegarde_dir()
    copies = [sauv / n for n in INI_FILES if (sauv / n).exists()]
    if not copies:
        return False
    for c in copies:
        shutil.copy2(c, dossier_iracing / c.name)
    for c in copies:
        c.unlink()
    say("Réglages d'affichage et de capture d'iRacing remis comme avant.")
    return True


def appliquer(ecran: Ecran | None, dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Sauvegarde les ini puis y écrit le placement sur `ecran` (None : l'affichage reste celui de
    Quentin) et la capture vidéo activée. À appeler simulateur fermé. False si rien n'a changé."""
    _remettre_ini(dossier_iracing, say)  # traitement précédent interrompu : repartir de l'origine
    voulus = reglages(ecran)
    fichiers = {n: dossier_iracing / n for n in voulus}
    if not all(p.exists() for p in fichiers.values()):
        say("Fichiers de réglages d'iRacing introuvables : affichage inchangé.")
        return False
    nouveaux = {}
    for nom, (section, valeurs) in voulus.items():
        texte = fichiers[nom].read_bytes().decode("utf-8", errors="surrogateescape")
        nouveau = modifier_ini(texte, section, valeurs)
        if nouveau != texte:
            nouveaux[nom] = nouveau
    if ecran is None and not nouveaux:
        return False                 # capture déjà activée : rien à changer ni à remettre
    sauv = _sauvegarde_dir()
    sauv.mkdir(parents=True, exist_ok=True)
    for p in fichiers.values():
        shutil.copy2(p, sauv / p.name)
    for nom, nouveau in nouveaux.items():
        fichiers[nom].write_bytes(nouveau.encode("utf-8", errors="surrogateescape"))
    if ecran is None:
        say("Capture vidéo d'iRacing activée le temps du traitement.")
        return True
    say(f"iRacing s'ouvrira en fond sur l'écran virtuel {ecran.largeur}x{ecran.hauteur} "
        f"(position {ecran.x},{ecran.y}), capture en {IMAGES_PAR_S} i/s.")
    return True


def preparer(mode: str = "auto", sim_deja_ouvert: bool = False, say=print, resolution: int | None = None) -> bool:
    """Point d'entrée de la chaîne. mode : « auto » (écran virtuel s'il y en a un) ou « principal »
    (affichage inchangé). resolution : hauteur filmée (défaut : le réglage). La capture vidéo est activée
    dans les deux cas. True si quelque chose a changé : appeler `restaurer` une fois iRacing fermé."""
    if sim_deja_ouvert:
        say("Simulateur déjà ouvert : il garde son affichage actuel.")
        return False
    if mode == "principal":
        _finir_ecran(say)            # écran laissé par un traitement interrompu
    _poser_filet(say)
    change = False
    try:
        ecran = None
        if mode != "principal":
            ecran = poser_ecran(resolution or config().capture.resolution, say) or choisir_ecran(lister_ecrans())
            if ecran is None:
                say("Pas d'écran virtuel 16/9 : capture sur l'écran principal, affichage inchangé.")
        change = appliquer(ecran, say=say)
    finally:
        if not change:               # rien à remettre plus tard, ou échec : l'écran ne reste pas
            _finir_ecran(say)
    return change


def essai(say=print) -> bool:
    """Sans iRacing : l'écran virtuel apparaît dans chaque résolution puis disparaît, et les vrais écrans
    n'ont pas bougé. True si tout est bon."""
    if not lister_virtuels():
        say("Pas d'écran virtuel : rien à essayer.")
        return False
    avant = [e for e in lister_ecrans() if not e.virtuel]
    bon = True
    _poser_filet(say)
    try:
        for h in RESOLUTIONS:
            t0 = time.monotonic()
            ecran = poser_ecran(h, say)
            juste = ecran.hauteur == h
            bon = bon and juste
            say(f"{h} : {ecran.largeur}x{ecran.hauteur} en {ecran.x},{ecran.y}, {time.monotonic() - t0:.1f} s"
                f"{'' if juste else ' : RATÉ'}")
    except EcranVirtuelAbsent as e:
        say(str(e))
        bon = False
    finally:
        _finir_ecran(say)
    apres = lister_ecrans()
    if apres != avant:
        say(f"Écrans changés : {avant} puis {apres}")
    return bon and apres == avant


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Écran virtuel du filmage.")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--essai", action="store_true", help="faire apparaître l'écran dans chaque résolution, puis le retirer")
    g.add_argument("--retirer", action="store_true", help="remettre les ini et retirer l'écran virtuel tout de suite")
    g.add_argument("--remettre", action="store_true", help="comme --retirer, une fois le simulateur fermé (RunOnce)")
    g.add_argument("--gardien", type=int, metavar="PID", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.gardien or a.remettre:
        _attendre_puis_remettre(a.gardien)
        return 0
    if a.essai:
        return 0 if essai() else 1
    if a.retirer:
        restaurer()
        return 0 if retirer_ecran() else 1
    ecrans = lister_ecrans()
    for e in ecrans:
        print(f"{e.nom or '?'} : {e.largeur}x{e.hauteur} en {e.x},{e.y}"
              f"{' (principal)' if e.principal else ''}{' (virtuel)' if e.virtuel else ''}")
    for nom in lister_virtuels():
        tailles = sorted({m[:2] for m in lister_modes(nom)})
        print(f"Écran virtuel {nom}, {'présent' if any(e.nom == nom for e in ecrans) else 'retiré'} : "
              f"{', '.join(f'{w}x{h}' for w, h in tailles) or 'aucune taille annoncée'}")
    print(f"Résolution réglée : {config().capture.resolution}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
