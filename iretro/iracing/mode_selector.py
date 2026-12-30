"""Le choix « où le jeu s'ouvre » de l'application iRacing, lu et changé (`display_mode` dit quand et pourquoi).

Relevé dans la vraie application le 30/12 :

- en haut à droite, un bouton « Display », l'icône d'un écran ou d'un casque ; rien ne dit à Windows qu'il ouvre un menu ;
- ce menu : Monitor, Oculus, OpenVR, OpenXR, CloudXR. L'entrée choisie n'y est pas cochée pour Windows, seulement dessinée
  autrement : elle seule n'a pas la classe des autres.

D'après l'aide d'iRacing (https://support.iracing.com/support/solutions/articles/31000164651), au lancement du jeu la fenêtre
« Sim Display Mode » redemande le mode, sauf si on lui a dit de ne plus se montrer.

Un choix qui ne se lit pas avec certitude vaut None, jamais une supposition. Couverte, réduite ou écran éteint, l'application
ne dessine plus sa page : le bouton répond, et son menu ne se montre pas.
"""
from __future__ import annotations

import time
from collections.abc import Callable

from .app_ui import find_by_label, letters

MONITOR = "monitor"
MODES = (MONITOR, "oculus", "openvr", "openxr", "cloudxr")
MODE_NAMES = {**{mode: mode for mode in MODES}, "moniteur": MONITOR, "ecran": MONITOR}   # l'application se traduit
BUTTON_LABELS = {"display", "displaymode", "affichage", "modedaffichage"}
ABOUT_DISPLAY = ("display", "affichage", "mode", "graphi", "device", "monitor", "screen", "ecran", "headset", "casque")
CLICKABLE = {"Button", "SplitButton", "ComboBox", "MenuItem", "ListItem", "RadioButton", "CheckBox", "Hyperlink", "TabItem"}
NAMELESS = {"", "button", "menu", "options", "icon"}       # nom d'un bouton sans texte, dit ou non par la page
PROMPT = ("simdisplaymode", "selectthedisplaymode")        # son titre, absent selon la version, et la phrase dessous
LAUNCH, BACK = "launchsim", "back"

# Une lecture de l'application peut prendre plusieurs secondes : aucun délai ne suffit à lui seul, chacun laisse aussi
# un nombre d'essais (30/12 : le choix changeait, et le programme renonçait avant de l'avoir relu).
POLL_S = 0.4
FIND_S = 3.0                 # le bouton est sur toutes les pages : absent au bout de ce temps, il n'est pas reconnu
MENU_S = 2.0                 # le menu met un instant à s'ouvrir ; recliquer trop tôt le refermerait
REVEAL_S = 4.0               # l'écran se rallume, puis la page est redessinée
SWITCH_S, SWITCH_TRIES = 20.0, 3
PROMPT_S = 8.0               # la fenêtre peut rester jusqu'à ce que le jeu démarre : ne pas le lancer deux fois


# ---------- fonctions pures ----------
def mode_of(name: str) -> str | None:
    """Le mode que nomme un élément : « OpenXR », ou « Display Mode: OpenXR » ; None pour tout autre texte."""
    before, _, mode = name.rpartition(":")
    about = letters(before)
    return MODE_NAMES.get(letters(mode)) if not about or any(word in about for word in ABOUT_DISPLAY) else None


def shown(nodes) -> dict[str, list[int]]:
    """Les modes que l'application nomme : {mode: index des éléments}, ceux faits pour être cliqués d'abord."""
    found: dict[str, list[int]] = {}
    for i, (name, _type) in enumerate(nodes or []):
        mode = mode_of(name)
        if mode:
            found.setdefault(mode, []).append(i)
    return {mode: sorted(elements, key=lambda i: nodes[i][1] not in CLICKABLE) for mode, elements in found.items()}


