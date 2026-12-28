"""Le PC tenu éveillé pendant une analyse, l'écran rallumé avant de filmer (`iretro.awake`)."""
from __future__ import annotations

import ctypes
import time

import pytest

from iretro import awake


def test_hors_de_windows_rien_ne_se_passe(monkeypatch):
    monkeypatch.setattr(awake.sys, "platform", "linux")
    awake.keep_awake(screen=True)
    awake.press_unassigned_key()
    assert awake.session_locked() is False


@pytest.mark.windows
def test_ce_que_windows_retient():
    state = ctypes.WinDLL("kernel32").SetThreadExecutionState      # rend l'état d'avant
    state.restype = ctypes.c_uint32
    seen = []
    for options in ({"screen": True}, {}, {"on": False}):
        awake.keep_awake(**options)
        seen.append(state(awake.CONTINUOUS) - awake.CONTINUOUS)
    assert seen == [awake.SYSTEM_REQUIRED | awake.DISPLAY_REQUIRED, awake.SYSTEM_REQUIRED, 0]


@pytest.mark.windows
def test_windows_compte_la_touche_comme_une_saisie():
    from ctypes import wintypes

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    def last_input():
        info = LastInput(ctypes.sizeof(LastInput))
        assert ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
        return info.dwTime
    before = last_input()
    time.sleep(0.1)
    awake.press_unassigned_key()
    end = time.monotonic() + 5
    while last_input() == before and time.monotonic() < end:
        time.sleep(0.05)
    assert last_input() != before and not awake.session_locked()
