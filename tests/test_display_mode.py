"""Le jeu s'ouvre à l'écran pour filmer, et le choix de Quentin (OpenXR) revient, même après un arrêt brutal.
L'application iRacing est imitée ; ce qui n'est vérifiable que sur le PC est décrit dans la PR."""
from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

from iretro.iracing import app_ui, display_mode as dm, running

DEAD_PID = 2 ** 22 + 12345
SIM, UI = dm.SIM_EXE.lower(), dm.UI_EXE.lower()
FILLER = [(f"élément {i}", "Text") for i in range(app_ui.MIN_NODES + 5)]


class FakeApp:
    """L'application : un bouton qui dit le mode, et le menu qu'il ouvre."""

    def __init__(self, mode="openxr", known=True, stuck=False):
        self.mode, self.known, self.stuck = mode, known, stuck
        self.open, self.clicks, self.history = False, 0, [mode]

    def read(self):
        nodes = [*FILLER, ("\ue01c " + self.mode.upper() if self.known else "\ue01c", "Button"), (self.mode, "Text")]
        if self.open and self.known:
            nodes += [(m, "MenuItem") for m in ("Monitor", "Oculus", "OpenVR", "OpenXR")]
        return nodes

    def activate(self, i):
        self.clicks += 1
        name, ctype = self.read()[i]
        if ctype == "MenuItem":
            self.open = False
            if not self.stuck:
                self.mode = name.lower()
                self.history.append(self.mode)
        else:
            self.open = not self.open
        return True


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Un PC sans attente : horloge fausse, note dans un dossier d'essai, filets comptés, aucun jeu ouvert."""
    class Pc:
        now, games, killed, guards, runonce = 0.0, {}, [], [], []
        note = tmp_path / "etat" / "mode-affichage.json"
        names, said = {UI}, []

        def sleep(self, s):
            self.now += s

        def monotonic(self):
            self.now += 0.01
            return self.now

        def say(self, m):
            self.said.append(m)
    p = Pc()
    p.games, p.killed, p.guards, p.runonce, p.said = {}, [], [], [], []

    def taskkill(cmd, **k):
        p.killed.append(int(cmd[2]))
        p.games.pop(int(cmd[2]), None)
    monkeypatch.setattr(dm, "time", p)
    monkeypatch.setattr(dm, "_note_path", lambda: p.note)
    monkeypatch.setattr(dm, "save_tree", lambda nodes, name: tmp_path / name)
    monkeypatch.setattr(dm, "lancer_gardien", lambda module, args, say=print: p.guards.append(args))
    monkeypatch.setattr(dm, "runonce", lambda nom, module, args, actif: p.runonce.append(actif))
    monkeypatch.setattr(dm, "processes", lambda: [(name, pid) for pid, (name, _c) in p.games.items()])
    monkeypatch.setattr(dm, "process_names", lambda: p.names | {name for name, _c in p.games.values()})
    monkeypatch.setattr(dm, "command_line", lambda pid: p.games[pid][1])
    monkeypatch.setattr(dm.subprocess, "run", taskkill)
    return p


def write_note(mode, pid):
    dm._write_note(mode)
    dm._note_path().write_text(dm._note_path().read_text().replace(str(os.getpid()), str(pid)))


# ---------- lire l'application et le jeu ----------
@pytest.mark.parametrize("name, mode", [("OpenXR", "openxr"), ("\ue01c Monitor ", "monitor"), ("Display Mode: OpenXR", "openxr"),
                                        ("Monitor setup", None), ("Triple Monitor", None), ("", None)])
def test_mode_nomme_par_un_element(name, mode):
    assert dm.mode_of(name) == mode


def test_choix_lu_seulement_s_il_est_certain():
    assert dm.current([("OpenXR", "Button"), ("OpenXR", "Text")]) == "openxr"
    assert dm.current([("OpenXR", "Text")]) is None                              # un texte n'est pas le sélecteur
    assert dm.current([("OpenXR", "Button"), ("Monitor", "MenuItem")]) is None   # menu ouvert : lequel est choisi ?
    assert dm.current([]) is None and dm.current(None) is None


