"""Le jeu s'ouvre à l'écran pour filmer, et le choix de Quentin (OpenXR) revient, même après un arrêt brutal.
L'application iRacing est imitée ; avec de vrais programmes sous Windows : test_display_mode_windows.py."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import pytest

from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms

DEAD_PID = 2 ** 22 + 12345
SIM, UI = dm.SIM_EXE.lower(), dm.UI_EXE.lower()
MODES = ("Monitor", "Oculus", "OpenVR", "OpenXR", "CloudXR")
LOOKS = {"classe": ("css-o3t31j", "css-1x0ygc6"), "parties": ("css-1x0ygc6", "")}     # l'entrée choisie, les autres


@dataclass
class El:
    """Un élément de la page. `does` : ce que fait un clic dessus. `look` : sa classe."""
    name: str
    type: str = "Text"
    does: str | None = None
    look: str = ""
    picked: bool = False


FILLER = [El(f"élément {i}") for i in range(app_ui.MIN_NODES + 5)]


class FakeApp:
    """L'application du PC de Quentin (30/12) : un bouton « Display » parmi d'autres, et le menu qu'il ouvre, où l'entrée
    choisie n'a pas la classe des autres. `label` : le nom du bouton. `mark` : ce qui distingue l'entrée choisie, sa classe ou
    une coche. `hidden` : page couverte, le menu s'ouvre sans se montrer. `stuck` : choisir n'y change rien. `slow` : (pc,
    secondes que prend une lecture) ; la page met en plus une lecture à montrer l'effet d'un clic."""

    def __init__(self, mode="openxr", label="Display", mark="classe", hidden=False, stuck=False, slow=None):
        self.mode, self.label, self.mark, self.hidden, self.stuck, self.slow = mode, label, mark, hidden, stuck, slow
        self.opened, self.clicks, self.history, self.page = False, [], [mode], None

    def _elements(self):
        found = [El("", "Button", "cloche"), El("Cart", "Button", "panier"), El(self.label, "Button", "menu"),
                 El("", "Button", "profil"), *FILLER]
        for name in MODES if self.opened and not self.hidden else ():
            on = name.lower() == self.mode
            look = LOOKS.get(self.mark, ("css-1x0ygc6",) * 2)[not on]
            found += [El(name), El(name, "MenuItem", name.lower(), look, picked=on and self.mark == "coche")]
        return found

    def read(self):
        now = self._elements()
        if self.slow:
            pc, seconds = self.slow
            pc.now += seconds
            now, self.page = self.page or now, now
        return [(e.name, e.type) for e in now]

    def describe(self, which=None):
        found = self._elements()
        return [{"name": found[i].name, "class": found[i].look} for i in (range(len(found)) if which is None else which)]

    def look(self, i):
        return self._elements()[i].look

    def picked(self, i):
        return self._elements()[i].picked

    def activate(self, i):
        does = self._elements()[i].does
        self.clicks.append(does)
        if does == "menu":
            self.opened = not self.opened
        elif does:
            self.opened = False
            if not self.stuck:
                self.mode = does
                self.history.append(does)
        return does is not None


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Un PC sans attente : horloge fausse, note dans un dossier d'essai, filets comptés, aucun jeu ouvert."""
    class Pc:
        now, games, killed, guards, runonce = 0.0, {}, [], [], []
        note = tmp_path / "etat" / "mode-affichage.json"
        names, said, watched, locked = {UI}, [], True, False

        def reveal(self):
            pass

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
    monkeypatch.setattr(ms, "time", p)
    monkeypatch.setattr(dm, "_note_path", lambda: p.note)
    monkeypatch.setattr(dm, "save_tree", lambda app, name, more: tmp_path / name)
    monkeypatch.setattr(dm.fenetres_ui, "montrer", lambda: p.reveal())
    monkeypatch.setattr(dm.fenetres_ui, "regardee", lambda: p.watched)
    monkeypatch.setattr(dm, "lancer_gardien", lambda module, args, say=print: p.guards.append(args))
    monkeypatch.setattr(dm, "runonce", lambda nom, module, args, actif: p.runonce.append(actif))
    monkeypatch.setattr(dm, "processes", lambda: [(name, pid) for pid, (name, _c) in p.games.items()])
    monkeypatch.setattr(dm, "session_locked", lambda: p.locked)
    monkeypatch.setattr(dm, "process_names", lambda: p.names | {name for name, _c in p.games.values()})
    monkeypatch.setattr(dm, "command_line", lambda pid: p.games[pid][1])
    monkeypatch.setattr(dm.subprocess, "run", taskkill)
    return p


