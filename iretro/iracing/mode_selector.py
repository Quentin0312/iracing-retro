"""Le choix « où le jeu s'ouvre » de l'application iRacing, lu et changé (`display_mode` dit quand et pourquoi).

D'après l'aide d'iRacing et ses images (https://support.iracing.com/support/solutions/articles/31000164651) :

- en haut à droite, un bouton sans texte, un écran ou un casque ; sa bulle dit « Display Mode: Monitor » ;
- il ouvre le menu « Select Display Mode » : Monitor, Oculus, OpenVR, OpenXR, l'entrée choisie cochée ;
- au lancement du jeu, la fenêtre « Sim Display Mode » redemande le mode, sauf si on lui a dit de ne plus se montrer.

Le bouton est reconnu à ce qu'il dit, sinon à ce qu'il ouvre : ouvrir un menu ne change rien. Un choix qui ne se lit pas
avec certitude vaut None, jamais une supposition.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable

from .app_ui import letters

MONITOR = "monitor"
MODES = (MONITOR, "oculus", "openvr", "openxr", "cloudxr")
MODE_NAME = re.compile(rf"(?:sim|simulator|current|display|mode|is)*({'|'.join(MODES)})(?:display|mode)*")
CLICKABLE = {"Button", "SplitButton", "ComboBox", "MenuItem", "ListItem", "RadioButton", "CheckBox", "Hyperlink", "TabItem"}
ICON_ONLY = {"", "button", "menu", "options", "icon"}      # nom d'un bouton sans texte, dit ou non par la page
PROMPT, LAUNCH, BACK = "simdisplaymode", "launchsim", "back"

POLL_S = 0.4
FIND_S = 3.0                 # le sélecteur est sur toutes les pages : absent au bout de ce temps, il n'est pas reconnu
MENU_S = 2.0                 # le menu met un instant à s'ouvrir ; recliquer trop tôt le refermerait
SWITCH_S = 20.0              # une dizaine d'essais
MOST_POPUPS = 8              # boutons sans texte essayés : le sélecteur est dans la première rangée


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
    """Le mode que dit le sélecteur, menu fermé : le seul nommé. Plusieurs (menu ouvert) ou aucun, on ne sait pas."""
    modes = shown(nodes)
    return next(iter(modes)) if len(modes) == 1 else None


# ---------- le menu du sélecteur ----------
def wait(condition: Callable, delay_s: float):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois le délai passé."""
    end = time.monotonic() + delay_s
    while not (value := condition()) and time.monotonic() < end:
        time.sleep(POLL_S)
    return value


def _openers(app, nodes) -> list[int]:
    """Ce qui peut ouvrir le menu, le plus sûr d'abord : ce qui nomme le mode (souvent plusieurs éléments emboîtés, dont un
    seul réagit), un bouton à menu qui parle d'affichage, puis ceux sans texte, de haut en bas et de droite à gauche."""
    named = [i for elements in shown(nodes).values() for i in elements]

    def rank(i):
        left, top, _right, bottom = app.where(i)
        return "display" not in letters(nodes[i][0]), top + bottom, -left

    def possible(i):
        name = nodes[i][0]
        return "display" in letters(name) or (letters(name) in ICON_ONLY and not any(c.isdigit() for c in name))
    popups = [i for i, opened in app.popups().items() if not opened and i not in named and possible(i)]
    return named + sorted(popups, key=rank)[:MOST_POPUPS]


def _open_menu(app) -> Callable[[], None] | None:
    """Ouvre le menu du sélecteur, sans rien y choisir. Renvoie de quoi le refermer, None s'il n'a pas été trouvé."""
    turn = 0
    while True:
        nodes = app.read()
        if len(shown(nodes)) > 1:
            return lambda: None                            # déjà ouvert : laissé comme il est
        openers = _openers(app, nodes)
        if turn >= len(openers):
            return None
        close = app.open(openers[turn])
        if close and wait(lambda: len(shown(app.read())) > 1, MENU_S):
            return close
        if close:
            close()                                        # c'était le menu d'un autre bouton
        turn += 1


def _ticked(app) -> str | None:
    """Menu ouvert : l'entrée cochée. À défaut d'une coche connue de Windows, la seule qui porte une icône de plus."""
    nodes = app.read()
    entries = shown(nodes)
    ticked = [mode for mode, elements in entries.items() if any(app.picked(i) for i in elements)]
    if not ticked:
        icons = {mode: max(sum(not c.isalnum() and not c.isspace() for c in nodes[i][0]) for i in elements)
                 for mode, elements in entries.items()}
        ticked = [mode for mode, n in icons.items() if n == max(icons.values())]
    return ticked[0] if len(ticked) == 1 else None


def read_mode(app, wait_s: float = FIND_S) -> str | None:
    """Le mode choisi : dit par le sélecteur, sinon coché dans son menu, refermé aussitôt. None s'il n'est pas reconnu."""
    def look():
        mode = current(app.read())
        if mode:
            return mode
        close = _open_menu(app)
        if close is None:
            return None
        mode = _ticked(app)
        close()
        return mode
    return wait(look, wait_s)


def choose(app, mode: str) -> bool:
    """Choisit `mode` dans l'application ; True seulement si elle l'affiche ensuite."""
    end, turn = time.monotonic() + SWITCH_S, 0
    while time.monotonic() < end:
        if current(app.read()) == mode:
            return True
        close = _open_menu(app)
        if close is None:
            time.sleep(POLL_S)
            continue
        if _ticked(app) == mode:
            close()
            return True
        entries = shown(app.read()).get(mode)
        if entries:
            app.activate(entries[turn % len(entries)])
            turn += 1
            wait(lambda: len(shown(app.read())) < 2, MENU_S)
        close()
    return False


# ---------- la fenêtre « Sim Display Mode » ----------
def answer_prompt(app, turn: int = 0) -> bool | None:
    """La fenêtre qui redemande le mode au lancement : None si elle n'est pas là. Elle reprend le choix déjà fait :
    confirmée (True), ou annulée (False) si elle ne propose qu'un casque. `turn` : essais déjà faits."""
    nodes = app.read() or []
    names = [letters(name) for name, _type in nodes]
    if PROMPT not in names:
        return None
    start = names.index(PROMPT)
    modes = shown(nodes[start:])
    confirm = MONITOR in modes or not modes                # ne le dit pas : la ligne de commande du jeu tranchera
    buttons = [i for i, name in enumerate(names) if i > start and name == (LAUNCH if confirm else BACK)]
    buttons.sort(key=lambda i: (nodes[i][1] not in CLICKABLE, -i))
    if buttons and app.activate(buttons[turn % len(buttons)]):
        wait(lambda: PROMPT not in {letters(name) for name, _type in app.read() or []}, MENU_S)
    return confirm