def wait(condition: Callable, delay_s: float, tries: int = 2):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois passés le délai et `tries` essais."""
    end = time.monotonic() + delay_s
    while not (value := condition()):
        tries -= 1
        if tries <= 0 and time.monotonic() >= end:
            break
        time.sleep(POLL_S)
    return value


# ---------- le bouton et son menu ----------
class Selector:
    """Le sélecteur de l'application `app` : `read()` dit le mode choisi, `choose(mode)` le change. `reveal` : de quoi
    rendre la page visible, appelé une fois au plus, si le menu ne se montre pas."""

    def __init__(self, app, reveal: Callable[[], None] | None = None):
        self.app, self._reveal = app, reveal
        self._nodes: list[tuple[str, str]] = []
        self.menu: list[dict] = []   # les entrées du menu telles que Windows les décrit, si leur choix n'est pas compris

    def read(self) -> str | None:
        """Le mode choisi, lu dans le menu, refermé aussitôt. None s'il n'est pas reconnu."""
        def look():
            entries = self._open()
            mode = self._chosen(entries)
            if entries:
                self._close()
            return mode
        return wait(look, FIND_S)

    def choose(self, mode: str) -> bool | None:
        """Choisit `mode`. True : l'application l'affiche ensuite. None : demandé, mais elle ne dit pas où elle en est.
        False : elle en affiche un autre, ou il n'a pas pu être demandé."""
        end, tries, asked = time.monotonic() + SWITCH_S, 0, 0
        while True:
            entries = self._open()
            seen = self._chosen(entries)
            done = seen == mode or (tries >= SWITCH_TRIES and time.monotonic() >= end)
            elements = entries.get(mode)
            if elements and not done:
                self.app.activate(elements[asked % len(elements)])         # le menu se referme de lui-même
                asked += 1
                wait(lambda: not self._entries(), MENU_S)
            elif entries:
                self._close()
            if done:
                return seen == mode or (None if asked and seen is None else False)
            tries += 1
            time.sleep(POLL_S)

    def _entries(self) -> dict[str, list[int]]:
        """Relit l'application. Menu ouvert : ses entrées, {mode: index des éléments} ; vide sinon."""
        self._nodes = self.app.read() or []
        modes = shown(self._nodes)
        return modes if len(modes) > 1 else {}

    def _open(self) -> dict[str, list[int]]:
        """Les entrées du menu, ouvert s'il ne l'était pas, sans rien y choisir ; vide s'il ne se montre pas."""
        entries = self._entries()
        if entries or not self._click():
            return entries
        entries = wait(self._entries, MENU_S)
        if not entries and self._reveal:
            self._reveal()
            self._reveal = None
            entries = wait(self._entries, REVEAL_S)
        if not entries:
            self._click()
        return entries

    def _close(self) -> None:
        self._click()
        wait(lambda: not self._entries(), MENU_S)

    def _click(self) -> bool:
        """Le même bouton ouvre le menu et le referme."""
        button = find_by_label(self._nodes, BUTTON_LABELS, "Button")
        return button is not None and self.app.activate(button)

    def _chosen(self, entries: dict[str, list[int]]) -> str | None:
        """L'entrée cochée pour Windows, sinon la seule dessinée autrement que les autres. Pas comprise, elle est décrite."""
        found = [mode for mode, elements in entries.items() if self.app.picked(elements[0])]
        if not found:
            looks = {mode: self.app.look(elements[0]) for mode, elements in entries.items()}
            if all(looks.values()):                        # sans classe : l'entrée est partie avec le menu
                found = [mode for mode, look in looks.items() if [*looks.values()].count(look) == 1]
        if len(found) == 1:
            return found[0]
        self.menu = self.app.describe(i for elements in entries.values() for i in elements) or self.menu
        return None


# ---------- la fenêtre « Sim Display Mode » ----------
def answer_prompt(app, turn: int = 0) -> bool | None:
    """La fenêtre qui redemande le mode au lancement : None si elle n'est pas là. Elle reprend le choix déjà fait :
    confirmée (True), ou annulée (False) si elle ne propose qu'un casque. `turn` : essais déjà faits."""
    nodes = app.read() or []
    start = _prompt_at(nodes)
    if start is None:
        return None
    names = [letters(name) for name, _type in nodes]
    modes = shown(nodes[start:])
    confirm = MONITOR in modes or not modes                # ne le dit pas : la ligne de commande du jeu tranchera
    named = [i for i, name in enumerate(names) if i > start and name == (LAUNCH if confirm else BACK)]
    buttons = [i for i in named if nodes[i][1] in CLICKABLE]
    if confirm and not buttons:                            # son texte n'est pas lu : c'est le dernier bouton, sans nom
        nameless = [i for i, name in enumerate(names) if i > start and name in NAMELESS and nodes[i][1] == "Button"]
        buttons = named + nameless[-1:]
    if buttons and app.activate(buttons[turn % len(buttons)]):
        wait(lambda: _prompt_at(app.read()) is None, PROMPT_S)
    return confirm


def _prompt_at(nodes) -> int | None:
    return next((i for i, (name, _type) in enumerate(nodes or []) if letters(name).startswith(PROMPT)), None)
