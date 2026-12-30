"""Le PC tenu éveillé pendant une analyse, l'écran rallumé avant de filmer (`iretro.awake`)."""
from __future__ import annotations

import ctypes

import pytest

from iretro import awake
from iretro.iracing.mode_selector import wait


def test_hors_de_windows_rien_ne_se_passe(monkeypatch):
    monkeypatch.setattr(awake.sys, "platform", "linux")
    awake.keep_awake(screen=True)
    awake.press_unassigned_key()
    assert awake.session_locked() is False and awake.idle_s() == 0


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
    """D'autres tests appuient sur cette touche au même moment : la nôtre part après une seconde sans aucune saisie."""
    assert wait(lambda: awake.idle_s() >= 1, 60)
    awake.press_unassigned_key()
    assert wait(lambda: awake.idle_s() < 1, 5) and awake.someone_here() and not awake.session_locked()
