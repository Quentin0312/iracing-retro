"""Le jeu s'ouvre à l'écran pour filmer, et le choix de Quentin (OpenXR) revient, même après un arrêt brutal.
L'application iRacing est imitée ; avec de vrais programmes sous Windows : test_display_mode_windows.py."""
from __future__ import annotations

import os
from dataclasses import dataclass

import pytest

from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms

DEAD_PID = 2 ** 22 + 12345
SIM, UI = dm.SIM_EXE.lower(), dm.UI_EXE.lower()
MODES = ("Monitor", "Oculus", "OpenVR", "OpenXR")


@dataclass
class El:
    """Un élément de la page. `does` : le menu qu'il ouvre et ferme, ou le mode qu'il choisit. `popup` : dit s'il est ouvert."""
    name: str
    type: str = "Text"
    does: str | None = None
    popup: bool | None = None
    picked: bool = False
    left: int = 0
    top: int = 0


FILLER = [El(f"élément {i}") for i in range(app_ui.MIN_NODES + 5)]


class FakeApp:
    """L'application : un sélecteur qui nomme le mode, et le menu qu'il ouvre. `selector` et `entry` : les éléments
    emboîtés qui portent chacun ce nom, dont seul celui marqué d'un astérisque réagit au clic."""

    def __init__(self, mode="openxr", known=True, stuck=False, selector=("Button*", "Text"), entry=("MenuItem*",)):
        self.mode, self.known, self.stuck, self.selector, self.entry = mode, known, stuck, selector, entry
        self.opened, self.clicks, self.history = None, 0, [mode]

    def _elements(self):
        label = "\ue01c " + self.mode.upper() if self.known else "élément inconnu"
        found = [*FILLER, *(El(label, t.rstrip("*"), "menu" if "*" in t else None) for t in self.selector)]
        if self.opened == "menu" and self.known:
            found += [El(m, t.rstrip("*"), m.lower() if "*" in t else None) for m in MODES for t in self.entry]
        return found

    def read(self):
        return [(e.name, e.type) for e in self._elements()]

    def popups(self):
        return {i: e.popup for i, e in enumerate(self._elements()) if e.popup is not None}

    def picked(self, i):
        return self._elements()[i].picked

    def where(self, i):
        e = self._elements()[i]
        return [e.left, e.top, e.left + 30, e.top + 30]

    def open(self, i):
        self.activate(i)
        return lambda: self.activate(i)

    def activate(self, i):
        self.clicks += 1
        does = self._elements()[i].does
        if does == "menu":
            self.opened = None if self.opened else "menu"
        elif does:
            self.opened = None
            if not self.stuck:
                self.mode = does
                self.history.append(self.mode)
        return True


class IconApp(FakeApp):
    """L'application comme la montre l'aide d'iRacing : le sélecteur n'est qu'une icône parmi d'autres boutons, l'entrée
    choisie de son menu est cochée. `label` : ce que la page dit du bouton. `mark` : ce que Windows sait de la coche.
    Un bouton se dit encore ouvert un instant après s'être refermé. `hidden` : page couverte, ses menus ne se montrent pas.
    `tooltip` : la bulle du sélecteur, affichée tant que la souris reste dessus."""

    def __init__(self, mode="openxr", label="", mark="picked", hidden=False, tooltip=False, **k):
        super().__init__(mode=mode, **k)
        self.label, self.mark, self.hidden, self.tried, self.late = label, mark, hidden, [], (None, 0)
        self.tooltip = tooltip

    def read(self):
        self.late = (self.late[0], self.late[1] - 1)
        return super().read()

    def _elements(self):
        def button(name, does, left, top=40):
            return El(name, "Button", does, self.opened == does or self.late[0] == does and self.late[1] > 0, left=left, top=top)
        found = [button("", "cloche", 700), El("\ue05d107", "Button", "mises à jour", left=750, top=40),
                 button(self.label, "menu", 800), button("\ue05f$899.05", "solde", 850), button("Cart", "panier", 900),
                 button("", "profil", 950), *FILLER, button("", "colonnes", 980, 300)]
        found += [El("Display Mode: " + self.mode.upper(), "50022")] * (self.tooltip or self.hidden and self.opened == "menu")
        if self.hidden:
            return found
        if self.opened == "menu":
            found.append(El("Select Display Mode"))
            for m in MODES:
                on = m.lower() == self.mode
                icons = "\ue05e" * (on and self.mark == "icône") + ("\ue05a" if m == "Monitor" else "\ue05b" * (self.mark != "décor"))
                found += [El(icons + m, "RadioButton", m.lower(), picked=on and self.mark == "picked"), El(m)]
        return found + [El("Sign Out", "MenuItem", "sortie")] * (self.opened == "profil")

    def open(self, i):
        e = self._elements()[i]
        assert e.popup is False, e
        self.opened = e.does
        self.tried.append(e.does)

        def close():
            self.late = (self.opened, 3)
            self.opened = None if self.opened == e.does else self.opened
        return close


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


def test_choix_lu_sans_ouvrir_de_menu_seulement_s_il_est_ecrit():
    assert ms.said([("Display Mode: OpenXR", "Button"), ("Monitor", "MenuItem")]) == "openxr"
    assert ms.said([("OpenXR", "Hyperlink"), ("News: OpenXR", "Text")]) is None                # un texte de la page, pas le choix
    assert ms.said([("Display Mode: OpenXR", "Text"), ("Display Mode: Monitor", "Text")]) is None and ms.said(None) is None
    assert ms.shown([("OpenXR", "Text"), ("OpenXR", "Button")]) == {"openxr": [1, 0]}          # le bouton d'abord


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