def write_note(mode, pid):
    dm._write_note(mode)
    dm._note_path().write_text(dm._note_path().read_text().replace(str(os.getpid()), str(pid)))


# ---------- lire l'application et le jeu ----------
@pytest.mark.parametrize("name, mode", [("OpenXR", "openxr"), ("\ue01c Monitor ", "monitor"), ("Display Mode: OpenXR", "openxr"),
                                        ("Mode d'affichage : Écran", "monitor"), ("Moniteur", "monitor"),
                                        ("Sim Graphics Device: OpenVR", "openvr"),
                                        ("Monitor setup", None), ("Triple Monitor", None), ("Monitor: 60 Hz", None), ("", None)])
def test_mode_nomme_par_un_element(name, mode):
    assert ms.mode_of(name) == mode


def test_modes_nommes_par_la_page():
    """Le même nom sur un texte et sur l'entrée du menu : celle qui se clique d'abord."""
    assert ms.shown([("OpenXR", "Text"), ("OpenXR", "MenuItem"), ("News: OpenXR", "Text"), ("Monitor", "Text")]) \
        == {"openxr": [1, 0], "monitor": [3]} and ms.shown(None) == {}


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
    assert dm.restore(app, pc.say) and app.mode == "openxr" and not app.opened
    assert dm.read_note() is None and pc.runonce == [True, False]
    assert app.history == ["openxr", "monitor", "openxr"]


@pytest.mark.parametrize("label", ["Display", "\ue05b Display", "Affichage", "Display Mode"])
@pytest.mark.parametrize("mark", ["classe", "coche"])
def test_choix_lu_dans_le_menu_referme_aussitot(label, mark):
    app = FakeApp("openvr", label, mark)
    assert ms.Selector(app).read() == "openvr" and app.clicks == ["menu", "menu"] and app.history == ["openvr"]


def test_menu_deja_ouvert_lu_et_referme():
    app = FakeApp()
    app.opened = True
    assert ms.Selector(app).read() == "openxr" and app.clicks == ["menu"] and not app.opened


def test_note_ecrite_avant_de_changer_le_choix(pc):
    app, noted = FakeApp("openxr"), []
    app.history = type("Suivi", (), {"append": lambda _self, _mode: noted.append(dm.read_note())})()
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and noted == [{"mode": "openxr", "pid": os.getpid()}]


def test_deja_sur_l_ecran_rien_n_est_change(pc):
    app = FakeApp("monitor")
    assert dm.force_monitor(app, pc.say) == dm.MONITOR
    assert app.history == ["monitor"] and dm.read_note() is None and pc.guards == pc.runonce == []


def test_choix_qui_ne_change_pas_refuse_avant_de_lancer(pc):
    app = FakeApp("openxr", stuck=True)
    with pytest.raises(dm.NotOnMonitor):
        dm.force_monitor(app, pc.say)
    app.opened = None
    assert dm.restore(app, pc.say) and dm.read_note() is None                    # resté sur OpenXR : rien à remettre


@pytest.mark.parametrize("seconds", [0.3, 4, 15])
def test_application_lente_a_lire(pc, seconds):
    """30/12, 4 s par lecture sur le PC de Quentin : l'écran était bien choisi, et le programme renonçait avant de le voir."""
    app = FakeApp("openxr", slow=(pc, seconds))
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and app.mode == "monitor"
    assert dm.restore(app, pc.say) and app.mode == "openxr" and not app.opened and dm.read_note() is None


def test_changement_que_l_application_ne_confirme_pas(pc):
    """L'écran est choisi, puis plus rien ne distingue l'entrée choisie : la ligne de commande du jeu tranchera. Ensuite
    OpenXR revient, et la note n'est effacée qu'une fois ce choix revu."""
    app = FakeApp("openxr")
    app.look = lambda i: "css" if app.mode == "monitor" else FakeApp.look(app, i)
    assert dm.force_monitor(app, pc.say) is None and app.mode == "monitor" and "sans que l'application le confirme" in pc.said[0]
    assert dm.read_note()["mode"] == "openxr" and pc.guards
    assert dm.restore(app, pc.say) and app.mode == "openxr" and dm.read_note() is None


