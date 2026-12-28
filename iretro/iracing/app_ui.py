"""L'application iRacing (iRacingUI.exe) lue et actionnée comme le ferait un lecteur d'écran.

L'interface d'accessibilité de Windows (UI Automation) donne la liste des éléments de sa fenêtre :
on en retrouve un par son nom, puis on l'active, sans souris ni clavier et sans prendre le premier
plan. Technique reprise de stevencase243/iracing-benchmark (code réécrit ici).

- `launch_replay` y ouvre un replay ; `mode_selector` y règle où le jeu s'ouvre (écran ou casque VR).
- `App` : `read()` puis `invoke`, `activate`, `open`, `set_value` sur l'index d'un élément lu.
- `save_tree` : tout ce que l'application montre, dans un fichier, pour comprendre une page jamais vue.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from collections.abc import Callable, Iterable
from pathlib import Path

from ..fermeture import UI_EXE

WINDOW_NAME = "iRacing"
NO_WINDOW = 0x08000000
MIN_NODES = 20           # en dessous, la page n'est pas encore exposée (démarrage, connexion, fenêtre réduite)

# Identifiants UI Automation
CONTROL_TYPES = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink",
                 50006: "Image", 50007: "ListItem", 50008: "List", 50009: "Menu", 50010: "MenuBar", 50011: "MenuItem",
                 50013: "RadioButton", 50018: "Tab", 50019: "TabItem", 50020: "Text", 50025: "Custom", 50026: "Group",
                 50029: "DataItem", 50030: "Document", 50031: "SplitButton", 50032: "Window", 50033: "Pane"}
PATTERNS = {"Invoke": 10000, "Value": 10002, "ExpandCollapse": 10005, "SelectionItem": 10010, "Toggle": 10015,
            "ScrollItem": 10017, "LegacyIAccessible": 10018}
# Façons d'activer un élément, la plus précise d'abord ; en dernier, le clic des anciennes applications.
ACTIONS = (("Invoke", "Invoke"), ("ExpandCollapse", "Expand"), ("SelectionItem", "Select"), ("Toggle", "Toggle"))
OLD_CLICK = ("LegacyIAccessible", "DoDefaultAction")
MOST_AROUND, MOST_TALLER = 4, 3          # bouton cherché autour d'un texte : à si peu de niveaux, pas plus haut que ça
SCOPE_CHILDREN, SCOPE_DESCENDANTS = 2, 4
OPENED, NOT_A_POPUP = 1, 3               # ExpandCollapseState
TICKED, PICKED_OR_TICKED = 1, 0x2 | 0x10  # ToggleState ; état d'un élément des anciennes applications


# ---------- fonctions pures (testées sans Windows) ----------
def letters(name: str) -> str:
    """« \\ue01eLaunch » -> « launch », « Écran » -> « ecran » : un nom porte souvent un caractère d'icône invisible."""
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name or "").lower())


def find_by_label(nodes, labels, ctype_suffix):
    return next((i for i, (n, t) in enumerate(nodes) if t.endswith(ctype_suffix) and letters(n) in labels), None)


def save_tree(app: App, name: str, more: Iterable[dict] = ()) -> Path:
    """Ce que l'application montre, gardé dans `iRacingRetro/diagnostics` : un élément par ligne, puis `more`."""
    from ..common import data_dir
    out = data_dir("diagnostics") / name
    lines = ",\n".join(json.dumps(e, ensure_ascii=False) for e in [*app.describe(), *more])
    out.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    return out


# ---------- Windows ----------
def process_running(exe: str) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}"], capture_output=True, text=True,
                         creationflags=NO_WINDOW).stdout
    return exe.lower() in out.lower()


def exe_of(pid):
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(len(buf))
        return os.path.basename(buf.value) if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
    finally:
        k.CloseHandle(h)


