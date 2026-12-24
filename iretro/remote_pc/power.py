"""Quand le PC réveillé à distance peut s'éteindre, et ce qu'il faut demander à Windows pour ça.

Règle : il ne s'éteint que s'il s'est allumé à notre demande, que plus personne ne regarde depuis le délai
réglé, que personne n'a ouvert de session Windows et qu'aucune analyse ne tourne. Au moindre doute (une
question restée sans réponse), il reste allumé. Désactivé par défaut (`[reveil] extinction`).
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

NO_WINDOW = 0x08000000
FRESH_BOOT_S = 900.0        # au-delà, le PC tournait déjà quand le réveil a été demandé


def may_shut_down(*, enabled: bool, woken: bool, idle_s: float, delay_s: float, in_use: bool, analysing: bool) -> bool:
    return enabled and woken and idle_s >= delay_s and not in_use and not analysing


def analysing(root: Path) -> bool:
    from .. import batch_state
    try:
        return batch_state.read_lock(root / "lot") is not None
    except Exception:  # noqa: BLE001  (dans le doute, il reste allumé)
        return True


def uptime_s() -> float:
    """Temps depuis l'allumage du PC."""
    if sys.platform != "win32":
        return time.monotonic()
    import ctypes
    ticks = ctypes.windll.kernel32.GetTickCount64
    ticks.restype = ctypes.c_ulonglong
    return ticks() / 1000


def in_use() -> bool:
    """Quelqu'un a-t-il une session Windows, même verrouillée ? L'agent, lancé au démarrage par le Planificateur,
    n'en a pas. Hors de Windows, ou si Windows ne répond pas : oui."""
    if sys.platform != "win32":
        return True
    try:
        return any(_session_users())
    except (OSError, AttributeError):
        return True


def _session_users() -> list[str]:
    import ctypes
    from ctypes import wintypes

    class SessionInfo(ctypes.Structure):
        _fields_ = [("SessionId", wintypes.DWORD), ("WinStationName", wintypes.LPWSTR), ("State", ctypes.c_int)]

    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    wts.WTSEnumerateSessionsW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                          ctypes.POINTER(ctypes.POINTER(SessionInfo)), ctypes.POINTER(wintypes.DWORD)]
    wts.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                                ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.DWORD)]
    wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    wts.WTSFreeMemory.restype = None
    sessions, count = ctypes.POINTER(SessionInfo)(), wintypes.DWORD()
    if not wts.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(sessions), ctypes.byref(count)):
        raise ctypes.WinError(ctypes.get_last_error())
    users = []
    try:
        for i in range(count.value):
            text, size = wintypes.LPWSTR(), wintypes.DWORD()
            if not wts.WTSQuerySessionInformationW(None, sessions[i].SessionId, 5,      # WTSUserName
                                                   ctypes.byref(text), ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            users.append(text.value or "")
            wts.WTSFreeMemory(text)
    finally:
        wts.WTSFreeMemory(sessions)
    return users


def keep_awake(on: bool) -> None:
    """Empêche la mise en veille tant que quelqu'un regarde ; vaut pour le fil qui l'appelle, jusqu'à sa fin."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))  # CONTINUOUS | SYSTEM_REQUIRED


def shut_down() -> bool:
    """Arrêt complet (sans /hybrid : pas de « démarrage rapide », qui gêne le Wake on LAN). Vrai si Windows l'accepte."""
    if sys.platform != "win32":
        return False
    return subprocess.run(["shutdown", "/s", "/t", "0"], capture_output=True, creationflags=NO_WINDOW).returncode == 0