def test_bouton_inconnu_laisse_le_jeu_trancher(pc):
    app = FakeApp(label="Settings")
    assert dm.force_monitor(app, pc.say) is None
    assert app.clicks == [] and dm.read_note() is None and "non reconnu" in pc.said[0]


@pytest.mark.parametrize("modes, mark", [(MODES, None), (MODES, "parties"), (("Monitor", "OpenXR"), "classe")])
def test_choix_illisible_rien_n_est_change(pc, monkeypatch, modes, mark):
    """Rien ne distingue l'entrée choisie ; les autres viennent de disparaître ; de deux entrées, laquelle n'est pas comme
    l'autre ? On ne saurait pas la rendre."""
    monkeypatch.setattr(sys.modules[__name__], "MODES", modes)
    app = FakeApp(mark=mark)
    selector = ms.Selector(app)
    assert selector.read() is None and [e["name"] for e in selector.menu] == [m for m in modes for _ in (1, 2)]
    assert dm.force_monitor(app, pc.say) is None
    assert app.history == ["openxr"] and not app.opened and dm.read_note() is None


def test_page_couverte_remontree_une_seule_fois(pc):
    """Fenêtre couverte ou écran éteint : le menu ne se montre qu'une fois l'application remise devant."""
    app, shown = FakeApp(hidden=True), []
    pc.reveal = lambda: shown.append(1) or setattr(app, "hidden", False)
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and app.mode == "monitor" and shown == [1] and not app.opened


def test_page_qui_reste_cachee(pc):
    """Rien n'est lancé si la session est verrouillée ; sinon la ligne de commande du jeu tranchera."""
    app = FakeApp(hidden=True)
    assert dm.force_monitor(app, pc.say) is None and not app.opened
    pc.locked = True
    with pytest.raises(dm.NotOnMonitor, match="verrouillée"):
        dm.force_monitor(app, pc.say)


def test_choix_rendu_sans_passer_devant_le_jeu(pc):
    write_note("openxr", os.getpid())
    app, shown = FakeApp("monitor", hidden=True), []
    pc.reveal = lambda: shown.append(1) or setattr(app, "hidden", False)
    pc.games[10] = (SIM, "")
    assert not dm.try_restore(app, pc.say) and shown == [] and dm.read_note()
    pc.games.clear()
    assert dm.try_restore(app, pc.say) and shown == [1] and app.mode == "openxr"


@pytest.mark.parametrize("always", [False, True])
def test_fenetre_illisible_un_instant(pc, always):
    app, reads = FakeApp(), []
    read = app.read
    app.read = lambda: reads.append(1) or (None if always or len(reads) <= 3 else read())
    assert dm.force_monitor(app, pc.say) == (None if always else dm.MONITOR)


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
    assert dm.restore(app, pc.say) and app.history == ["openvr"] and dm.read_note() is None
    write_note("openxr", DEAD_PID)
    dm.force_monitor(app, pc.say)
    assert dm.read_note()["mode"] == "openvr"


def test_gardien_attend_la_chaine_le_jeu_et_l_application(pc, monkeypatch):
    """Chaîne en vie, puis jeu ouvert, puis application fermée, puis couverte : rien. Remise devant : OpenXR revient."""
    write_note("openxr", 777)
    app = FakeApp("monitor")
    monkeypatch.setattr(dm, "pid_vivant", lambda pid: pid == 777 and pc.now < 30)
    pc.games[5] = (SIM, "")
    seen = []

    def sleep(s):
        pc.now += s
        seen.append((pc.now, app.mode))
        if pc.now > 60:
            pc.games.clear()
            pc.names = set()
        if pc.now > 5000:
            pc.names, pc.watched = {UI}, pc.now > 9000
    monkeypatch.setattr(pc, "sleep", sleep)
    dm._watch(make_app=lambda: app)
    assert app.mode == "openxr" and dm.read_note() is None and pc.now > 9000
    assert {mode for now, mode in seen if now <= 9000} == {"monitor"}