def test_mode_recu_par_le_jeu():
    assert dm.mode_in(r'"C:\iRacing\iRacingSim64DX11.exe" "-ui_port=52341" "-display_mode=openxr"') == "openxr"
    assert dm.mode_in("start_protected_game.exe -ui_port=1 -display_mode=Monitor -x") == "monitor"
    assert dm.mode_in("iRacingSim64DX11.exe -ui_port=1") is None and dm.mode_in(None) is None


# ---------- passer à l'écran, puis rendre ----------
def test_openxr_mis_sur_l_ecran_puis_rendu(pc):
    app = FakeApp("openxr")
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and app.mode == "monitor"
    assert dm.read_note() == {"mode": "openxr", "pid": os.getpid()}
    assert pc.guards == [["--gardien"]] and pc.runonce == [True]
    assert dm.restore(app, pc.say) and app.mode == "openxr" and not app.open
    assert dm.read_note() is None and pc.runonce == [True, False]
    assert app.history == ["openxr", "monitor", "openxr"]


def test_note_ecrite_avant_le_premier_clic(pc):
    app = FakeApp("openxr")
    app.activate = lambda i: pytest.fail("aucune note") if dm.read_note() is None else FakeApp.activate(app, i)
    assert dm.force_monitor(app, pc.say) == dm.MONITOR


def test_deja_sur_l_ecran_rien_n_est_touche(pc):
    app = FakeApp("monitor")
    assert dm.force_monitor(app, pc.say) == dm.MONITOR
    assert app.clicks == 0 and dm.read_note() is None and pc.guards == pc.runonce == []


def test_choix_qui_ne_change_pas_refuse_avant_de_lancer(pc):
    app = FakeApp("openxr", stuck=True)
    with pytest.raises(dm.NotOnMonitor):
        dm.force_monitor(app, pc.say)
    app.open = False
    assert dm.restore(app, pc.say) and dm.read_note() is None                    # resté sur OpenXR : rien à remettre


def test_selecteur_inconnu_laisse_le_jeu_trancher(pc):
    app = FakeApp("openxr", known=False)
    assert dm.force_monitor(app, pc.say) is None
    assert app.clicks == 0 and dm.read_note() is None and "non reconnu" in pc.said[0]


# ---------- arrêt brutal ----------
def test_chaine_suivante_rend_openxr_pas_le_monitor_resté(pc):
    write_note("openxr", DEAD_PID)
    app = FakeApp("monitor")
    assert dm.force_monitor(app, pc.say) == dm.MONITOR
    assert dm.read_note() == {"mode": "openxr", "pid": os.getpid()} and pc.guards
    assert dm.restore(app, pc.say) and app.mode == "openxr"


def test_choix_fait_par_quentin_entre_temps_garde(pc):
    write_note("openxr", DEAD_PID)
    app = FakeApp("openvr")
    assert dm.restore(app, pc.say) and app.mode == "openvr" and app.clicks == 0 and dm.read_note() is None
    write_note("openxr", DEAD_PID)
    dm.force_monitor(app, pc.say)
    assert dm.read_note()["mode"] == "openvr"


def test_gardien_attend_la_chaine_le_jeu_et_l_application(pc, monkeypatch):
    """Chaîne en vie, puis jeu ouvert, puis application fermée : rien. L'application rouverte : OpenXR revient."""
    write_note("openxr", 777)
    app = FakeApp("monitor")
    monkeypatch.setattr(dm, "pid_vivant", lambda pid: pid == 777 and pc.now < 30)
    pc.games[5] = (SIM, "")
    seen = []

    def sleep(s):
        pc.now += s
        seen.append(app.mode)
        if pc.now > 60:
            pc.games.clear()
            pc.names = set()
        if pc.now > 5000:
            pc.names = {UI}
    monkeypatch.setattr(pc, "sleep", sleep)
    dm._watch(make_app=lambda: app)
    assert app.mode == "openxr" and dm.read_note() is None and pc.now > 5000
    assert set(seen[:-2]) == {"monitor"}


def test_gardien_renonce_sans_effacer_la_note(pc):
    write_note("openxr", DEAD_PID)
    dm._watch(make_app=lambda: FakeApp("monitor", known=False))
    assert dm.read_note()["mode"] == "openxr" and pc.now < 2 * dm.GIVE_UP_S


