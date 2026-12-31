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
de Windows en 1920x1080, à droite des vrais écrans ; `restaurer` le retire. Le pilote reste installé. Un
vrai écran n'est jamais changé. S'il en reste un d'une ancienne version, l'appli le retire à son lancement
(`retirer_reste`). Tant qu'il est là, la souris est tenue sur les vrais écrans (iretro.souris).

Sans écran virtuel, l'affichage n'est pas touché : iRacing garde les réglages de Quentin.

Dans tous les cas, la capture vidéo d'iRacing est activée le temps du traitement
(app.ini, vidCaptureEnable) : désactivée, le simulateur ne charge pas son module de
capture et aucune vidéo ne sort. Le réglage d'origine est remis avec les autres, comme les réglages
de jeu qui gêneraient le filmage (iretro.depart_sim).

iRacing a un ini d'affichage par mode (écran, VR) et lit celui du dernier choisi : ils sont tous réglés.
Les ini sont lus par le simulateur à son lancement et réécrits à sa fermeture :
il faut donc appliquer avant `open_replay` et restaurer après `fermer_iracing`.
Une copie d'origine est gardée dans iRacingRetro/etat/ini-origine/ tant que la
chaîne tourne. Si la chaîne est tuée ou le PC coupé, un gardien et une entrée RunOnce
(iretro.filet) remettent les ini et retirent l'écran virtuel, une fois le simulateur fermé.
Si l'ini d'origine place la fenêtre là où il n'y a plus d'écran, elle est ramenée sur l'écran principal.

Usage :
  python -m iretro.ecran_capture             liste les écrans (diagnostic)
  python -m iretro.ecran_capture --essai     sans iRacing : l'écran virtuel apparaît, puis est retiré
  python -m iretro.ecran_capture --retirer   remet les ini et retire l'écran virtuel tout de suite
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from . import depart_sim, souris
from .awake import press_unassigned_key, someone_here
from .common import DATA_DIR
from .config import config
from .filet import lancer_gardien, pid_vivant, reparer_runonce, runonce
from .formats import write_bytes_atomic
from .ini_iracing import lire_section, modifier_ini  # noqa: F401 (utilisé ici et par les tests)

IRACING_DOCS = config().dossiers.iracing
RENDERER_INI = "rendererDX11Monitor.ini"
APP_INI = "app.ini"
AUTRES_MODES = "rendererDX11*.ini"      # un ini d'affichage par mode (VR : OpenXR…), lu selon le dernier choisi
HAUTEUR = 1080               # l'écran virtuel est en 1920x1080

# app.ini [Video] videoImgSize : taille de la capture native.
VIDEO_IMG_SIZE = {(1920, 1080): "1", (1280, 720): "2"}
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
    """L'écran où envoyer iRacing : le virtuel, principal si les vrais sont éteints ou débranchés, sinon le plus grand
    des écrans secondaires en 16/9. None s'il n'y en a pas (on ne change alors rien)."""
    candidats = [e for e in ecrans if (e.virtuel or not e.principal) and e.est_16_9]
    return max(candidats, key=lambda e: (e.virtuel, e.largeur * e.hauteur), default=None)


def choisir_mode(modes: list[tuple[int, int, int]], hauteur: int = HAUTEUR) -> tuple[int, int, int] | None:
    """Le mode 16/9 (largeur, hauteur, Hz) de cette hauteur, à défaut le plus proche, au plus près de 60 Hz ;
    None si l'écran n'a rien en 16/9."""
    larges = [m for m in modes if m[0] * 9 == m[1] * 16]
    return min(larges, key=lambda m: (abs(m[1] - hauteur), abs(m[2] - 60), m[2]), default=None)


def reglages(ecran: Ecran | None, images_par_s: int = IMAGES_PAR_S) -> dict[str, tuple[str, dict[str, str]]]:
    """Les valeurs à écrire, par fichier : (section, {clé: valeur}). Sans écran virtuel, seulement
    la capture vidéo activée."""
    if ecran is None:
        return {APP_INI: ("Video", dict(CAPTURE_ACTIVE))}
    video = {**CAPTURE_ACTIVE, "videoFramerate": VIDEO_FRAMERATE[images_par_s]}
    taille = VIDEO_IMG_SIZE.get((ecran.largeur, ecran.hauteur))
    if taille:
        video["videoImgSize"] = taille
    return {
        RENDERER_INI: ("Display", {
            "fullScreen": "0", "border": "0", "windowedMaximized": "0",
            "windowedXPos": str(ecran.x), "windowedYPos": str(ecran.y),
            "windowedWidth": str(ecran.largeur), "windowedHeight": str(ecran.hauteur),
        }),
        APP_INI: ("Video", video),
    }


