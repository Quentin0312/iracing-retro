"""Essai d'une fois, jamais fusionné : le test de la souris, avant et après, sur un Windows calme puis chargé."""
import collections
import os
import statistics
import subprocess
import sys
import time
import traceback
import winreg

import pytest

from iretro import souris
from iretro.ecran_capture import Ecran
from tests import test_souris as apres
from tests import tmp_souris_avant as avant

CALCUL = "while True: pass"
FENETRES = r'''
import ctypes, threading, time
from ctypes import wintypes
u = ctypes.WinDLL("user32", use_last_error=True)
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 \
    + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.SetForegroundWindow.argtypes = [wintypes.HWND]
w = {}
def fenetre(i):
    w[i] = u.CreateWindowExW(0, "STATIC", f"essai {i}", 0x10CF0000, 50 + 40 * i, 50, 300, 200, None, None, None, None)
    m = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(m)); u.DispatchMessageW(ctypes.byref(m))
for i in range(2):
    threading.Thread(target=fenetre, args=(i,), daemon=True).start()
while len(w) < 2:
    time.sleep(0.05)
print("prêt", flush=True)
k = 0
while True:
    u.keybd_event(0x12, 0, 0, 0)
    u.SetForegroundWindow(w[k % 2])
    u.keybd_event(0x12, 0, 2, 0)
    k += 1
    time.sleep(0.15)
'''


def python(code, n=1):
    return [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.DEVNULL,
                             env={**os.environ, "PYTHONUTF8": "1"}) for _ in range(n)]


def oublis(duree=3.0):
    """Combien de fois Windows oublie le rectangle, sans garde pour le reposer."""
    g, h, d, b = souris.lire_zone()
    zone, n, fin = (g, h, (g + d) // 2, b), 0, time.monotonic() + duree
    souris.poser_zone(zone)
    while time.monotonic() < fin:
        if souris.lire_zone() != zone:
            n += 1
            souris.poser_zone(zone)
        time.sleep(0.002)
    souris.poser_zone(None)
    return n


def retards(n=40):
    """Le temps que met la garde à reposer le rectangle oublié."""
    g, h, d, b = souris.lire_zone()
    m = (g + d) // 2
    vus = []
    assert souris.garder([Ecran(g, h, m - g, b - h, True), Ecran(m, h, d - m, b - h, False, virtuel=True)])
    try:
        for i in range(n):
            time.sleep(0.013 * (i % 8))
            souris.poser_zone(None)
            t = time.monotonic()
            while souris.lire_zone() != (g, h, m, b) and time.monotonic() - t < 30:
                time.sleep(0.001)
            vus.append(time.monotonic() - t)
    finally:
        souris.liberer()
    return sorted(vus)


def essais(test, n, *a):
    vus, t0 = collections.Counter(), time.monotonic()
    for i in range(n):
        try:
            test(*a)
            vus["réussi"] += 1
        except pytest.skip.Exception as e:
            vus[f"sauté : {e}"] += 1
        except Exception as e:
            ligne = traceback.extract_tb(e.__traceback__)[-1]
            vus[f"RATÉ ligne {ligne.lineno} : {ligne.line}"] += 1
    return dict(vus), round((time.monotonic() - t0) / n, 2)


def partage(valeur=None):
    """Comment Windows partage les cœurs entre les programmes : 38 sur un PC, 24 sur un serveur comme cette machine."""
    cle = r"SYSTEM\CurrentControlSet\Control\PriorityControl"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cle, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        avant = winreg.QueryValueEx(k, "Win32PrioritySeparation")[0]
        if valeur is not None:
            winreg.SetValueEx(k, "Win32PrioritySeparation", 0, winreg.REG_DWORD, valeur)
    return avant


def main():
    coeurs, serveur = os.cpu_count(), partage()
    print(f"{coeurs} cœurs, {sys.version.split()[0]}, bureau {souris.lire_zone()}, partage {serveur}", flush=True)
    for nom, calculs, fenetres, reglage in (("calme", 0, 0, 38), ("fenêtres qui changent", 0, 1, 38),
                                            ("calculs", 4 * coeurs, 0, 38), ("calculs et fenêtres", 4 * coeurs, 1, 38),
                                            ("calculs, réglage d'un serveur", 4 * coeurs, 0, serveur)):
        partage(reglage)
        lances = python(CALCUL, calculs) + python(FENETRES, fenetres)
        try:
            time.sleep(4)
            r = oublis()
            t = retards()
            print(f"\n== {nom}\n  oublis en 3 s : {r}\n  retard de la garde : médiane {statistics.median(t):.3f} s, "
                  f"9 sur 10 sous {t[int(0.9 * len(t))]:.3f} s, le pire {t[-1]:.3f} s", flush=True)
            print("  avant :", *essais(avant.test_vraie_souris, 15, None), flush=True)
            print("  après :", *essais(apres.test_vraie_souris, 15), flush=True)
        finally:
            for p in lances:
                p.kill()
            for p in lances:
                p.wait(20)
        time.sleep(1)


if __name__ == "__main__":
    main()