def test_gardien_renonce_sans_effacer_la_note(pc):
    """Introuvable, le sélecteur est cherché de moins en moins souvent : des menus s'ouvrent peut-être sous ses yeux."""
    write_note("openxr", DEAD_PID)
    app, starts = FakeApp("monitor", mark=None), []
    app.read = lambda: starts.append(pc.now) or FakeApp.read(app)
    dm._watch(make_app=lambda: app)
    assert dm.read_note()["mode"] == "openxr" and pc.now < 2 * dm.GIVE_UP_S
    assert sum(b - a >= dm.WATCH_S for a, b in zip(starts, starts[1:])) < 15


def test_gardien_ne_defait_pas_une_chaine_qui_vient_de_commencer(pc, monkeypatch):
    """La chaîne prend la note en main pendant que le gardien lit la page : il ne touche à rien."""
    write_note("openxr", 777)
    monkeypatch.setattr(dm, "pid_vivant", lambda pid: pid == 777)
    app = FakeApp("monitor")
    assert not dm.restore(app, pc.say) and app.clicks == [] and dm.read_note()["pid"] == 777


def test_un_seul_programme_clique_a_la_fois(pc, monkeypatch):
    monkeypatch.setattr(dm, "LOCK_S", 0)
    write_note("openxr", DEAD_PID)
    app = FakeApp("monitor")
    with dm.file_lock(dm.LOCK):
        assert not dm.restore(app, pc.say)
        with pytest.raises(dm.NotOnMonitor):
            dm.force_monitor(app, pc.say)
    assert app.clicks == [] and dm.read_note()["pid"] == DEAD_PID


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
    """L'application, de l'accueil à la page Replays, dont la recherche trouve `a.rpy`. Launch lance le jeu avec le
    mode choisi à cet instant, après l'avoir redemandé dans une fenêtre dont le bouton s'appelle `prompt`."""

    def __init__(self, pc, page="replays", search=True, starts=True, prompt=None, **k):
        super().__init__(**k)
        self.pc, self.page, self.search, self.starts, self.row, self.prompt = pc, page, search, starts, 1, prompt
        self.title = True
        self.asleep, self.asking, self.launches = False, False, []

    def _elements(self):
        if self.asleep:                                    # écran éteint : la fenêtre, sans sa page
            return [El("System", "MenuBar"), El("Close", "Button")]
        if self.asking:                                    # la fenêtre cache le reste de la page
            return [El("\ue05a Launch Sim"), *[El("Sim Display Mode")] * self.title, El("Select the display mode for simulation to use."),
                    El(self.mode, "ComboBox"), El("", "Button", "ne plus demander"), El("Don't show me this again"),
                    El("Back", "Button", "back"), El(self.prompt, "Button", "confirm")]
        found = [*super()._elements(), El("Replays", "Hyperlink", "open")]
        if self.page == "replays":
            found += [El("Search", "Edit", "search")] * self.search
            found += [El("a.rpy" if self.row == 2 else f"autre{self.row}.rpy", "DataItem"), El("\ue01eLaunch", "Hyperlink", "launch")]
            found += [El("Next Page", "Button", "next")]
        return found

    def set_value(self, i, text):
        assert self._elements()[i].does == "search" and text == "a"
        self.row = 2
        return True

    def enabled(self, i):
        return True

    def activate(self, i):
        if not self.asking:
            return super().activate(i)
        does = self._elements()[i].does
        assert does in ("back", "confirm")
        self.asking = False
        if does == "confirm":
            self._launch()
        return True

    def _launch(self):
        self.launches.append(self.mode)
        if self.starts:
            self.pc.games[10] = (SIM, f"x -display_mode={self.mode}")

    def invoke(self, i):
        does = self._elements()[i].does
        if does == "open":
            self.page = "replays"
        elif does == "next":
            self.row += 1
        else:
            assert self.row == 2 and does == "launch"
            if self.prompt:
                self.asking = True
            else:
                self._launch()
        return True