BORDURE = (16, 39)           # cadre et barre de titre d'une fenêtre de Windows : la taille notée est sans eux


def fenetre_ramenee(texte: str, ecrans: list[Ecran]) -> str:
    """L'ini d'affichage, fenêtre ramenée sur l'écran principal si sa position n'est sur aucun de ces écrans
    (elle s'ouvrirait hors de vue). Une position visible, ou illisible, ne change rien."""
    principal = next((e for e in ecrans if e.principal), None)
    section = lire_section(texte, "Display")
    try:
        x, y, largeur, hauteur = (int(section[k]) for k in
                                  ("windowedXPos", "windowedYPos", "windowedWidth", "windowedHeight"))
    except (KeyError, ValueError):
        return texte
    visible = any(x < e.x + e.largeur and e.x < x + largeur and y < e.y + e.hauteur and e.y < y + hauteur
                  for e in ecrans)
    if principal is None or visible:
        return texte
    return modifier_ini(texte, "Display", {
        "border": "1", "windowedXPos": str(principal.x), "windowedYPos": str(principal.y),
        "windowedWidth": str(principal.largeur - BORDURE[0]),
        "windowedHeight": str(principal.hauteur - BORDURE[1])})


def inis_d_affichage(dossier_iracing: Path) -> list[Path]:
    """Les ini qui placent la fenêtre du simulateur, celui de l'écran d'abord. iRacing s'ouvre dans le dernier mode
    choisi : après une course en VR, un replay lit celui de la VR (essai du 24/12)."""
    autres = (p for p in sorted(dossier_iracing.glob(AUTRES_MODES)) if p.name != RENDERER_INI
              and "windowedXPos" in lire_section(p.read_bytes().decode("utf-8", errors="surrogateescape"), "Display"))
    return [dossier_iracing / RENDERER_INI, *autres]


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
NOM_PILOTE = "virtual display driver"   # nom exact : jamais l'écran virtuel d'un autre logiciel (Parsec…)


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
        if d.DeviceString.strip().lower() == NOM_PILOTE:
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


ESSAIS_GARDIEN = 24          # environ 2 min : un ini verrouillé par un antivirus finit par se libérer
RUNONCE_ECRAN = "iRacingRetroEcran"


class EcranOccupe(RuntimeError):
    """Un filmage ou le simulateur se sert de l'écran virtuel : un essai n'y touche pas."""


CODE_SANS_ECRAN = 4          # code de retro : l'écran virtuel n'est pas venu, la course n'y est pour rien
CALME_S, CALME_MAX_S = 6.0, 30.0        # un écran rallumé met quelques secondes à revenir dans Windows


def rallumer() -> None:
    """Rallume les écrans endormis, et attend qu'ils soient tous revenus : certains quittent le bureau de Windows en
    s'éteignant, et leur retour déplacerait l'écran virtuel, posé à leur droite."""
    dormaient = not someone_here()
    press_unassigned_key()
    debut = depuis = time.monotonic()
    vus = lister_ecrans()
    while dormaient and (t := time.monotonic()) - depuis < CALME_S and t - debut < CALME_MAX_S:
        time.sleep(0.5)
        if (ecrans := lister_ecrans()) != vus:
            vus, depuis = ecrans, time.monotonic()


class EcranVirtuelAbsent(RuntimeError):
    """Le pilote est là mais son écran n'apparaît pas : filmer s'ouvrirait en plein sur l'écran de Quentin."""


