"""La souris tenue sur les vrais écrans pendant le filmage.

L'écran virtuel (ecran_capture) est collé à droite des vrais : la souris de Quentin y passait en
poussant contre le bord et disparaissait. Tant qu'il est là, Windows garde le pointeur dans le
rectangle des vrais écrans (ClipCursor). N'importe quel programme peut changer ce rectangle, et Windows
l'oublie quand on change de fenêtre : il est relu dix fois par seconde et reposé s'il le faut. Un jeu
qui tient la souris dans sa propre fenêtre garde son rectangle, plus petit.

Rien à remettre si le programme est tué : ce rectangle est exactement le bureau sans écran virtuel, et
Windows l'oublie de lui-même.

Brique indépendante : `garder(ecrans)` une fois l'écran virtuel là, `liberer()` avant de le retirer.
"""
from __future__ import annotations

import sys
import threading
import time

PAS_S = 0.1
RELIRE_S = 1.0                          # un écran branché ou retiré en route change le rectangle
Zone = tuple[int, int, int, int]        # gauche, haut, droite, bas (exclus)


# ---------- fonctions pures (testées sans Windows) ----------
def _commun(a: Zone, b: Zone) -> Zone | None:
    z = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return z if z[0] < z[2] and z[1] < z[3] else None


def zone_des_vrais_ecrans(ecrans) -> Zone | None:
    """Le rectangle des vrais écrans ; None s'il n'y a rien à éviter, ou si un écran virtuel est au milieu
    des vrais : aucun rectangle ne l'éviterait."""
    def rect(e) -> Zone:
        return e.x, e.y, e.x + e.largeur, e.y + e.hauteur
    vrais, virtuels = [rect(e) for e in ecrans if not e.virtuel], [rect(e) for e in ecrans if e.virtuel]
    if not vrais or not virtuels:
        return None
    zone = (min(r[0] for r in vrais), min(r[1] for r in vrais), max(r[2] for r in vrais), max(r[3] for r in vrais))
    return None if any(_commun(zone, v) for v in virtuels) else zone


def a_poser(actuelle: Zone, zone: Zone) -> Zone | None:
    """Le rectangle à poser, `actuelle` étant celui en place ; None s'il est déjà dans `zone`."""
    commun = _commun(actuelle, zone)
    return None if commun == actuelle else commun or zone


# ---------- Windows ----------
def _api():
    import ctypes
    from ctypes import wintypes
    return ctypes, wintypes, ctypes.WinDLL("user32", use_last_error=True)


def lire_zone() -> Zone:
    ctypes, wintypes, user32 = _api()
    r = wintypes.RECT()
    if not user32.GetClipCursor(ctypes.byref(r)):
        raise ctypes.WinError(ctypes.get_last_error())
    return r.left, r.top, r.right, r.bottom


def poser_zone(zone: Zone | None) -> None:
    """None : la souris va partout."""
    ctypes, wintypes, user32 = _api()
    if not user32.ClipCursor(ctypes.byref(wintypes.RECT(*zone)) if zone else None):
        raise ctypes.WinError(ctypes.get_last_error())


class _Garde(threading.Thread):
    def __init__(self, zone: Zone, lister=None):
        super().__init__(daemon=True, name="garde-souris")
        self.zone, self.arret, self.posee = zone, threading.Event(), None
        self.lister, self.relu_a = lister, time.monotonic()

    def relire(self) -> None:
        """Les écrans ont pu changer : le rectangle suit, ou la souris est libre s'il n'y en a plus de bon."""
        if self.lister is None or time.monotonic() - self.relu_a < RELIRE_S:
            return
        self.relu_a = time.monotonic()
        zone = zone_des_vrais_ecrans(self.lister())
        if zone != self.zone:
            self.lacher()                # sinon l'ancien rectangle, plus petit, passerait pour celui d'un jeu
            self.zone = zone

    def lacher(self) -> None:
        if self.posee and lire_zone() == self.posee:
            poser_zone(None)
        self.posee = None

    def tour(self) -> None:
        try:
            self.relire()
            if self.zone is None:
                return
            voulue = a_poser(lire_zone(), self.zone)
            if voulue:
                poser_zone(voulue)
                self.posee = voulue
        except OSError:         # session verrouillée, fenêtre d'administrateur : au tour suivant
            pass

    def run(self):
        while not self.arret.is_set():
            self.tour()
            self.arret.wait(PAS_S)


_garde: _Garde | None = None


def garder(ecrans, say=print, lister=None) -> bool:
    """Tient la souris sur les vrais écrans jusqu'à `liberer()`. `lister` : relit les écrans en route.
    True si la garde tourne."""
    global _garde
    if sys.platform != "win32":
        return False
    liberer()
    zone = zone_des_vrais_ecrans(ecrans)
    if zone is None:
        if any(e.virtuel for e in ecrans):
            say("Souris : l'écran virtuel est entre les vrais écrans, elle peut y aller.")
        return False
    _garde = _Garde(zone, lister)
    _garde.tour()               # tenue dès le retour de la fonction
    _garde.start()
    return True


def liberer() -> None:
    """Fin de la garde. Le rectangle d'un autre programme n'est pas touché. Ne lève jamais."""
    global _garde
    garde, _garde = _garde, None
    if garde is None:
        return
    garde.arret.set()
    garde.join(2)
    try:
        garde.lacher()
    except OSError:
        pass


def essai(ecran) -> bool:
    """Garde en place : la souris envoyée au milieu de `ecran` en revient-elle ? Remise où elle était."""
    if sys.platform != "win32":
        return False
    ctypes, wintypes, user32 = _api()
    avant, apres = wintypes.POINT(), wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(avant))
    user32.SetCursorPos(ecran.x + ecran.largeur // 2, ecran.y + ecran.hauteur // 2)
    time.sleep(3 * PAS_S)
    user32.GetCursorPos(ctypes.byref(apres))
    user32.SetCursorPos(avant.x, avant.y)
    return not (ecran.x <= apres.x < ecran.x + ecran.largeur and ecran.y <= apres.y < ecran.y + ecran.hauteur)
