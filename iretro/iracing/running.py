"""Le simulateur d'iRacing tourne-t-il ? Question posée toutes les quelques secondes par l'appli restée en
fond (`iretro.background_view`) : elle doit ne rien coûter. La liste des processus vient donc directement de
Windows (moins de 10 ms), sans lancer `tasklist` comme `iretro.fermeture`, qui a besoin des numéros de
processus pour fermer iRacing.

`command_line` : les mots avec lesquels un programme a été lancé (`iracing.display_mode` y lit où le jeu s'ouvre).
"""
from __future__ import annotations

import sys

from ..fermeture import SIM_EXE


def processes() -> list[tuple[str, int]]:
    """Les programmes ouverts, (nom en minuscules, numéro) ; vide hors de Windows. OSError si Windows refuse la liste."""
    if sys.platform != "win32":
        return []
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
    found, entry = [], PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found.append((entry.szExeFile.lower(), entry.th32ProcessID))
            more = k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snapshot)
    return found


def process_names() -> set[str]:
    """Les programmes ouverts, en minuscules ; vide hors de Windows. OSError si Windows refuse la liste."""
    return {name for name, _pid in processes()}


def command_line(pid: int) -> str | None:
    """La ligne de commande du programme `pid`, None si Windows ne la donne pas (fini, ou protégé).
    Demandée au système (NtQueryInformationProcess), sans lire la mémoire du programme : le droit le plus
    faible suffit, celui qu'un anti-triche laisse en général aux autres programmes."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class UNICODE_STRING(ctypes.Structure):
        _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT), ("Buffer", ctypes.c_void_p)]

    k32, ntdll = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    ntdll.NtQueryInformationProcess.restype = wintypes.LONG
    ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG,
                                                ctypes.POINTER(wintypes.ULONG)]
    handle = k32.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        buffer = ctypes.create_string_buffer(ctypes.sizeof(UNICODE_STRING) + 0x10000)     # 64 Ko : la plus longue possible
        if ntdll.NtQueryInformationProcess(handle, 60, buffer, len(buffer), None):        # ProcessCommandLineInformation
            return None
        text = UNICODE_STRING.from_buffer(buffer)
        return ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer else None
    finally:
        k32.CloseHandle(handle)


def sim_running() -> bool:
    """Le simulateur est-il ouvert (une course, ou un filmage) ?"""
    return SIM_EXE.lower() in process_names()


__all__ = ["command_line", "process_names", "processes", "sim_running"]