def test_gardien_ne_defait_pas_une_chaine_qui_vient_de_commencer(pc, monkeypatch):
    """La chaîne prend la note en main pendant que le gardien lit la page : il ne touche à rien."""
    write_note("openxr", 777)
    monkeypatch.setattr(dm, "pid_vivant", lambda pid: pid == 777)
    app = FakeApp("monitor")
    assert not dm.restore(app, pc.say) and app.clicks == 0 and dm.read_note()["pid"] == 777


def test_un_seul_programme_clique_a_la_fois(pc, monkeypatch):
    monkeypatch.setattr(dm, "LOCK_S", 0)
    write_note("openxr", DEAD_PID)
    app = FakeApp("monitor")
    with dm.file_lock(dm.LOCK):
        assert not dm.restore(app, pc.say)
        with pytest.raises(dm.NotOnMonitor):
            dm.force_monitor(app, pc.say)
    assert app.clicks == 0 and dm.read_note()["pid"] == DEAD_PID


def test_gardien_survit_a_une_erreur_de_windows(pc):
    write_note("openxr", DEAD_PID)
    app, errors = FakeApp("monitor"), [OSError("COM"), OSError("COM")]

    def make():
        if errors:
            raise errors.pop()
        return app
    dm._watch(make_app=make)
    assert app.mode == "openxr" and dm.read_note() is None


def test_ouverture_de_session_ne_se_fie_pas_au_numero_d_avant(pc, monkeypatch):
    """PC coupé net : au redémarrage, un autre programme porte le numéro de la chaîne."""
    write_note("openxr", 777)
    monkeypatch.setattr(dm, "pid_vivant", lambda pid: True)
    app = FakeApp("monitor")
    monkeypatch.setattr(dm._watch, "__defaults__", (lambda: app,))
    dm.main(["--remettre"])
    assert app.mode == "openxr" and dm.read_note() is None


def test_note_illisible_ou_inconnue(pc):
    pc.note.parent.mkdir()
    for text in ("{pas du json", "[]", '{"mode": "autre"}'):
        pc.note.write_text(text)
        assert dm.read_note() is None


def test_avant_de_fermer_l_application(pc, monkeypatch):
    app = FakeApp("monitor")
    monkeypatch.setattr(dm, "App", lambda: app)
    assert dm.try_restore(say=pc.say) and pc.said == []
    write_note("openxr", os.getpid())
    pc.names = set()
    assert not dm.try_restore(say=pc.say) and dm.read_note() and pc.runonce == [True]   # déjà fermée
    pc.names = {UI}
    assert dm.try_restore(say=pc.say) and app.mode == "openxr"
    write_note("openxr", os.getpid())
    monkeypatch.setattr(dm, "App", lambda: 1 / 0)
    assert not dm.try_restore(say=pc.say) and dm.read_note()


# ---------- le jeu lancé ----------
def test_jeu_a_l_ecran_prouve_par_sa_ligne_de_commande(pc):
    pc.games[9] = (dm.LAUNCHER_EXE, "start_protected_game.exe -ui_port=1 -display_mode=monitor")
    assert dm.check_launch(None, say=pc.say) and pc.killed == []


@pytest.mark.parametrize("selected", [None, dm.MONITOR])
def test_jeu_ouvert_dans_le_casque_referme(pc, selected):
    """La ligne de commande fait foi, même si l'application affichait Monitor."""
    pc.games[9] = (dm.LAUNCHER_EXE, "x -display_mode=openxr")
    pc.games[10] = (SIM, "x -display_mode=openxr")
    pc.games[11] = (dm.LAUNCHER_EXE, "start_protected_game.exe autre_jeu")       # l'anti-triche d'un autre jeu
    with pytest.raises(dm.NotOnMonitor, match="openxr"):
        dm.check_launch(selected, say=pc.say)
    assert sorted(pc.killed) == [9, 10] and list(pc.games) == [11]


def test_lanceur_reste_d_une_course_ignore(pc):
    pc.games[8] = (dm.LAUNCHER_EXE, "x -display_mode=openxr")
    before = dm.game_pids()
    pc.games[9] = (dm.LAUNCHER_EXE, "x -display_mode=monitor")
    assert dm.check_launch(None, before, say=pc.say) and pc.killed == []
    pc.games = {8: (dm.LAUNCHER_EXE, "x -display_mode=monitor"), 10: (SIM, "x -display_mode=openxr")}
    with pytest.raises(dm.NotOnMonitor):
        dm.check_launch(None, before, say=pc.say)
    assert pc.killed == [10]


