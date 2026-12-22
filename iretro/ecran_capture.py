"""Affichage d'iRacing pendant la capture : sur un écran virtuel 16/9, en fond.

Brique indépendante : elle ne fait que régler les fichiers ini d'iRacing avant le
lancement du simulateur, puis les remettre tels quels une fois iRacing fermé.

Avec un écran virtuel (pilote « Virtual Display Driver », par ex. 1920x1080 posé à
droite de l'écran principal), iRacing s'ouvre en fenêtre sans bordure sur cet écran
invisible : la capture native sort en 16/9 et le PC reste utilisable pendant ce temps
(le pilotage passe par le SDK, iRacing n'a pas besoin du focus ; essai du 19/12 :
1080p60 sans saccade, replay au rythme réel).

La résolution filmée est un réglage ([capture] resolution : 1080, 1440 ou 2160). L'écran virtuel
passe dans cette taille le temps du traitement, sans que Windows l'enregistre : il reprend la sienne à
`restaurer`, ou au plus tard au redémarrage du PC. Un vrai écran n'est jamais changé, et une taille que
le pilote ne propose pas (vdd_settings.xml, voir README) laisse l'écran tel quel, avec un message.

Sans écran virtuel, l'affichage n'est pas touché : iRacing garde les réglages de Quentin.

Dans tous les cas, la capture vidéo d'iRacing est activée le temps du traitement
(app.ini, vidCaptureEnable) : désactivée, le simulateur ne charge pas son module de
capture et aucune vidéo ne sort. Le réglage d'origine est remis avec les autres.

Les ini sont lus par le simulateur à son lancement et réécrits à sa fermeture :
il faut donc appliquer avant `open_replay` et restaurer après `fermer_iracing`.
Une copie d'origine est gardée dans iRacingRetro/etat/ini-origine/ tant que la
chaîne tourne ; si un traitement a été interrompu, la copie est remise au début
du traitement suivant.

Usage (diagnostic) : python -m iretro.ecran_capture   liste les écrans et l'écran choisi
"""
from __future__ import annotations

import ctypes
import shutil
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from .common import DATA_DIR
from .config import RESOLUTIONS, config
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
    virtuel: bool = False      # écran du pilote « Virtual Display Driver » : sa taille peut être changée

    @property
    def est_16_9(self) -> bool:
        return self.largeur * 9 == self.hauteur * 16


# ---------- fonctions pures (testées sans Windows) ----------
def choisir_ecran(ecrans: list[Ecran]) -> Ecran | None:
    """L'écran où envoyer iRacing : un écran secondaire en 16/9, le plus grand.
    None s'il n'y en a pas (on ne change alors rien)."""
    candidats = [e for e in ecrans if not e.principal and e.est_16_9]
    return max(candidats, key=lambda e: e.largeur * e.hauteur, default=None)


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


DM_TAILLE_ET_HZ = 0x00080000 | 0x00100000 | 0x00400000     # DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY
PAUSE_MODE_S = 2.0                                         # le temps que Windows replace ses écrans
NOM_PILOTE = "virtual display"                             # « Virtual Display Driver »


def _ecrans_virtuels(user32) -> set[str]:
    """Les noms (\\\\.\\DISPLAYn) des écrans du pilote virtuel."""
    from ctypes import wintypes

    class DISPLAY_DEVICEW(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32), ("DeviceString", wintypes.WCHAR * 128),
                    ("StateFlags", wintypes.DWORD), ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]
    noms, i = set(), 0
    while True:
        d = DISPLAY_DEVICEW()
        d.cb = ctypes.sizeof(d)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(d), 0):
            return noms
        if NOM_PILOTE in d.DeviceString.lower():
            noms.add(d.DeviceName)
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


def changer_mode(nom: str, mode: tuple[int, int, int] | None) -> bool:
    """Passe l'écran `nom` dans ce mode, sans l'enregistrer dans Windows ; None : retour au mode enregistré."""
    if sys.platform != "win32":
        return False
    dm = None
    if mode:
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        dm.dmFields = DM_TAILLE_ET_HZ
        dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency = mode
    if ctypes.windll.user32.ChangeDisplaySettingsExW(nom, ctypes.byref(dm) if dm else None, None, 0, None) != 0:
        return False
    time.sleep(PAUSE_MODE_S)
    return True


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
    virtuels = _ecrans_virtuels(user32)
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