@pytest.mark.parametrize("selector, entry", [(("Button*", "Text"), ("Text*",)),
                                             (("Button", "Hyperlink*", "Text"), ("ListItem", "Hyperlink*", "Text")),
                                             (("Group", "ComboBox*", "Text"), ("Custom", "Group", "Text*"))])
def test_seul_un_des_elements_emboites_reagit_au_clic(pc, selector, entry):
    app = FakeApp("openxr", selector=selector, entry=entry)
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and dm.restore(app, pc.say)
    assert app.history == ["openxr", "monitor", "openxr"] and not app.opened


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


@pytest.mark.parametrize("app", [FakeApp(known=False), FakeApp(selector=("Text*",))])        # absent, ou un simple texte
def test_selecteur_inconnu_laisse_le_jeu_trancher(pc, app):
    assert dm.force_monitor(app, pc.say) is None
    assert app.clicks == 0 and dm.read_note() is None and "non reconnu" in pc.said[0]


@pytest.mark.parametrize("label", ["", "\ue05b", "button", "Display Mode", "Mode d'affichage", "Graphics device"])
@pytest.mark.parametrize("mark", ["picked", "icône"])
def test_selecteur_sans_texte_lu_dans_son_menu(pc, label, mark):
    """Le vrai : une icône, dont le menu dit le choix. Il est refermé après chaque lecture, et les menus voisins ne
    s'ouvrent que s'ils peuvent être lui : jamais la cloche, le panier ni la page."""
    app = IconApp("openxr", label, mark)
    assert ms.Selector(app).read() == "openxr" and not app.opened and app.history == ["openxr"]
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and app.mode == "monitor" and not app.opened
    assert dm.restore(app, pc.say) and app.history == ["openxr", "monitor", "openxr"] and not app.opened
    assert dm.read_note() is None and set(app.tried) == ({"menu"} if ms.about_display(label) else {"profil", "menu"})
    assert app.tried.count("profil") in (0, 3)             # une fois trouvé, il est rouvert sans repasser par les autres


@pytest.mark.parametrize("label", ["", "Display Mode"])
def test_page_couverte_remontree_une_seule_fois(pc, label):
    """Fenêtre couverte ou écran éteint : le menu ne se montre qu'une fois l'application remise devant."""
    app, shown = IconApp("openxr", label, hidden=True), []
    pc.reveal = lambda: shown.append(1) or setattr(app, "hidden", False)
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and app.mode == "monitor" and shown == [1]


def test_page_qui_reste_cachee_refusee_avant_de_lancer(pc):
    """Session verrouillée : la bulle du bouton dit OpenXR, son menu ne se montre pas."""
    pc.reveal, pc.locked = lambda: None, True
    with pytest.raises(dm.NotOnMonitor, match="openxr.*verrouillée"):
        dm.force_monitor(IconApp("openxr", hidden=True), pc.say)


def test_choix_rendu_sans_passer_devant_le_jeu(pc):
    write_note("openxr", os.getpid())
    app, shown = IconApp("monitor", hidden=True), []
    pc.reveal = lambda: shown.append(1) or setattr(app, "hidden", False)
    pc.games[10] = (SIM, "")
    assert not dm.try_restore(app, pc.say) and shown == [] and dm.read_note()
    pc.games.clear()
    assert dm.try_restore(app, pc.say) and shown == [1] and app.mode == "openxr"


def test_bulle_deja_affichee_pas_prise_pour_la_reponse_d_un_autre_bouton(pc):
    app = IconApp("openxr", tooltip=True)                  # la souris est restée sur l'icône
    assert dm.force_monitor(app, pc.say) == dm.MONITOR and dm.restore(app, pc.say)
    assert app.history == ["openxr", "monitor", "openxr"] and app.tried == ["profil", "menu"] * 2      # une fois par lecture


def test_menu_deja_ouvert_lu_sur_son_bouton_et_laisse_ouvert():
    app = IconApp("openxr", label="\ue05b OpenXR", mark=None)
    app.opened = "menu"
    assert ms.Selector(app).read() == "openxr" and app.opened == "menu" and app.tried == []


def test_icone_de_decor_pas_prise_pour_une_coche(pc):
    """Seule l'entrée Monitor porte une icône : rien ne dit le choix, et surtout pas que c'est l'écran."""
    app = IconApp("openxr", mark="décor")
    assert dm.force_monitor(app, pc.say) is None and app.history == ["openxr"]


@pytest.mark.parametrize("always", [False, True])
def test_fenetre_illisible_un_instant(pc, always):
    app, reads = IconApp("openxr"), []
    read = app.read
    app.read = lambda: reads.append(1) or (None if always or len(reads) <= 3 else read())
    assert dm.force_monitor(app, pc.say) == (None if always else dm.MONITOR)


def test_selecteur_sans_texte_deja_sur_l_ecran(pc):
    app = IconApp("monitor")
    assert dm.force_monitor(app, pc.say) == dm.MONITOR
    assert app.history == ["monitor"] and not app.opened and dm.read_note() is None


def test_coche_illisible_rien_n_est_change(pc):
    """Le menu est trouvé mais ne dit pas quelle entrée est choisie : on ne saurait pas la rendre."""
    app = IconApp("openxr", mark=None)
    assert dm.force_monitor(app, pc.say) is None
    assert app.history == ["openxr"] and not app.opened and dm.read_note() is None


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
    app, starts = IconApp("monitor", mark=None), []
    app.read = lambda: starts.append(pc.now) or IconApp.read(app)
    dm._watch(make_app=lambda: app)
    assert dm.read_note()["mode"] == "openxr" and pc.now < 2 * dm.GIVE_UP_S
    assert sum(b - a >= dm.WATCH_S for a, b in zip(starts, starts[1:])) < 15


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
class ReplayPage(IconApp):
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