def test_jeu_venu_apres_son_lanceur_referme_aussi(pc, monkeypatch):
    pc.games[9] = (dm.LAUNCHER_EXE, "x -display_mode=openxr")

    def sleep(s):
        pc.now += s
        if pc.killed == [9] and 10 not in pc.games:
            pc.games[10] = (SIM, None)
    monkeypatch.setattr(pc, "sleep", sleep)
    with pytest.raises(dm.NotOnMonitor):
        dm.check_launch(None, say=pc.say)
    assert pc.killed == [9, 10]


def test_ligne_de_commande_illisible(pc):
    pc.games[10] = (SIM, None)
    assert dm.check_launch(dm.MONITOR, say=pc.say) and pc.killed == []               # l'application affichait Monitor
    with pytest.raises(dm.NotOnMonitor, match="Impossible de savoir"):           # rien ne le prouve
        dm.check_launch(None, say=pc.say)
    assert pc.killed == [10]


def test_jeu_jamais_venu(pc):
    ticks = []
    assert dm.check_launch(dm.MONITOR, say=pc.say, tick=lambda: ticks.append(1)) is False and len(ticks) > 100


# ---------- dans l'ouverture d'un replay ----------
class ReplayPage(FakeApp):
    """La page Replays ; Launch lance le jeu avec le mode affiché à cet instant."""

    def __init__(self, pc, **k):
        super().__init__(**k)
        self.pc = pc

    def read(self):
        return [*super().read(), ("a.rpy", "DataItem"), ("\ue01eLaunch", "Hyperlink")]

    def invoke(self, i):
        assert self.read()[i][0].endswith("Launch")
        self.pc.games[10] = (SIM, f"x -display_mode={self.mode}")
        return True


@pytest.fixture
def replay(pc, monkeypatch):
    from iretro import fenetres_ui, launch_replay as lr
    monkeypatch.setattr(lr, "process_running", lambda exe: exe == dm.UI_EXE)
    monkeypatch.setattr(lr, "resolve_replay", lambda r: "a.rpy")
    monkeypatch.setattr(fenetres_ui, "garder", lambda ecran: None)
    monkeypatch.setattr(lr, "wait_for_replay", lambda **k: "connexion")

    def run(app):
        monkeypatch.setattr(lr, "App", lambda: app)
        return lr.open_replay(say=pc.say)
    return run


def test_replay_ouvert_a_l_ecran_et_openxr_deja_rendu(pc, replay):
    app = ReplayPage(pc, mode="openxr")
    assert replay(app) == "connexion"
    assert pc.games[10][1].endswith("=monitor") and app.mode == "openxr" and dm.read_note() is None


def test_replay_au_selecteur_inconnu_referme_s_il_part_dans_le_casque(pc, replay):
    with pytest.raises(dm.NotOnMonitor):
        replay(ReplayPage(pc, mode="openxr", known=False))
    assert pc.killed == [10]


