"""Affichage d'iRacing pendant la capture : sur un écran virtuel 16/9, en fond.

Brique indépendante : elle ne fait que régler les fichiers ini d'iRacing avant le
lancement du simulateur, puis les remettre tels quels une fois iRacing fermé.

Avec un écran virtuel (pilote « Virtual Display Driver », par ex. 1920x1080 posé à
droite de l'écran principal), iRacing s'ouvre en fenêtre sans bordure sur cet écran
invisible : la capture native sort en 16/9 et le PC reste utilisable pendant ce temps
(le pilotage passe par le SDK, iRacing n'a pas besoin du focus ; essai du 19/12 :
1080p60 sans saccade, replay au rythme réel).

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

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .common import DATA_DIR
from .config import config
from .ini_iracing import modifier_ini  # noqa: F401 (utilisé ici et par les tests)

IRACING_DOCS = config().dossiers.iracing
RENDERER_INI = "rendererDX11Monitor.ini"
APP_INI = "app.ini"
INI_FILES = (RENDERER_INI, APP_INI)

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

    @property
    def est_16_9(self) -> bool:
        return self.largeur * 9 == self.hauteur * 16


# ---------- fonctions pures (testées sans Windows) ----------
def choisir_ecran(ecrans: list[Ecran]) -> Ecran | None:
    """L'écran où envoyer iRacing : un écran secondaire en 16/9, le plus grand.
    None s'il n'y en a pas (on ne change alors rien)."""
    candidats = [e for e in ecrans if not e.principal and e.est_16_9]
    return max(candidats, key=lambda e: e.largeur * e.hauteur, default=None)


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


# ---------- écrans (Windows) ----------
def lister_ecrans() -> list[Ecran]:
    if sys.platform != "win32":
        return []
    import ctypes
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
    ecrans: list[Ecran] = []
    MonitorEnumProc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                         ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def rappel(hmon, _hdc, _rect, _data):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            ecrans.append(Ecran(r.left, r.top, r.right - r.left, r.bottom - r.top,
                                bool(info.dwFlags & 1), info.szDevice))
        return 1

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(rappel), 0)
    return ecrans


# ---------- application / restauration ----------
def _sauvegarde_dir() -> Path:
    return DATA_DIR / "etat" / "ini-origine"


def restaurer(dossier_iracing: Path = IRACING_DOCS, say=print) -> bool:
    """Remet les ini d'origine s'il en reste une copie. True si quelque chose a été remis."""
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
    restaurer(dossier_iracing, say)  # traitement précédent interrompu : repartir de l'origine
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


def preparer(mode: str = "auto", sim_deja_ouvert: bool = False, say=print) -> bool:
    """Point d'entrée de la chaîne. mode : « auto » (écran virtuel s'il y en a un) ou
    « principal » (affichage inchangé). La capture vidéo est activée dans les deux cas.
    True si les ini ont été modifiés : il faudra appeler `restaurer` une fois iRacing fermé."""
    if sim_deja_ouvert:
        say("Simulateur déjà ouvert : il garde son affichage actuel.")
        return False
    ecran = choisir_ecran(lister_ecrans()) if mode != "principal" else None
    if ecran is None and mode != "principal":
        say("Pas d'écran virtuel 16/9 : capture sur l'écran principal, affichage inchangé.")
    return appliquer(ecran, say=say)


def main():
    ecrans = lister_ecrans()
    for e in ecrans:
        print(f"{e.nom or '?'} : {e.largeur}x{e.hauteur} en {e.x},{e.y}"
              f"{' (principal)' if e.principal else ''}")
    choix = choisir_ecran(ecrans)
    print(f"Écran choisi pour la capture : {choix.nom} {choix.largeur}x{choix.hauteur}" if choix
          else "Aucun écran virtuel 16/9 : capture sur l'écran principal.")


if __name__ == "__main__":
    main()
