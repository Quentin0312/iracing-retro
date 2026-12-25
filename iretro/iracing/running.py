"""Le simulateur d'iRacing tourne-t-il ? Question posée toutes les quelques secondes par l'appli restée en
fond (`iretro.background_view`) : elle doit ne rien coûter. La liste des processus vient donc directement de
Windows (moins de 10 ms), sans lancer `tasklist` comme `iretro.fermeture`, qui a besoin des numéros de
processus pour fermer iRacing.
"""
from __future__ import annotations

import sys

from ..fermeture import SIM_EXE


def process_names() -> set[str]:
    """Les programmes ouverts, en minuscules ; vide hors de Windows. OSError si Windows refuse la liste."""
    if sys.platform != "win32":
        return set()
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)      # à part : ne change pas les types des autres modules
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for name in ("Process32FirstW", "Process32NextW"):
        getattr(k32, name).argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = k32.CreateToolhelp32Snapshot(0x00000002, 0)    # TH32CS_SNAPPROCESS
    if snapshot == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    names, entry = set(), PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.add(entry.szExeFile.lower())
            more = k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snapshot)
    return names


def sim_running() -> bool:
    """Le simulateur est-il ouvert (une course, ou un filmage) ?"""
    return SIM_EXE.lower() in process_names()


__all__ = ["process_names", "sim_running"]