def _attendre(condition, delai_s: float = DELAI_ECRAN_S):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois le délai passé."""
    fin = time.monotonic() + delai_s
    while not (valeur := condition()) and time.monotonic() < fin:
        time.sleep(0.25)
    return valeur


def poser_ecran(say=print) -> Ecran | None:
    """Fait apparaître l'écran virtuel en 1920x1080, à droite des vrais écrans. None sans pilote
    virtuel ; EcranVirtuelAbsent si le pilote est là mais que son écran ne vient pas."""
    noms = lister_virtuels()
    if not noms:
        return None
    ecrans = lister_ecrans()
    presents = {e.nom: e for e in ecrans if e.virtuel}
    deja = next((e for e in presents.values() if e.est_16_9 and e.hauteur == HAUTEUR), None)
    if deja:
        return deja
    vrais = [e for e in ecrans if not e.virtuel]
    x = max((e.x + e.largeur for e in vrais), default=0)
    y = next((e.y for e in vrais if e.x + e.largeur == x), 0)      # collé au dernier, bords hauts alignés
    noms.sort(key=lambda n: n not in presents)
    for nom in noms:
        modes = lister_modes(nom)
        # Retiré, l'écran peut ne rien annoncer : la taille voulue est alors demandée telle quelle.
        mode = choisir_mode(modes) if modes else (HAUTEUR * 16 // 9, HAUTEUR, 60)
        if mode and changer_mode(nom, mode, x, y):
            vu = _attendre(lambda nom=nom: next((e for e in lister_ecrans() if e.nom == nom), None))
            if vu:                   # taille du mode, en vrais pixels : Windows peut appliquer une mise à l'échelle
                return replace(vu, largeur=mode[0], hauteur=mode[1])
    reste = choisir_ecran([e for e in lister_ecrans() if e.virtuel])
    if reste:
        return reste
    raise EcranVirtuelAbsent("L'écran virtuel n'apparaît pas : rien n'est filmé (le pilote Virtual Display Driver "
                             "est-il activé ?).")


def retirer_ecran(say=print) -> bool:
    """Retire l'écran virtuel du bureau de Windows. True s'il n'y en a plus. Tous les écrans du pilote sont
    retirés, même pas encore visibles : un écran lent apparaîtrait après coup et resterait."""
    presents = [e.nom for e in lister_ecrans() if e.virtuel]
    for nom in lister_virtuels():
        changer_mode(nom, (0, 0, 0))
    if not _attendre(lambda: not any(e.virtuel for e in lister_ecrans())):
        say("L'écran virtuel n'a pas pu être retiré : nouvel essai plus tard.")
        return False
    if presents:
        say("Écran virtuel retiré.")
    return True


def simulateur_ouvert() -> bool:
    if sys.platform != "win32":
        return False
    from .fermeture import sim_ouvert
    return sim_ouvert()


def _note() -> Path:
    """Écran virtuel et ini à remettre : {"pid", "started"} de la chaîne. Écrite avant de toucher à quoi que ce soit."""
    return DATA_DIR / "etat" / "ecran-capture.json"


def _debut_processus(pid: int) -> float | None:
    """Quand le processus a démarré : Windows redonne le même numéro à un autre programme."""
    try:
        import psutil
        return round(psutil.Process(pid).create_time(), 1)
    except Exception:  # noqa: BLE001  (psutil absent, processus fini ou protégé)
        return None


def _lire_note() -> dict | None:
    """La note ; {} si elle est illisible, None s'il n'y a rien à remettre."""
    try:
        note = json.loads(_note().read_text(encoding="utf-8"))
        return note if isinstance(note, dict) and isinstance(note.get("pid"), int) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}


def _chaine_vivante(note: dict | None) -> bool:
    if not note or not pid_vivant(note["pid"]):
        return False
    return note.get("started") is None or note["started"] == _debut_processus(note["pid"])


def _runonce(actif: bool) -> None:
    runonce(RUNONCE_ECRAN, "ecran_capture", ["--remettre"], actif)


def _poser_filet(say=print) -> None:
    pid = os.getpid()
    _note().parent.mkdir(parents=True, exist_ok=True)
    _note().write_text(json.dumps({"pid": pid, "started": _debut_processus(pid)}), encoding="utf-8")
    _runonce(True)                                         # PC coupé net
    lancer_gardien("ecran_capture", ["--gardien"], say)    # chaîne tuée


def filmage_en_cours() -> bool:
    """Une autre chaîne, vivante, se sert de l'écran : ne pas le lui retirer."""
    note = _lire_note()
    return _chaine_vivante(note) and note["pid"] != os.getpid()


def reparer_filet(say=print) -> None:
    """Entrée RunOnce de l'écran laissée par une chaîne tuée net, dont le script a disparu."""
    fait = reparer_runonce(RUNONCE_ECRAN, "ecran_capture", ["--remettre"], _lire_note() is not None)
    if fait:
        say(f"Écran virtuel : remise à l'ouverture de session {fait}.")


