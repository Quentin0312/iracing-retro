"""Le choix « où le jeu s'ouvre » de l'application iRacing, lu et changé (`display_mode` dit quand et pourquoi).

D'après l'aide d'iRacing et ses images (https://support.iracing.com/support/solutions/articles/31000164651) :

- en haut à droite, un bouton sans texte, un écran ou un casque ; sa bulle dit « Display Mode: Monitor » ;
- il ouvre le menu « Select Display Mode » : Monitor, Oculus, OpenVR, OpenXR, l'entrée choisie cochée ;
- au lancement du jeu, la fenêtre « Sim Display Mode » redemande le mode, sauf si on lui a dit de ne plus se montrer.

Le bouton est reconnu à ce qu'il dit, sinon à ce qu'il ouvre : ouvrir un menu ne change rien. Un choix qui ne se lit pas
avec certitude vaut None, jamais une supposition.

Couverte, réduite ou écran éteint, l'application ne dessine plus sa page : le bouton dit que son menu est ouvert, et rien
ne se montre.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from functools import partial

from .app_ui import letters

MONITOR = "monitor"
MODES = (MONITOR, "oculus", "openvr", "openxr", "cloudxr")
MODE_NAMES = {**{mode: mode for mode in MODES}, "moniteur": MONITOR, "ecran": MONITOR}   # l'application se traduit
ABOUT_DISPLAY = ("display", "affichage", "mode", "graphi", "device", "monitor", "screen", "ecran", "headset", "casque")
CLICKABLE = {"Button", "SplitButton", "ComboBox", "MenuItem", "ListItem", "RadioButton", "CheckBox", "Hyperlink", "TabItem"}
ICON_ONLY = {"", "button", "menu", "options", "icon"}      # nom d'un bouton sans texte, dit ou non par la page
PROMPT = ("simdisplaymode", "selectthedisplaymode")        # son titre, absent selon la version, et la phrase dessous
LAUNCH, BACK = "launchsim", "back"

POLL_S = 0.4
FIND_S = 3.0                 # le sélecteur est sur toutes les pages : absent au bout de ce temps, il n'est pas reconnu
MENU_S = 2.0                 # le menu met un instant à s'ouvrir ; recliquer trop tôt le refermerait
REVEAL_S = 4.0               # l'écran se rallume, puis la page est redessinée
SWITCH_S = 20.0              # une dizaine d'essais
PROMPT_S = 8.0               # la fenêtre peut rester jusqu'à ce que le jeu démarre : ne pas le lancer deux fois
MOST_TRIED = 8               # boutons essayés : le sélecteur est dans la première rangée


# ---------- fonctions pures ----------
def about_display(name: str) -> bool:
    return any(word in letters(name) for word in ABOUT_DISPLAY)


def mode_of(name: str) -> str | None:
    """Le mode que nomme un élément : « OpenXR », ou « Display Mode: OpenXR » ; None pour tout autre texte."""
    before, _, mode = name.rpartition(":")
    return MODE_NAMES.get(letters(mode)) if about_display(before) or not letters(before) else None


def shown(nodes) -> dict[str, list[int]]:
    """Les modes que l'application nomme : {mode: index des éléments}, ceux faits pour être cliqués d'abord."""
    found: dict[str, list[int]] = {}
    for i, (name, _type) in enumerate(nodes or []):
        mode = mode_of(name)
        if mode:
            found.setdefault(mode, []).append(i)
    return {mode: sorted(elements, key=lambda i: nodes[i][1] not in CLICKABLE) for mode, elements in found.items()}


def said(nodes) -> str | None:
    """Le choix écrit en toutes lettres, « Display Mode: OpenXR » : le nom du bouton, ou sa bulle. None si rien ne le dit."""
    return only(mode_of(name) for name, _type in nodes or [] if ":" in name)


def only(modes) -> str | None:
    """Le mode sur lequel tous s'accordent ; None s'il n'y en a pas, ou plusieurs."""
    found = set(modes) - {None}
    return found.pop() if len(found) == 1 else None


def wait(condition: Callable, delay_s: float, tries: int = 1):
    """La valeur de `condition()` dès qu'elle est vraie ; sinon la dernière, une fois passés le délai et `tries` essais."""
    end = time.monotonic() + delay_s
    while not (value := condition()):
        tries -= 1
        if tries <= 0 and time.monotonic() >= end:
            break
        time.sleep(POLL_S)
    return value


