"""Le PC tenu éveillé pendant une analyse, et son écran allumé pendant que l'on filme.

Sans souris ni clavier, Windows éteint l'écran puis met le PC en veille aux délais réglés sur ce PC, même en plein
calcul (https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate). Écran éteint,
l'application iRacing ne dessine plus sa page : le replay ne s'ouvre pas.
"""
from __future__ import annotations

import sys

CONTINUOUS, SYSTEM_REQUIRED, DISPLAY_REQUIRED = 0x80000000, 0x1, 0x2
UNASSIGNED_KEY, KEY_UP = 0xE8, 0x2


def keep_awake(on: bool = True, *, screen: bool = False) -> None:
    """Ni veille, ni extinction de l'écran si `screen`. Rien à remettre ensuite : Windows l'oublie à la fin du fil qui
    l'a demandé, même tué net."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(
            CONTINUOUS | (SYSTEM_REQUIRED if on else 0) | (DISPLAY_REQUIRED if screen else 0))


def press_unassigned_key() -> None:
    """Une saisie pour Windows, sans rien écrire : l'écran éteint se rallume, l'écran de veille s'en va."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.keybd_event(UNASSIGNED_KEY, 0, 0, 0)
        ctypes.windll.user32.keybd_event(UNASSIGNED_KEY, 0, KEY_UP, 0)


def session_locked() -> bool:
    """L'écran de verrouillage est devant : rien ici ne peut le lever."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    desktop = user32.OpenInputDesktop(0, False, 0x1)       # DESKTOP_READOBJECTS : refusé, c'est celui de Windows
    if desktop:
        user32.CloseDesktop(desktop)
    return not desktop
