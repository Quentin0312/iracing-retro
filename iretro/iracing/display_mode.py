"""Le jeu s'ouvre à l'écran pour filmer, jamais dans le casque VR.

Où le jeu s'ouvre (Monitor, OpenXR, OpenVR…) n'est pas dans ses fichiers ini : c'est un choix de
l'application iRacing, fait en haut de sa fenêtre, qu'elle passe au jeu en le lançant
(`-display_mode=monitor`). Quentin joue en OpenXR : sans rien faire, l'analyse s'ouvrait dans son casque.

1. `force_monitor` : juste avant Launch, le choix est lu dans l'application et mis sur Monitor.
2. `check_launch` : le jeu lancé, sa ligne de commande dit où il s'ouvre. Ailleurs qu'à l'écran, ou si
   rien ne le prouve, il est refermé aussitôt et rien n'est filmé (`NotOnMonitor`). Rien n'est supposé.
3. `restore` : le mode n'est lu qu'au lancement, le choix de Quentin revient donc dès que le jeu a démarré.

Filet : le choix d'origine est noté (`etat/mode-affichage.json`) avant d'être changé. Si la chaîne meurt
avant l'étape 3, un gardien, ou l'ouverture de session suivante, le remet dès que l'application iRacing est
ouverte, puisqu'il ne se règle que là. La note vaut mieux que ce que l'application montre : une
chaîne qui passe après une chaîne tuée rend bien OpenXR, pas le Monitor resté.

  python -m iretro.iracing.display_mode           ce que l'application et le jeu ouverts disent (ne change rien)
  python -m iretro.iracing.display_mode --essai   passe sur Monitor puis remet le choix, sans lancer le jeu ; et
                                                  recommence avec un programme tué en route
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Collection
from pathlib import Path

from ..fermeture import SIM_EXE, UI_EXE
from ..file_lock import file_lock
from ..filet import commande_python, lancer_gardien, pid_vivant, reparer_runonce, runonce
from ..formats import read_file, remove_file, write_bytes_atomic
from .app_ui import MIN_NODES, NO_WINDOW, App, letters, save_tree
from .running import command_line, process_names, processes

MONITOR = "monitor"
MODES = (MONITOR, "oculus", "openvr", "openxr", "cloudxr")
MODE_NAME = re.compile(rf"(?:simulator|current|display|mode|is)*({'|'.join(MODES)})(?:display|mode)*")
CLICKABLE = {"Button", "SplitButton", "ComboBox", "MenuItem", "ListItem", "RadioButton", "CheckBox", "Hyperlink", "TabItem"}
LAUNCHER_EXE = "start_protected_game.exe"      # l'anti-triche, qui lance le jeu et reçoit les mêmes arguments

CODE_NOT_ON_MONITOR = 7      # code de retro : le jeu ne s'ouvre pas à l'écran, la course n'y est pour rien
POLL_S = 0.4
FIND_S = 3.0                 # le sélecteur est sur toutes les pages : absent au bout de ce temps, il n'est pas reconnu
MENU_S = 2.0                 # le menu met un instant à s'ouvrir ; recliquer trop tôt le refermerait
SWITCH_S = 20.0              # une dizaine d'essais
LOCK_S = 90.0                # le temps qu'une autre chaîne mette l'écran : lancer son gardien peut prendre une minute
START_S = 300.0              # l'application peut mettre longtemps à lancer le jeu
UNREADABLE_S = 5.0           # jeu ouvert depuis ce temps sans que Windows donne sa ligne de commande
QUIET_S = 5.0                # jeu refermé pour de bon : ni lui ni son lanceur depuis ce temps
STOP_S = 40.0
WATCH_S = 3.0
GIVE_UP_S = 600.0            # application ouverte et lisible, choix introuvable : le gardien renonce
CUT_S = 90.0                 # essai : le temps laissé au gardien

RUNONCE_NAME = "iRetroRemettreModeAffichage"
MODULE = "iracing.display_mode"
LOCK = "iretro-mode-affichage.lock"
TREE_FILE = "arbre-mode-affichage.json"        # dans iRacingRetro/diagnostics


class NotOnMonitor(RuntimeError):
    """Rien ne prouve que le jeu s'ouvre à l'écran : on ne filme pas, il est peut-être dans le casque."""


# ---------- fonctions pures ----------
def mode_of(name: str) -> str | None:
    """Le mode que nomme un élément : « OpenXR », ou « Display Mode: OpenXR » ; None pour tout autre texte."""
    m = MODE_NAME.fullmatch(letters(name))
    return m.group(1) if m else None


def shown(nodes) -> dict[str, list[int]]:
    """Les modes que l'application nomme : {mode: index des éléments}, ceux faits pour être cliqués d'abord."""
    found: dict[str, list[int]] = {}
    for i, (name, _type) in enumerate(nodes or []):
        mode = mode_of(name)
        if mode:
            found.setdefault(mode, []).append(i)
    return {mode: sorted(elements, key=lambda i: nodes[i][1] not in CLICKABLE) for mode, elements in found.items()}


def current(nodes) -> str | None:
    """Le mode choisi. Menu fermé, le sélecteur est seul à en nommer un ; plusieurs (menu ouvert), on ne sait pas."""
    modes = shown(nodes)
    return next(iter(modes)) if len(modes) == 1 else None


def mode_in(command: str | None) -> str | None:
    """Le mode reçu par le jeu : `"-display_mode=openxr"` -> « openxr »."""
    m = re.search(r'-display_mode[=\s"]+([^\s"]+)', command or "", re.I)
    return m.group(1).lower() if m else None


# ---------- note du choix d'origine ----------
def _note_path() -> Path:
    from ..common import DATA_DIR
    return DATA_DIR / "etat" / "mode-affichage.json"


def read_note() -> dict | None:
    """{"mode": choix de Quentin à remettre, "pid": qui s'en occupe}, None s'il n'y a rien à remettre."""
    try:
        note = json.loads(read_file(_note_path()))
    except (FileNotFoundError, ValueError):
        return None
    return note if isinstance(note, dict) and note.get("mode") in MODES else None


def pending() -> bool:
    """Reste-t-il un choix à remettre ? Ne lève jamais ; note inaccessible : oui, par prudence."""
    try:
        return read_note() is not None
    except OSError:
        return True


def _write_note(mode: str) -> None:
    write_bytes_atomic(_note_path(), json.dumps({"mode": mode, "pid": os.getpid()}).encode("utf-8"))


def _clear_note() -> None:
    remove_file(_note_path())
    runonce(RUNONCE_NAME, MODULE, ["--remettre"], False)


def _in_other_hands(note: dict) -> bool:
    """Une autre chaîne, vivante, a pris ce choix en charge : ne pas le remettre sous ses pieds."""
    pid = note.get("pid")
    return isinstance(pid, int) and pid != os.getpid() and pid_vivant(pid)


# ---------- l'application ----------
def _wait(condition: Callable, delay_s: float):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois le délai passé."""
    end = time.monotonic() + delay_s
    while not (value := condition()) and time.monotonic() < end:
        time.sleep(POLL_S)
    return value


def _choose(app, mode: str) -> bool:
    """Choisit `mode` dans l'application ; True seulement si elle l'affiche ensuite. Un même nom est souvent porté par
    plusieurs éléments emboîtés, dont un seul réagit au clic : chaque essai prend le suivant."""
    end = time.monotonic() + SWITCH_S
    clicks: Counter[bool] = Counter()
    while time.monotonic() < end:
        nodes = app.read()
        modes = shown(nodes)
        if current(nodes) == mode:
            return True
        if mode in modes:                                  # menu ouvert : l'entrée voulue
            targets, done = modes[mode], lambda: current(app.read()) == mode
        else:                                              # le sélecteur, qui ouvre le menu
            targets, done = next(iter(modes.values()), []), lambda: mode in shown(app.read())
        turn = clicks[mode in modes]
        clicks[mode in modes] += 1
        if targets and app.activate(targets[turn % len(targets)]):
            _wait(done, MENU_S)
        else:
            time.sleep(POLL_S)
    return False


def force_monitor(app, say=print) -> str | None:
    """Le jeu lancé ensuite par l'application s'ouvrira à l'écran. Renvoie MONITOR si elle l'affiche, None si
    son sélecteur n'est pas reconnu (`check_launch` tranchera). NotOnMonitor si le choix n'a pas pu être changé."""
    with file_lock(LOCK, wait_s=LOCK_S) as mine:           # un gardien est peut-être en train de remettre le choix
        if not mine:
            raise NotOnMonitor("Un autre programme règle déjà où le jeu s'ouvre : rien n'est filmé.")
        note = read_note()                                 # reste d'une chaîne tuée : Monitor n'est pas son choix
        if note:
            _write_note(note["mode"])                      # à nous de le rendre : son gardien attend notre fin
        seen = _wait(lambda: current(app.read()), FIND_S)
        if seen is None:
            where = save_tree(app, TREE_FILE)
            say(f"Choix écran ou casque VR non reconnu dans l'application iRacing (ce qu'elle montre : {where}) : "
                "vérifié au lancement du jeu.")
            return None
        if seen != MONITOR:
            _write_note(seen)                              # noté avant d'être changé
        elif note is None:
            return MONITOR
        runonce(RUNONCE_NAME, MODULE, ["--remettre"], True)                    # PC coupé net
        lancer_gardien(MODULE, ["--gardien"], say)                             # chaîne plantée
        if seen == MONITOR:
            return MONITOR
        if _choose(app, MONITOR):
            say(f"iRacing réglé sur {seen} : le jeu s'ouvrira à l'écran, ce choix est remis juste après.")
            return MONITOR
        save_tree(app, TREE_FILE)
    raise NotOnMonitor(f"iRacing est réglé sur {seen} et n'a pas pu être mis sur l'écran : rien n'est filmé, "
                       "le jeu s'ouvrirait dans le casque VR.")


def restore(app, say=print) -> bool:
    """Remet le choix noté dans l'application ouverte. True s'il ne reste rien à remettre : c'est fait, ou Quentin
    a déjà choisi lui-même un autre mode que Monitor."""
    if read_note() is None:
        return True
    with file_lock(LOCK, wait_s=LOCK_S) as mine:
        note = read_note()
        if note is None:
            return True
        if not mine or _in_other_hands(note):              # relue sous le verrou : une chaîne a pu commencer entre-temps
            return False
        if current(app.read()) in (None, MONITOR) and not _choose(app, note["mode"]):
            return False
        _clear_note()
    say(f"iRacing : choix {note['mode']} retrouvé.")
    return True


def try_restore(app=None, say=print) -> bool:
    """`restore`, sans jamais lever : dès que le jeu a démarré, et encore avant de fermer l'application si ça n'a pas
    marché pendant son chargement. Raté, le gardien le fait quand l'application est ouverte."""
    try:
        if read_note() is None or (UI_EXE.lower() in process_names() and restore(app or App(), say)):
            return True
        runonce(RUNONCE_NAME, MODULE, ["--remettre"], True)
        why = ""
    except Exception as e:  # noqa: BLE001
        why = f" ({e})"
    say(f"iRacing : choix écran ou casque VR pas encore remis{why}, au plus tard à la prochaine ouverture de l'application.")
    return False


# ---------- le jeu lancé ----------
def game_pids() -> set[int]:
    """Le jeu et les lanceurs déjà là, à relever avant de lancer : restés d'une course, ils ne disent rien du jeu à venir."""
    return {pid for name, pid in processes() if name in (SIM_EXE.lower(), LAUNCHER_EXE)}


def _game(ignore: Collection[int]) -> tuple[bool, list[tuple[int, str | None]]]:
    """(le jeu est-il ouvert, [(pid, mode reçu)] du jeu et de son lanceur), sans les programmes `ignore`."""
    names = (SIM_EXE.lower(), LAUNCHER_EXE)
    found = [(name, pid, mode_in(command_line(pid))) for name, pid in processes() if name in names and pid not in ignore]
    # Le lanceur d'anti-triche porte le même nom pour d'autres jeux : compté seulement s'il dit son mode.
    return any(name == names[0] for name, _, _ in found), [(p, m) for name, p, m in found if name == names[0] or m]


def _stop_game(ignore: Collection[int]) -> None:
    """Referme le jeu qu'on vient de lancer, même s'il n'est qu'à moitié parti."""
    end = time.monotonic() + STOP_S
    quiet = time.monotonic()
    while time.monotonic() < end and time.monotonic() - quiet < QUIET_S:
        for pid, _mode in _game(ignore)[1]:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
            quiet = time.monotonic()
        time.sleep(POLL_S)


def check_launch(selected: str | None, already: Collection[int] = (), say=print,
                 tick: Callable[[], object] = lambda: None) -> bool:
    """Attend que le jeu démarre et prouve qu'il s'ouvre à l'écran : par sa ligne de commande, qui fait foi, ou,
    si Windows ne la donne pas, par le choix `selected` affiché avant son lancement (`force_monitor`). Sinon il est
    refermé, et NotOnMonitor levée. False s'il n'a pas démarré.
    `already` : `game_pids()` d'avant le lancement. `tick` : appelé à chaque tour d'attente."""
    end = time.monotonic() + START_S
    opened = None
    while time.monotonic() < end:
        tick()
        running, game = _game(already)
        modes = {mode for _pid, mode in game if mode}
        if modes - {MONITOR}:
            _stop_game(already)
            raise NotOnMonitor(f"Le jeu s'est ouvert en {', '.join(sorted(modes - {MONITOR}))}, pas à l'écran : refermé, "
                               "rien n'est filmé.")
        if modes:
            say("Le jeu s'ouvre à l'écran (vérifié sur sa ligne de commande).")
            return True
        if running:
            opened = opened if opened is not None else time.monotonic()
            if time.monotonic() - opened >= UNREADABLE_S:
                break
        time.sleep(POLL_S)
    else:
        return False
    if selected == MONITOR:
        say("Le jeu s'ouvre à l'écran (choix affiché par l'application iRacing).")
        return True
    _stop_game(already)
    raise NotOnMonitor("Impossible de savoir si le jeu s'ouvre à l'écran ou dans le casque VR : refermé, rien n'est filmé.")


# ---------- filet ----------
def reparer_filet(say=print) -> None:
    """Entrée RunOnce laissée par une chaîne tuée net, dont le script a disparu."""
    done = reparer_runonce(RUNONCE_NAME, MODULE, ["--remettre"], read_note() is not None)
    if done:
        say(f"Choix écran ou casque VR : remise à l'ouverture de session {done}.")


def _watch(make_app=App) -> None:
    """Gardien, ou ouverture de session : la chaîne finie, remet le choix dès que l'application iRacing est ouverte
    et sa page visible. Le jeu ouvert (Quentin en course), il ne fait rien."""
    app, tried_s = None, 0.0
    while pending() and tried_s < GIVE_UP_S:
        begun, tried = time.monotonic(), False
        try:
            note, names = read_note(), process_names()
            if note and not _in_other_hands(note) and UI_EXE.lower() in names and SIM_EXE.lower() not in names:
                app = app or make_app()
                tried = len(app.read() or []) > MIN_NODES  # sinon elle démarre, ou elle est réduite
                if tried and restore(app, say=lambda _m: None):
                    return
        except Exception:  # noqa: BLE001  (Windows occupé, session verrouillée : au tour suivant)
            app, tried = None, True
        time.sleep(WATCH_S)
        if tried:
            tried_s += time.monotonic() - begun


# ---------- essais ----------
def _report() -> None:
    app = App()
    nodes = app.read()
    if nodes is None:
        print("Application iRacing : pas ouverte.")
    else:
        print(f"Application iRacing : {current(nodes) or 'choix non reconnu'}. Éléments qui nomment un mode : "
              f"{[nodes[i] for elements in shown(nodes).values() for i in elements]}. Tout ce qu'elle montre : "
              f"{save_tree(app, TREE_FILE)}")
    for name, pid in processes():
        if name in (SIM_EXE.lower(), LAUNCHER_EXE):
            command = command_line(pid)
            print(f"{name} : ligne de commande {'illisible' if command is None else 'lue'}, mode {mode_in(command)}.")
    print(f"Choix à remettre : {(read_note() or {}).get('mode', 'aucun')}.")


def _try_out() -> bool:
    """Deux allers-retours sans lancer le jeu : l'un normal, l'autre avec un programme tué juste après être passé sur
    Monitor, que son gardien doit rattraper. L'application est ouverte, réglée sur le casque VR."""
    app = App()
    before = _wait(lambda: current(app.read()), FIND_S)
    if before in (None, MONITOR):
        print(f"Ouvrir l'application iRacing et y choisir OpenXR (lu : {before}), puis relancer.")
        _report()
        return False
    try:
        forced = force_monitor(app)
    except NotOnMonitor as e:
        print(e)
        forced = None
    restore(app)
    after = current(app.read())
    print(f"Aller-retour : {before}, {forced}, {after}.")
    if (forced, after) != (MONITOR, before):
        return False
    subprocess.run(commande_python(MODULE, ["--essai-coupure"]), creationflags=NO_WINDOW)
    cut, begun = current(app.read()), time.monotonic()
    _wait(lambda: not pending(), CUT_S)
    after = current(app.read())
    print(f"Programme tué en route : {before}, {cut}, {after} (remis en {time.monotonic() - begun:.0f} s).")
    return (cut, after) == (MONITOR, before)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--essai", action="store_true", help="passe sur Monitor puis remet le choix, sans lancer le jeu")
    g.add_argument("--remettre", action="store_true", help="remet le choix noté dès que l'application est ouverte")
    g.add_argument("--gardien", type=int, help=argparse.SUPPRESS)
    g.add_argument("--essai-coupure", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.remettre:
        note = read_note()
        runonce(RUNONCE_NAME, MODULE, ["--remettre"], note is not None)   # Windows l'oublie en la lançant
        if note:
            _write_note(note["mode"])        # le numéro noté date d'avant le redémarrage : un autre programme a pu le prendre
    if a.remettre or a.gardien:
        return _watch()
    if a.essai_coupure:
        force_monitor(App(), say=lambda _m: None)
        os._exit(1)                          # comme un programme tué : rien de remis, rien de rangé
    if a.essai:
        sys.exit(0 if _try_out() else 1)
    _report()


if __name__ == "__main__":
    main()