# ---------- le sélecteur et son menu ----------
class Selector:
    """Le sélecteur de l'application `app` : `read()` dit le mode choisi, `choose(mode)` le change. `reveal` : de quoi
    rendre la page visible, appelé une fois au plus, si un menu ouvert ne se montre pas."""

    def __init__(self, app, reveal: Callable[[], None] | None = None):
        self.app, self._reveal = app, reveal
        self.tried: list[dict] = []  # chaque bouton essayé et ce que son menu montrait, pour comprendre un échec
        self._at = None              # le sélecteur, une fois trouvé : (type, place)

    def read(self) -> str | None:
        """Le mode choisi : écrit en toutes lettres, sinon lu dans son menu, refermé aussitôt. None s'il n'est pas reconnu."""
        def look():
            mode = said(self.app.read())
            menu = None if mode else self._open()
            if menu:
                named, close = menu
                mode = self._chosen(named)
                close()
            return mode
        return wait(look, FIND_S, tries=2)

    def choose(self, mode: str) -> bool:
        """Choisit `mode` ; True seulement si l'application l'affiche ensuite."""
        end, turn = time.monotonic() + SWITCH_S, 0
        while time.monotonic() < end:
            if said(self.app.read()) == mode:
                return True
            menu = self._open()
            if menu is None:
                time.sleep(POLL_S)
                continue
            named, close = menu
            if self._chosen(named) == mode:
                close()
                return True
            entries = shown(self.app.read()).get(mode)
            if entries:
                self.app.activate(entries[turn % len(entries)])     # le menu se referme de lui-même
                turn += 1
                wait(lambda: not self._is_open(), MENU_S)
            else:
                close()
        return False

    def _is_open(self) -> bool:
        return len(shown(self.app.read())) > 1

    def _open(self) -> tuple[str | None, Callable[[], None]] | None:
        """Ouvre le menu, sans rien y choisir : (le mode que dit son bouton, de quoi le refermer). None s'il n'a pas été
        trouvé. L'application répond avec un léger retard : un bouton essayé est reconnu à sa place, pas à son état."""
        done = []
        while not self._is_open():
            nodes = self.app.read() or []
            i = next((i for i in self._openers(nodes) if self._key(nodes, i) not in done), None)
            if i is None or len(done) == MOST_TRIED:
                return None
            name, key, close = nodes[i][0], self._key(nodes, i), self.app.open(i)
            done.append(key)
            if close is None:
                continue
            found, new = wait(self._is_open, MENU_S), self._since(nodes)
            if not found and self._reveal and not CLICKABLE & {ctype for _name, ctype in new}:
                self._reveal()
                self._reveal = None
                found, new = wait(self._is_open, REVEAL_S), self._since(nodes)
            self.tried.append({"tried": name, "rect": key[1], "found": found, "shows": sorted(name for name, _type in new)})
            says = said(new)                               # sa bulle, qui le dit même quand le menu ne se montre pas
            if found or says:
                self._at = key
                return says or mode_of(name), partial(self._close, close)
            close()                                        # c'était le menu d'un autre bouton
            if key == self._at:
                return None                                # le sélecteur, qui n'a pas répondu : inutile d'essayer les autres
        nodes, popups = self.app.read() or [], self.app.popups()        # déjà ouvert : laissé comme il est
        return only(mode_of(nodes[i][0]) for i, is_open in popups.items() if is_open), lambda: None

    def _key(self, nodes, i: int) -> tuple[str, list[int]]:
        """De quoi reconnaître un élément d'une lecture à l'autre : son type et sa place."""
        return nodes[i][1], self.app.where(i)

    def _since(self, nodes) -> set[tuple[str, str]]:
        """Ce qui est apparu depuis la lecture `nodes`."""
        return set(self.app.read() or []) - set(nodes)

    def _close(self, close: Callable[[], None]) -> None:
        close()
        wait(lambda: not self._is_open(), MENU_S)

    def _openers(self, nodes) -> list[int]:
        """Ce qui peut ouvrir le menu, le plus sûr d'abord : le sélecteur déjà trouvé, un bouton qui nomme un mode ou parle
        d'affichage, puis les boutons à menu sans texte, de haut en bas et de droite à gauche."""
        popups = self.app.popups()

        def possible(i):
            name, ctype = nodes[i]
            icon_only = letters(name) in ICON_ONLY and not any(c.isdigit() for c in name)
            return i in popups and (icon_only or about_display(name)) or mode_of(name) and (i in popups or ctype in CLICKABLE)

        def rank(i):
            left, top, _right, bottom = self.app.where(i)
            return self._key(nodes, i) != self._at, not (mode_of(nodes[i][0]) or about_display(nodes[i][0])), top + bottom, -left
        return sorted(filter(possible, range(len(nodes))), key=rank)

    def _chosen(self, named: str | None) -> str | None:
        """Menu ouvert : le choix que disent le bouton (`named`), sa bulle et l'entrée cochée, s'ils s'accordent. À défaut
        d'une coche connue de Windows, la seule entrée qui porte une icône de plus que la sienne."""
        nodes = self.app.read()
        entries = shown(nodes)
        ticked = {mode for mode, elements in entries.items() if any(self.app.picked(i) for i in elements)}
        proofs = {named, said(nodes), *ticked} - {None}
        if not proofs:
            icons = {mode: max(sum(not c.isalnum() and not c.isspace() for c in nodes[i][0]) for i in elements)
                     for mode, elements in entries.items()}
            usual = min(icons.values(), default=0)          # aucune : une icône sur une seule entrée peut n'être qu'un décor
            proofs = [mode for mode, n in icons.items() if n > usual > 0]
        return only(proofs)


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
        nameless = [i for i, name in enumerate(names) if i > start and name in ICON_ONLY and nodes[i][1] == "Button"]
        buttons = named + nameless[-1:]
    if buttons and app.activate(buttons[turn % len(buttons)]):
        wait(lambda: _prompt_at(app.read()) is None, PROMPT_S)
    return confirm


def _prompt_at(nodes) -> int | None:
    return next((i for i, (name, _type) in enumerate(nodes or []) if letters(name).startswith(PROMPT)), None)
