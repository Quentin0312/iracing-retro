import subprocess
import sys

import pytest

from iretro import fermeture as f
from iretro.iracing import running


def test_programmes_d_iracing_ouverts(monkeypatch):
    open_now = [("system", 4), ("iracingui.exe", 4120), ("iracingui.exe", 4188), ("iracingsim64dx11.exe", 7312)]
    monkeypatch.setattr(running, "processes", lambda: open_now)
    assert f.processus() == {"iracingui.exe": [4120, 4188], "iracingsim64dx11.exe": [7312]}
    assert f.sim_ouvert() and f.instantane() == {"iracingui.exe", "iracingsim64dx11.exe"}
    open_now.clear()
    assert f.processus() == {} and not f.sim_ouvert()


def test_ne_ferme_que_ce_que_l_outil_a_ouvert():
    maintenant = {"iracingui.exe", "iracingsim64dx11.exe"}
    assert f.a_fermer(set(), maintenant) == [f.SIM_EXE, f.UI_EXE]          # simulateur d'abord
    assert f.a_fermer({"iracingui.exe"}, maintenant) == [f.SIM_EXE]        # appli déjà ouverte : gardée
    assert f.a_fermer(maintenant, maintenant) == []                        # tout était déjà là
    assert f.a_fermer(set(), {"iracingui.exe"}) == [f.UI_EXE]              # échec avant le simulateur


class FakeIR(dict):
    def __getitem__(self, k):
        return self.get(k)


def test_jamais_avec_une_voiture_en_piste():
    assert f.sim_en_replay(FakeIR(IsOnTrack=False, IsOnTrackCar=False))
    assert not f.sim_en_replay(FakeIR(IsOnTrack=True, IsOnTrackCar=True))
    assert not f.sim_en_replay(FakeIR(IsOnTrack=False, IsOnTrackCar=True))


def test_voiture_en_piste_rien_n_est_ferme(monkeypatch):
    monkeypatch.setattr(f, "processus", lambda: {"iracingsim64dx11.exe": [1], "iracingui.exe": [2]})
    tues = []
    monkeypatch.setattr(f, "_fermer_exe", lambda *a, **k: tues.append(a[0]) or True)
    msgs = []
    assert f.fermer_iracing(set(), FakeIR(IsOnTrack=True), say=msgs.append) == []
    assert tues == [] and "piste" in msgs[0]


def test_fermeture_dans_l_ordre(monkeypatch):
    monkeypatch.setattr(f, "processus", lambda: {"iracingsim64dx11.exe": [1], "iracingui.exe": [2]})
    tues = []
    monkeypatch.setattr(f, "_fermer_exe", lambda exe, pids, d, s: tues.append((exe, pids)) or True)
    assert f.fermer_iracing({"iracingui.exe"}, FakeIR(), say=lambda m: None) == [f.SIM_EXE]
    assert tues == [(f.SIM_EXE, [1])]


def test_avant_appli_appele_une_fois_meme_sans_rien_a_fermer(monkeypatch):
    from iretro import fermeture
    monkeypatch.setattr(fermeture, "processus", lambda: {})
    appels = []
    assert fermeture.fermer_iracing(set(), avant_appli=lambda: appels.append(1)) == []
    assert appels == [1]


class Taches:
    """Un faux Windows : `taskkill` note ses appels ; l'appli se ferme à la demande polie, ou seulement de force."""

    def __init__(self, polie):
        self.polie, self.ouverts, self.appels, self.t = polie, {"iracingui.exe": [2, 3], "iracingsim64dx11.exe": [1]}, [], 0.0

    def run(self, args):
        self.appels.append(args[1:])
        pid = int(args[2])
        if "/F" in args or self.polie:
            self.ouverts = {e: p for e, p in self.ouverts.items() if pid not in p}

    def sleep(self, s): self.t += s
    def monotonic(self): return self.t


def _taches(monkeypatch, polie):
    w = Taches(polie)
    monkeypatch.setattr(f, "_run", w.run)
    monkeypatch.setattr(f, "processus", lambda: dict(w.ouverts))
    monkeypatch.setattr(f, "time", w)
    return w


def test_demande_polie_sans_l_arbre_des_processus(monkeypatch):
    w = _taches(monkeypatch, polie=True)
    assert f.fermer_iracing({f.SIM_EXE}, say=lambda m: None) == [f.UI_EXE]
    assert w.appels == [["/PID", "2"], ["/PID", "3"]] and w.t < 1     # /T sans /F n'atteint pas la fenêtre


def test_simulateur_force_tout_de_suite_l_appli_apres_dix_secondes(monkeypatch):
    w = _taches(monkeypatch, polie=False)
    assert f.fermer_iracing(set(), say=lambda m: None) == [f.SIM_EXE, f.UI_EXE]
    assert w.appels[0] == ["/PID", "1", "/T", "/F"]
    assert w.appels[1:] == [["/PID", "2"], ["/PID", "3"], ["/PID", "2", "/T", "/F"], ["/PID", "3", "/T", "/F"]]
    assert 10 <= w.t < 11


@pytest.mark.windows
def test_vraie_fenetre_avec_un_sous_processus_sans_fenetre(tmp_path):
    """Comme l'appli iRacing (Electron) : une fenêtre et des sous-processus sans fenêtre. La demande polie doit
    lui arriver ; avec /T, elle n'arrivait pas (c'est la cause des 30 s d'attente)."""
    code = ("import os, subprocess, sys, tkinter\n"
            "enfant = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], creationflags=0x08000000)\n"
            "r = tkinter.Tk(); r.after(100, lambda: print(os.getpid(), flush=True)); r.after(50000, r.destroy)\n"
            "r.mainloop(); print('fermee', flush=True); enfant.kill()\n")
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        window = p.stdout.readline().strip()     # pas p.pid : dans un environnement virtuel, python.exe n'est qu'un lanceur
        assert window.isdigit(), window
        f._run(["taskkill", "/PID", window, "/T"])
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(3)
        f._run(["taskkill", "/PID", window])
        assert p.wait(10) == 0 and "fermee" in p.stdout.read()
    finally:
        f._run(["taskkill", "/PID", str(p.pid), "/T", "/F"])