class App:
    """La fenêtre de l'application iRacing. OSError ou ImportError si UI Automation est indisponible."""

    def __init__(self):
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self._uia, self._U = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation), U
        self._els: list = []

    def _window(self):
        try:
            kids = self._uia.GetRootElement().FindAll(SCOPE_CHILDREN, self._uia.CreateTrueCondition())
            n = kids.Length
        except Exception:  # noqa: BLE001  (Windows occupé ou session verrouillée : COMError, au tour suivant)
            return None
        for i in range(n):
            try:
                el = kids.GetElement(i)
                if el.CurrentName == WINDOW_NAME and exe_of(el.CurrentProcessId).lower() == UI_EXE.lower():
                    return el
            except Exception:  # noqa: BLE001  (fenêtre qui disparaît pendant le parcours : COMError)
                continue
        return None

    def read(self) -> list[tuple[str, str]] | None:
        """Les éléments de la fenêtre, dans l'ordre du document, en paires (nom, type). None sans fenêtre."""
        self._els = []
        window = self._window()
        if window is None:
            return None
        try:
            found = window.FindAll(SCOPE_DESCENDANTS, self._uia.CreateTrueCondition())
            n = found.Length
        except Exception:  # noqa: BLE001  (page en cours de changement : on réessaiera au tour suivant)
            return []
        nodes = []
        for i in range(n):
            try:
                e = found.GetElement(i)
                name, ctype = e.CurrentName or "", CONTROL_TYPES.get(e.CurrentControlType, str(e.CurrentControlType))
                if ctype == "ComboBox":             # une liste ne dit son choix que par sa valeur
                    name = ": ".join(filter(None, (name, self._property(e, "ValueValue"))))
                nodes.append((name, ctype))
                self._els.append(e)
            except Exception:  # noqa: BLE001  (élément disparu entre-temps)
                continue
        return nodes

    def describe(self) -> list[dict]:
        """Tout ce que Windows sait de chaque élément affiché : nom, type, identifiants, place, état, façons de l'activer."""
        nodes, found = self.read() or [], []
        popups = self.popups()
        for i, (name, ctype) in enumerate(nodes):
            try:
                e = self._els[i]
                found.append({"name": name, "type": ctype, "id": e.CurrentAutomationId, "class": e.CurrentClassName,
                              "help": e.CurrentHelpText, "rect": self.where(i),
                              "hidden": bool(e.CurrentIsOffscreen), "enabled": bool(e.CurrentIsEnabled),
                              "opened": popups.get(i), "picked": self.picked(i),
                              "patterns": [p for p, pattern_id in PATTERNS.items() if e.GetCurrentPattern(pattern_id)]})
            except Exception:  # noqa: BLE001  (élément disparu entre-temps)
                found.append({"name": name, "type": ctype})
        return found

    def _property(self, element, name: str):
        """Une propriété UI Automation ; sa valeur par défaut si l'élément ne l'a pas."""
        return element.GetCurrentPropertyValue(getattr(self._U, f"UIA_{name}PropertyId"))

    def popups(self) -> dict[int, bool]:
        """Les éléments de la dernière lecture qui ouvrent un menu ou une liste : {index: est-il ouvert ?}."""
        found = {}
        for i, e in enumerate(self._els):
            try:
                state = self._property(e, "ExpandCollapseExpandCollapseState")
            except Exception:  # noqa: BLE001  (élément disparu entre-temps)
                continue
            if state != NOT_A_POPUP:
                found[i] = state == OPENED
        return found

    def picked(self, i: int) -> bool:
        """Entrée cochée ou choisie d'un menu ou d'une liste. Ne lève jamais."""
        e = self._els[i]
        try:
            return bool(self._property(e, "SelectionItemIsSelected") or self._property(e, "ToggleToggleState") == TICKED
                        or self._property(e, "LegacyIAccessibleState") & PICKED_OR_TICKED)
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return False

    def value(self, i: int) -> str:
        """La valeur d'un élément : l'adresse d'un lien, le texte d'un champ. Vide s'il n'en a pas. Ne lève jamais."""
        try:
            return self._property(self._els[i], "ValueValue") or ""
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return ""

    def where(self, i: int) -> list[int]:
        """[gauche, haut, droite, bas] à l'écran ; des zéros s'il n'est pas affiché. Ne lève jamais."""
        try:
            r = self._els[i].CurrentBoundingRectangle
            return [r.left, r.top, r.right, r.bottom]
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return [0, 0, 0, 0]

    def _pattern(self, element, name: str):
        pat = element.GetCurrentPattern(PATTERNS[name])
        return pat.QueryInterface(getattr(self._U, f"IUIAutomation{name}Pattern")) if pat else None

    def enabled(self, i: int) -> bool:
        return bool(self._els[i].CurrentIsEnabled)

    def invoke(self, i: int) -> bool:
        """Active l'élément `i` de la dernière lecture (lien, bouton). False s'il ne s'active pas."""
        try:
            pat = self._pattern(self._els[i], "ScrollItem")
            if pat:
                pat.ScrollIntoView()
        except Exception:  # noqa: BLE001
            pass
        pat = self._pattern(self._els[i], "Invoke")
        if not pat:
            return False
        pat.Invoke()
        return True

    def activate(self, i: int) -> bool:
        """Comme `invoke`, pour un élément de menu ou de liste aussi : l'ouvre ou le choisit. Un texte écrit sur un bouton
        active ce bouton. Ne lève jamais."""
        actions = [(element, *action) for element in self._button_around(self._els[i]) for action in ACTIONS]
        for element, name, action in [*actions, (self._els[i], *OLD_CLICK)]:
            try:
                pat = self._pattern(element, name)
                if pat:
                    getattr(pat, action)()
                    return True
            except Exception:  # noqa: BLE001  (élément disparu ou refusé : la façon suivante, puis la lecture suivante)
                continue
        return False

    def _button_around(self, element) -> list:
        """L'élément, puis ceux qui l'entourent de près : le bouton sous un texte, jamais la carte ni la page."""
        found = [element]
        try:
            height = element.CurrentBoundingRectangle.bottom - element.CurrentBoundingRectangle.top
            walker = self._uia.ControlViewWalker
            while len(found) < MOST_AROUND and (element := walker.GetParentElement(element)):
                r = element.CurrentBoundingRectangle
                if r.bottom - r.top > MOST_TALLER * height:
                    break
                found.append(element)
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            pass
        return found

    def open(self, i: int) -> Callable[[], None] | None:
        """Ouvre le menu de l'élément `i`, sans rien y choisir. Renvoie de quoi le refermer ; None s'il ne s'ouvre pas.
        Un élément absent de `popups` est cliqué, et ne se referme qu'en y choisissant. Ne lève jamais."""
        try:
            menu = self._pattern(self._els[i], "ExpandCollapse")
            if menu:
                menu.Expand()
            elif not self.activate(i):
                return None
        except Exception:  # noqa: BLE001  (élément disparu, ou qui refuse)
            return None

        def close() -> None:
            try:
                if menu and menu.CurrentExpandCollapseState == OPENED:
                    menu.Collapse()
            except Exception:  # noqa: BLE001  (parti avec la page)
                pass
        return close

    def set_value(self, i: int, text: str) -> bool:
        pat = self._pattern(self._els[i], "Value")
        if not pat:
            return False
        pat.SetValue(text)
        return True


__all__ = ["App", "MIN_NODES", "NO_WINDOW", "exe_of", "find_by_label", "letters", "process_running", "save_tree"]