@pytest.fixture
def replay(pc, monkeypatch):
    from iretro import fenetres_ui, launch_replay as lr
    monkeypatch.setattr(lr, "time", type("Horloge", (), {"time": staticmethod(pc.monotonic), "sleep": staticmethod(pc.sleep)}))
    monkeypatch.setattr(lr, "save_tree", lambda app, name: name)
    monkeypatch.setattr(lr, "process_running", lambda exe: exe == dm.UI_EXE)
    monkeypatch.setattr(lr, "resolve_replay", lambda r: "a.rpy")
    monkeypatch.setattr(lr, "session_locked", lambda: pc.locked)
    monkeypatch.setattr(fenetres_ui, "garder", lambda ecran: None)
    monkeypatch.setattr(lr, "wait_for_replay", lambda **k: "connexion")

    def run(app):
        monkeypatch.setattr(lr, "App", lambda: app)
        return lr.open_replay(say=pc.say)
    return run


@pytest.mark.parametrize("search", [True, False])                      # par la recherche, sinon page par page
@pytest.mark.parametrize("page", ["home", "replays"])
def test_replay_ouvert_a_l_ecran_et_openxr_deja_rendu(pc, replay, page, search):
    app = ReplayPage(pc, page, search, mode="openxr")
    assert replay(app) == "connexion"
    assert app.launches == ["monitor"] and app.mode == "openxr" and dm.read_note() is None


def test_application_ouverte_sans_fenetre_demarree_de_nouveau(pc, replay, monkeypatch):
    app, starts = ReplayPage(pc, mode="openxr"), []
    read, app.read = app.read, lambda: read() if starts else None
    monkeypatch.setattr("iretro.launch_replay.start_app", lambda ecran, say: starts.append(ecran) or True)
    assert replay(app) == "connexion" and starts == [None] and app.launches == ["monitor"]


def test_page_cachee_remontree_pour_ouvrir_le_replay(pc, replay):
    app = ReplayPage(pc, mode="openxr")
    app.asleep = True
    pc.reveal = lambda: setattr(app, "asleep", False)
    assert replay(app) == "connexion" and app.launches == ["monitor"] and app.mode == "openxr"


def test_page_qui_reste_cachee_dite_session_verrouillee(pc, replay):
    app = ReplayPage(pc)
    app.asleep = True
    assert replay(app) is None                             # une course ratée : elle sera retentée, trois fois au plus
    pc.locked = True
    with pytest.raises(dm.NotOnMonitor, match="verrouillée"):      # le PC en est la cause : aucun essai compté
        replay(app)
    assert app.launches == []


def test_replay_au_choix_illisible_referme_s_il_part_dans_le_casque(pc, replay):
    with pytest.raises(dm.NotOnMonitor):
        replay(ReplayPage(pc, mode="openxr", mark=None))
    assert pc.killed == [10]


@pytest.mark.parametrize("name, title", [("\ue05a Launch Sim", True), ("\ue05a Launch Sim", False), ("button", False)])
def test_mode_redemande_au_lancement_confirme(pc, replay, name, title):
    """La fenêtre « Sim Display Mode » reprend Monitor : confirmée, une seule fois, sans toucher à ses autres boutons."""
    app = ReplayPage(pc, mode="openxr", prompt=name)
    app.title = title
    assert replay(app) == "connexion"
    assert app.launches == ["monitor"] and app.mode == "openxr" and not app.asking


def test_mode_redemande_au_lancement_annule_s_il_propose_le_casque(pc, replay):
    app = ReplayPage(pc, mode="openxr", mark=None, prompt="Launch Sim")
    with pytest.raises(dm.NotOnMonitor, match="rien n'est lancé"):
        replay(app)
    assert app.launches == [] and not app.asking and app.mode == "openxr"


def test_replay_qui_ne_demarre_pas(pc, replay):
    app = ReplayPage(pc, starts=False)
    assert replay(app) is None and "arbre-lancement.json" in pc.said[-1]
    assert app.mode == "monitor" and dm.read_note()["mode"] == "openxr"          # rendu avant de fermer l'application


def test_retro_sort_avec_son_code_et_rend_le_choix_avant_de_fermer(tmp_path, monkeypatch):
    from iretro import ecran_capture, fenetres_ui, fermeture, launch_replay, retro
    done, awake = [], []

    def refuse(*a, **k):
        assert awake == [{"screen": True}]                 # l'écran ne s'éteint pas en cours de route
        raise dm.NotOnMonitor("casque")
    monkeypatch.setattr(retro, "keep_awake", lambda **k: awake.append(k))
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
    assert end.value.code == dm.CODE_NOT_ON_MONITOR and done == ["choix", "place", "fermée"] and awake == [{"screen": True}, {}]