def _note_ecran() -> Path:
    """Nom de l'écran virtuel dont la taille est changée le temps du traitement."""
    return DATA_DIR / "etat" / "ecran-virtuel.txt"


def mettre_en_resolution(ecran: Ecran, hauteur: int, say=print) -> Ecran:
    """Passe l'écran virtuel dans la résolution voulue et rend l'écran à jour ; l'écran inchangé s'il y est
    déjà, si c'est un vrai écran, ou si le pilote ne la propose pas."""
    if ecran.hauteur == hauteur:
        return ecran
    actuelle = f"{ecran.largeur}x{ecran.hauteur}"
    if not ecran.virtuel:
        say(f"L'écran de capture n'est pas virtuel : il garde sa taille, {actuelle}.")
        return ecran
    mode = choisir_mode(lister_modes(ecran.nom), hauteur)
    if mode is None:
        say(f"L'écran virtuel ne propose pas {hauteur * 16 // 9}x{hauteur} (à ajouter dans vdd_settings.xml) : "
            f"capture en {actuelle}.")
        return ecran
    note = _note_ecran()
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(ecran.nom, encoding="utf-8")
    if not changer_mode(ecran.nom, mode):
        note.unlink(missing_ok=True)
        say(f"L'écran virtuel n'a pas pu passer en {mode[0]}x{mode[1]} : capture en {actuelle}.")
        return ecran
    # Position relue : Windows peut déplacer un écran qui grandit. La taille vient du mode, en vrais pixels.
    place = next((e for e in lister_ecrans() if e.nom == ecran.nom), ecran)
    return replace(ecran, x=place.x, y=place.y, largeur=mode[0], hauteur=mode[1])


def _remettre_ecran(say=print) -> bool:
    note = _note_ecran()
    if not note.exists():
        return False
    # Refusé : l'écran n'existe plus sous ce nom (PC redémarré, pilote relancé), il a donc déjà repris sa taille.
    if changer_mode(note.read_text(encoding="utf-8").strip(), None):
        say("Écran virtuel remis dans sa résolution.")
    note.unlink(missing_ok=True)
    return True


def restaurer(dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Remet les ini d'origine s'il en reste une copie, et l'écran virtuel dans sa résolution.
    True si quelque chose a été remis."""
    ini = _remettre_ini(dossier_iracing, say)
    return _remettre_ecran(say) or ini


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
    """Point d'entrée de la chaîne. mode : « auto » (écran virtuel s'il y en a un) ou
    « principal » (affichage inchangé). resolution : hauteur filmée (défaut : le réglage). La capture vidéo est activée dans les deux cas.
    True si les ini ont été modifiés : il faudra appeler `restaurer` une fois iRacing fermé."""
    if sim_deja_ouvert:
        say("Simulateur déjà ouvert : il garde son affichage actuel.")
        return False
    _remettre_ecran(say)             # traitement précédent interrompu
    ecran = choisir_ecran(lister_ecrans()) if mode != "principal" else None
    if ecran is None and mode != "principal":
        say("Pas d'écran virtuel 16/9 : capture sur l'écran principal, affichage inchangé.")
    if ecran is not None:
        ecran = mettre_en_resolution(ecran, resolution or config().capture.resolution, say)
    change = appliquer(ecran, say=say)
    if not change:
        _remettre_ecran(say)         # rien ne sera restauré plus tard
    return change


def main():
    ecrans = lister_ecrans()
    for e in ecrans:
        print(f"{e.nom or '?'} : {e.largeur}x{e.hauteur} en {e.x},{e.y}"
              f"{' (principal)' if e.principal else ''}{' (virtuel)' if e.virtuel else ''}")
    choix = choisir_ecran(ecrans)
    print(f"Écran choisi pour la capture : {choix.nom} {choix.largeur}x{choix.hauteur}" if choix
          else "Aucun écran virtuel 16/9 : capture sur l'écran principal.")
    if choix and choix.virtuel:
        modes = lister_modes(choix.nom)
        for h in RESOLUTIONS:
            print(f"  {h * 16 // 9}x{h} : {'disponible' if choisir_mode(modes, h) else 'absent de vdd_settings.xml'}")
    print(f"Résolution réglée : {config().capture.resolution}")


if __name__ == "__main__":
    main()