def test_retro_sort_avec_son_code_et_rend_le_choix_avant_de_fermer(tmp_path, monkeypatch):
    from iretro import ecran_capture, fenetres_ui, fermeture, launch_replay, retro
    done = []

    def refuse(*a, **k):
        raise dm.NotOnMonitor("casque")
    monkeypatch.setattr(retro, "data_dir", lambda nom: tmp_path / nom)
    monkeypatch.setattr(retro, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(retro, "lower_priority", lambda: None)
    monkeypatch.setattr(retro, "arret_propre", lambda: None)
    monkeypatch.setattr(launch_replay, "resolve_replay", lambda r: r)
    monkeypatch.setattr(launch_replay, "process_running", lambda exe: False)
    monkeypatch.setattr(launch_replay, "open_replay", refuse)
    monkeypatch.setattr(ecran_capture, "preparer", lambda *a, **k: False)
    monkeypatch.setattr("iretro.son_capture.preparer", lambda *a, **k: None)
    monkeypatch.setattr(fermeture, "instantane", lambda: set())
    monkeypatch.setattr(fermeture, "fermer_iracing", lambda *a, avant_appli, **k: (avant_appli(), done.append("fermée")))
    monkeypatch.setattr(dm, "pending", lambda: True)
    monkeypatch.setattr(dm, "try_restore", lambda say: done.append("choix"))
    monkeypatch.setattr(fenetres_ui, "liberer", lambda **k: done.append("place"))
    monkeypatch.setattr(fenetres_ui, "remettre_appli", lambda **k: None)
    with pytest.raises(SystemExit) as end:
        retro.lancer(["r.rpy", "--course", "r"])
    assert end.value.code == dm.CODE_NOT_ON_MONITOR and done == ["choix", "place", "fermée"]


# ---------- le vrai Windows ----------
@pytest.mark.windows
def test_ligne_de_commande_d_un_vrai_programme():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-ui_port=1", "-display_mode=openxr"])
    try:
        assert dm.mode_in(running.command_line(p.pid)) == "openxr"
        assert p.pid in {pid for _name, pid in running.processes()}
    finally:
        p.kill()
        p.wait()
    assert running.command_line(0) is None


# Une fausse application iRacing en vraies fenêtres Windows : un bouton qui dit le mode, son menu dessous.
FAKE_WINDOW = r"""
import ctypes, sys
from ctypes import wintypes as w
u = ctypes.WinDLL("user32")
Proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
u.DefWindowProcW.argtypes, u.DefWindowProcW.restype = [w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t
u.CreateWindowExW.restype = w.HWND
u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", Proc), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE),
                ("icon", w.HANDLE), ("cursor", w.HANDLE), ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]
MODES = {2: "Monitor", 3: "OpenXR"}
state = {"open": False}
def show(open_):
    state["open"] = open_
    for i in MODES:
        u.ShowWindow(u.GetDlgItem(top, i), 5 if open_ else 0)
def proc(h, msg, wp, lp):
    if msg == 0x0111:
        i = wp & 0xFFFF
        if i in MODES:
            u.SetWindowTextW(u.GetDlgItem(top, 1), MODES[i])
        show(i == 1 and not state["open"])
        return 0
    return u.DefWindowProcW(h, msg, wp, lp)
cb = Proc(proc)
c = WNDCLASS(proc=cb, name="iretro-essai-appli")
u.RegisterClassW(ctypes.byref(c))
top = u.CreateWindowExW(0x08000080, "iretro-essai-appli", "iRacing", 0x10C00000, 40, 40, 320, 200, None, None, None, None)
for i, text in ((1, "OpenXR"), *MODES.items()):
    u.CreateWindowExW(0, "BUTTON", text, 0x40000000 | (0x10000000 if i == 1 else 0), 10, 30 * i, 200, 26, top, i, None, None)
print("prête", flush=True)
m = w.MSG()
while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
    u.TranslateMessage(ctypes.byref(m)); u.DispatchMessageW(ctypes.byref(m))
"""


@pytest.mark.windows
def test_vraie_fenetre_windows_lue_et_actionnee(tmp_path, monkeypatch):
    """Lecture et clics par l'accessibilité de Windows, sans souris : OpenXR, Monitor, puis OpenXR."""
    monkeypatch.setattr(dm, "_note_path", lambda: tmp_path / "note.json")
    monkeypatch.setattr(dm, "lancer_gardien", lambda *a, **k: None)
    monkeypatch.setattr(dm, "runonce", lambda *a, **k: None)
    p = subprocess.Popen([sys.executable, "-c", FAKE_WINDOW], stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    try:
        p.stdout.readline()
        # le Python d'un venv est un relais : la fenêtre est à l'enfant, du même nom ou presque
        monkeypatch.setattr(app_ui, "exe_of", lambda pid, real=app_ui.exe_of: app_ui.UI_EXE if real(pid).lower().startswith("python") else real(pid))
        app = app_ui.App()
        end = time.monotonic() + 10
        while dm.current(app.read()) != "openxr" and time.monotonic() < end:
            time.sleep(0.2)
        assert dm.current(app.read()) == "openxr", app.read()
        assert dm.force_monitor(app) == dm.MONITOR and dm.current(app.read()) == "monitor"
        assert dm.restore(app) and dm.current(app.read()) == "openxr"
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.wait()