def _attendre_puis_remettre(pid: int | None = None) -> None:
    """Gardien (pid : sa chaîne) ou RunOnce : attend la fin de la chaîne puis la fermeture du simulateur, et
    remet tout. Ne touche à rien si une autre chaîne a pris la suite : elle a son propre filet."""
    def a_moi() -> bool:
        note = _lire_note()
        if note is None:
            return False
        return note.get("pid", pid) == pid if pid else not _chaine_vivante(note)
    if pid is None and a_moi():
        _runonce(True)               # Windows l'oublie en la lançant : reposée tant que ce n'est pas fini
    while pid and a_moi() and _chaine_vivante(_lire_note() or {"pid": pid}):
        time.sleep(2.0)
    for _ in range(ESSAIS_GARDIEN):
        while a_moi() and simulateur_ouvert():
            time.sleep(5.0)
        if not a_moi():
            return
        restaurer(say=lambda _m: None)
        time.sleep(5.0)


def restaurer(dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Remet les ini d'origine s'il en reste une copie, et retire l'écran virtuel. True si quelque chose a été
    remis. Simulateur encore ouvert : rien ne bouge (sa fenêtre passerait sur l'écran de Quentin, et il
    réécrirait ses ini en se fermant) ; un gardien s'en charge à sa fermeture. Ce qui échoue reste noté : le
    gardien, puis l'ouverture de session suivante, réessaient."""
    note = _lire_note()
    if note is not None and not _attendre(lambda: not simulateur_ouvert()):
        say("iRacing est encore ouvert : écran virtuel et réglages remis à sa fermeture.")
        if note.get("pid") != os.getpid():       # le gardien de la chaîne morte a pu mourir avec elle
            _poser_filet(say)
        return False
    return _tout_remettre(dossier_iracing, say)


def _tout_remettre(dossier_iracing: Path, say=print) -> bool:
    """`restaurer`, simulateur fermé. Une chaîne qui prend la suite entre-temps garde sa note, son filet et ses ini."""
    souris.liberer()
    note = _lire_note()
    try:
        ini, reste = _remettre_ini(dossier_iracing, say), False
    except OSError as e:
        say(f"Réglages d'iRacing pas encore remis ({e}) : nouvel essai plus tard.")
        ini, reste = False, True
    if note is None:
        return ini
    parti = retirer_ecran(say)
    if _lire_note() != note:
        return True
    if parti and not reste and ramener_fenetre(dossier_iracing, say):
        _note().unlink(missing_ok=True)
        _runonce(False)
    else:
        _runonce(True)
    return True


def retirer_reste(say=print) -> bool:
    """Au lancement de l'appli : retire l'écran virtuel laissé par une ancienne version (il y restait en
    permanence) ou par un traitement mort. True s'il y avait quelque chose à remettre. Rien ne bouge pendant un
    filmage ou si le simulateur est ouvert, ni s'il n'y a pas d'écran virtuel : les ini ne sont alors pas lus."""
    note = _lire_note()
    if _chaine_vivante(note) or simulateur_ouvert():
        return False
    if note is None:
        if not any(e.virtuel for e in lister_ecrans()):
            return False
        # Échec ou coupure en route : fini au lancement suivant ou à l'ouverture de session. Note sans processus et
        # sans gardien : celui de l'appli vit des jours, il ferait croire à un filmage et gênerait une mise à jour.
        _note().parent.mkdir(parents=True, exist_ok=True)
        _note().write_text("{}", encoding="utf-8")
        _runonce(True)
    return _tout_remettre(IRACING_DOCS, say)


@contextmanager
def ecran_d_essai(say=print):
    """Pour un essai sans iRacing : l'écran virtuel (None sans pilote), retiré à la fin quoi qu'il arrive."""
    if filmage_en_cours() or simulateur_ouvert():
        raise EcranOccupe("Un filmage est en cours, ou iRacing est ouvert : l'écran virtuel n'est pas touché.")
    restaurer(say=say)                           # reste d'un traitement interrompu
    _poser_filet(say)
    try:
        ecran = poser_ecran(say)
        souris.garder(lister_ecrans(), say, lister_ecrans)
        yield ecran
    finally:
        restaurer(say=say)


def _remettre_ini(dossier_iracing: Path, say=print) -> bool:
    sauv = _sauvegarde_dir()
    copies = sorted(sauv.glob("*.ini"))
    if not copies:
        return False
    for c in copies:
        write_bytes_atomic(dossier_iracing / c.name, c.read_bytes())
    for c in copies:
        c.unlink(missing_ok=True)
    say("Réglages d'affichage et de capture d'iRacing remis comme avant.")
    return True


def ramener_fenetre(dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Écran virtuel retiré : iRacing lancé sur le moniteur ne doit pas s'ouvrir là où il était. Répare une
    position restée d'avant (l'ini d'origine la portait déjà), après une copie dans etat/ini-avant-reparation/.
    False si un ini n'a pas pu être écrit : à réessayer."""
    try:
        return all([_ramener(ini, say) for ini in inis_d_affichage(dossier_iracing)])
    except OSError as e:
        say(f"Position de la fenêtre d'iRacing pas encore réparée ({e}) : nouvel essai plus tard.")
        return False


def _ramener(ini: Path, say) -> bool:
    try:
        origine = ini.read_bytes()
        texte = origine.decode("utf-8", errors="surrogateescape")
        nouveau = fenetre_ramenee(texte, [e for e in lister_ecrans() if not e.virtuel])
        if nouveau != texte:
            write_bytes_atomic(DATA_DIR / "etat" / "ini-avant-reparation" / ini.name, origine)
            write_bytes_atomic(ini, nouveau.encode("utf-8", errors="surrogateescape"))
            say("La fenêtre d'iRacing s'ouvrait hors de l'écran : ramenée sur l'écran principal.")
    except FileNotFoundError:
        return True
    except OSError as e:
        say(f"Position de la fenêtre d'iRacing pas encore réparée ({e}) : nouvel essai plus tard.")
        return False
    return True


def reglages_a_remettre() -> bool:
    """Des ini d'iRacing attendent d'être remis. Ils le sont dès qu'il se ferme : s'il est ouvert, c'est encore celui d'une chaîne."""
    return any(_sauvegarde_dir().glob("*.ini"))


def mettre_de_cote(nom: str, dossier_iracing: Path = IRACING_DOCS, say=print) -> Path:
    """Un autre ini d'iRacing, à changer le temps d'un traitement : sa copie est gardée avec celles des ini d'affichage, et remise
    avec elles, même si la chaîne est coupée net. À appeler après `preparer`, simulateur fermé. Rend le fichier à changer."""
    fichier, copie = dossier_iracing / nom, _sauvegarde_dir() / nom
    if _lire_note() is None:         # `preparer` n'avait rien à changer : il a retiré son filet
        _poser_filet(say)
    if not copie.exists():           # déjà là, c'est l'original : une chaîne tuée ne l'a pas encore rendu
        copie.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(copie, fichier.read_bytes() if fichier.exists() else b"")
    return fichier


def _sortie_par_defaut() -> str | None:
    from .routage_audio import lister_sorties
    try:
        return lister_sorties()[1]
    except Exception:  # noqa: BLE001  (COM : le nom seul suffira)
        return None


def appliquer(ecran: Ecran | None, dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Sauvegarde les ini puis y écrit le placement sur `ecran` (None : l'affichage reste celui de
    Quentin) et la capture vidéo activée. À appeler simulateur fermé. False si rien n'a changé."""
    _remettre_ini(dossier_iracing, say)  # traitement précédent interrompu : repartir de l'origine
    voulus = reglages(ecran)
    if ecran is not None:
        voulus |= {p.name: voulus[RENDERER_INI] for p in inis_d_affichage(dossier_iracing)}
    fichiers = {n: dossier_iracing / n for n in voulus}
    if not all(p.exists() for p in fichiers.values()):
        say("Fichiers de réglages d'iRacing introuvables : affichage inchangé.")
        return False
    nouveaux, mis_de_cote = {}, []
    for nom, (section, valeurs) in voulus.items():
        texte = nouveau = fichiers[nom].read_bytes().decode("utf-8", errors="surrogateescape")
        en_plus = depart_sim.app(texte, _sortie_par_defaut) if nom == APP_INI else depart_sim.affichage(texte)
        for section_, valeurs_ in [(section, valeurs), *(r[:2] for r in en_plus)]:
            nouveau = modifier_ini(nouveau, section_, valeurs_)
        mis_de_cote += [r[2] for r in en_plus if r[2] not in mis_de_cote]
        if nouveau != texte:
            nouveaux[nom] = nouveau
    if ecran is None and not nouveaux:
        return False                 # capture déjà activée : rien à changer ni à remettre
    sauv = _sauvegarde_dir()
    sauv.mkdir(parents=True, exist_ok=True)
    for p in fichiers.values():
        write_bytes_atomic(sauv / p.name, p.read_bytes())     # PC coupé ici : jamais de copie tronquée
    for nom, nouveau in nouveaux.items():
        fichiers[nom].write_bytes(nouveau.encode("utf-8", errors="surrogateescape"))
    if mis_de_cote:
        say(f"Réglages de jeu mis de côté le temps du traitement : {', '.join(mis_de_cote)}.")
    if ecran is None:
        say("Capture vidéo d'iRacing activée le temps du traitement.")
        return True
    say(f"iRacing s'ouvrira en fond sur l'écran virtuel {ecran.largeur}x{ecran.hauteur} "
        f"(position {ecran.x},{ecran.y}), capture en {IMAGES_PAR_S} i/s.")
    return True


def preparer(mode: str = "auto", sim_deja_ouvert: bool = False, say=print) -> bool:
    """Point d'entrée de la chaîne. mode : « auto » (écran virtuel s'il y en a un) ou « principal »
    (affichage inchangé). La capture vidéo est activée dans les deux cas. True si quelque chose
    a changé : appeler `restaurer` une fois iRacing fermé."""
    if sim_deja_ouvert:
        say("Simulateur déjà ouvert : il garde son affichage actuel.")
        return False
    rallumer()
    if mode == "principal":
        restaurer(say=say)           # écran laissé par un traitement interrompu
    _poser_filet(say)
    change = False
    try:
        ecran = None
        if mode != "principal":
            ecran = poser_ecran(say=say) or choisir_ecran(lister_ecrans())
            if ecran is None:
                say("Pas d'écran virtuel 16/9 : capture sur l'écran principal, affichage inchangé.")
        change = appliquer(ecran, say=say)
        if change and ecran is not None:
            souris.garder(lister_ecrans(), say, lister_ecrans)
    finally:
        if not change:               # rien à remettre plus tard, ou échec : rien ne reste changé
            restaurer(say=say)
    return change


def essai(say=print) -> bool:
    """Sans iRacing : l'écran virtuel apparaît puis disparaît, et les vrais écrans n'ont pas bougé.
    True si tout est bon."""
    if not lister_virtuels():
        say("Pas d'écran virtuel : rien à essayer.")
        return False
    avant = [e for e in lister_ecrans() if not e.virtuel]
    bon = False
    t0 = time.monotonic()
    try:
        with ecran_d_essai(say) as ecran:
            bon = ecran.hauteur == HAUTEUR
            say(f"Écran virtuel : {ecran.largeur}x{ecran.hauteur} en {ecran.x},{ecran.y}, "
                f"en {time.monotonic() - t0:.1f} s")
            tenue = souris.essai(ecran)
            say("Souris tenue sur les vrais écrans." if tenue else "La souris a pu aller sur l'écran virtuel.")
            bon = bon and tenue
    except (EcranOccupe, EcranVirtuelAbsent) as e:
        say(str(e))
        return False
    apres = lister_ecrans()
    if apres != avant:
        say(f"Écrans changés : {avant} puis {apres}")
    return bon and apres == avant


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Écran virtuel du filmage.")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--essai", action="store_true", help="faire apparaître l'écran virtuel, puis le retirer")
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
        if filmage_en_cours() or simulateur_ouvert():
            print("Un filmage est en cours, ou iRacing est ouvert : l'écran virtuel lui sert.")
            return 1
        restaurer()
        return 0 if retirer_ecran() and ramener_fenetre() else 1
    ecrans = lister_ecrans()
    for e in ecrans:
        print(f"{e.nom or '?'} : {e.largeur}x{e.hauteur} en {e.x},{e.y}"
              f"{' (principal)' if e.principal else ''}{' (virtuel)' if e.virtuel else ''}")
    for nom in lister_virtuels():
        tailles = sorted({m[:2] for m in lister_modes(nom)})
        print(f"Écran virtuel {nom}, {'présent' if any(e.nom == nom for e in ecrans) else 'retiré'} : "
              f"{', '.join(f'{w}x{h}' for w, h in tailles) or 'aucune taille annoncée'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
