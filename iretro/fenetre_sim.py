"""La fenêtre du simulateur remplit l'écran virtuel : la vidéo a la taille de l'image de cette fenêtre.

iRacing a un ini d'affichage par mode (écran, VR) et s'ouvre avec le dernier choisi. `ecran_capture` les règle
tous, mais si la fenêtre s'ouvre quand même agrandie avec sa barre de titre, la vidéo perd la hauteur de cette
barre et de celle des tâches (1920x1008 au lieu de 1920x1080, essai du 24/12). `remplir` la remet en place,
juste avant de filmer.

Agrandie, elle ignore un déplacement : il faut d'abord la sortir de cet état. Son cadre passe ensuite hors de
l'écran virtuel, l'image le couvre exactement.
"""
from __future__ import annotations

import sys
import time

CLASSE = "SimWinClass"
SW_SHOWNOACTIVATE = 4
SANS_ACTIVER = 0x10 | 0x04 | 0x20      # SWP_NOACTIVATE | SWP_NOZORDER | SWP_FRAMECHANGED
GWL_STYLE, GWL_EXSTYLE = -16, -20
DELAI_S = 3.0                          # le simulateur redessine à la nouvelle taille (0,2 s mesuré)
Zone = tuple[int, int, int, int]       # gauche, haut, largeur, hauteur


def _api():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowExW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
    for nom in ("IsWindowVisible", "GetDpiForWindow"):
        getattr(user32, nom).argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.AdjustWindowRectExForDpi.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD, wintypes.BOOL,
                                                wintypes.DWORD, wintypes.UINT]
    return ctypes, wintypes, user32


def trouver(classe: str = CLASSE) -> int | None:
    """La fenêtre visible du simulateur."""
    _, _, user32 = _api()
    h = None
    while h := user32.FindWindowExW(None, h, classe, None):
        if user32.IsWindowVisible(h):
            return h
    return None


def image(h: int) -> Zone:
    """Où est l'image de la fenêtre, sans son cadre, en coordonnées d'écran."""
    ctypes, wintypes, user32 = _api()
    r, p = wintypes.RECT(), wintypes.POINT(0, 0)
    if not user32.GetClientRect(h, ctypes.byref(r)) or not user32.ClientToScreen(h, ctypes.byref(p)):
        raise ctypes.WinError(ctypes.get_last_error())
    return p.x, p.y, r.right, r.bottom


def placer(h: int, zone: Zone) -> None:
    """L'image de la fenêtre exactement sur `zone`, sans l'activer."""
    ctypes, wintypes, user32 = _api()
    user32.ShowWindow(h, SW_SHOWNOACTIVATE)
    x, y, largeur, hauteur = zone
    r = wintypes.RECT(x, y, x + largeur, y + hauteur)
    style, etendu = (user32.GetWindowLongW(h, n) & 0xFFFFFFFF for n in (GWL_STYLE, GWL_EXSTYLE))
    if not user32.AdjustWindowRectExForDpi(ctypes.byref(r), style, False, etendu, user32.GetDpiForWindow(h)) \
            or not user32.SetWindowPos(h, None, r.left, r.top, r.right - r.left, r.bottom - r.top, SANS_ACTIVER):
        raise ctypes.WinError(ctypes.get_last_error())


def remplir(ecran, say=print, classe: str = CLASSE) -> bool:
    """L'image du simulateur couvre-t-elle tout `ecran` ? Sinon elle y est remise. Ne lève jamais : filmer
    un peu moins haut vaut mieux que ne pas filmer."""
    if sys.platform != "win32" or ecran is None:
        return False
    voulue = (ecran.x, ecran.y, ecran.largeur, ecran.hauteur)
    try:
        h = trouver(classe)
        if h is None:
            say("Fenêtre du simulateur introuvable : sa taille n'est pas contrôlée.")
            return False
        avant = image(h)
        if avant == voulue:
            return True
        placer(h, voulue)
        fin = time.monotonic() + DELAI_S
        while (apres := image(h)) != voulue and time.monotonic() < fin:
            time.sleep(0.1)
    except OSError as e:
        say(f"Fenêtre du simulateur pas remise en place : {e}")
        return False
    say(f"Fenêtre du simulateur : image {avant[2]}x{avant[3]} en {avant[0]},{avant[1]}, "
        f"remise à {apres[2]}x{apres[3]} en {apres[0]},{apres[1]}.")
    if apres != voulue:
        return False
    time.sleep(1.0)                    # la capture qui suit commence à la bonne taille
    return True
