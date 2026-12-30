"""L'application iRacing (iRacingUI.exe) lue et actionnée comme le ferait un lecteur d'écran.

L'interface d'accessibilité de Windows (UI Automation) donne la liste des éléments de sa fenêtre :
on en retrouve un par son nom, puis on l'active, sans souris ni clavier et sans prendre le premier
plan. Technique reprise de stevencase243/iracing-benchmark (code réécrit ici).

Une lecture prenait 3 à 4 secondes sur le PC de Quentin (30/12), quelle que soit la page : pour trouver la fenêtre
d'iRacing, UI Automation interrogeait une par une toutes celles du PC, et attendait celles qui ne répondent pas. La fenêtre
est donc demandée à Windows, et toute sa page en un seul échange avec l'application.

- `launch_replay` y ouvre un replay ; `mode_selector` y règle où le jeu s'ouvre (écran ou casque VR).
- `App` : `read()` puis `invoke`, `activate`, `set_value` sur l'index d'un élément lu.
- `save_tree` : tout ce que l'application montre, dans un fichier, pour comprendre une page jamais vue.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Collection, Iterable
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
# Façons d'activer un élément, la plus précise d'abord ; la dernière est le clic des anciennes applications.
ACTIONS = (("Invoke", "Invoke"), ("ExpandCollapse", "Expand"), ("SelectionItem", "Select"), ("Toggle", "Toggle"),
           ("LegacyIAccessible", "DoDefaultAction"))
SCOPE_DESCENDANTS = 4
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


def windows_of(exes: Collection[str]) -> list[int]:
    """Les fenêtres visibles de ces programmes (noms en minuscules), la plus en avant d'abord."""
    import ctypes
    from ctypes import wintypes
    user32, found = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if exe_of(pid.value).lower() in exes:
                found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return found


def title_of(hwnd: int) -> str:
    """Le titre d'une fenêtre, sans rien demander à son programme."""
    import ctypes
    text = ctypes.create_unicode_buffer(256)
    ctypes.WinDLL("user32").GetWindowTextW(hwnd, text, len(text))
    return text.value


class App:
    """La fenêtre de l'application iRacing. OSError ou ImportError si UI Automation est indisponible."""

    def __init__(self):
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self._uia, self._U = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation), U
        self._nodes: list[tuple[str, str]] = []
        self._els: list = []
        self._page = self._uia.CreateCacheRequest()      # ce qu'une lecture rapporte de chaque élément
        for name in ("Name", "ControlType"):
            self._page.AddProperty(self._id(name))

    def _window(self):
        try:
            hwnd = next((h for h in windows_of({UI_EXE.lower()}) if title_of(h) == WINDOW_NAME), None)
            return self._uia.ElementFromHandle(hwnd) if hwnd else None
        except Exception:  # noqa: BLE001  (fenêtre qui vient de disparaître, session verrouillée : COMError, au tour suivant)
            return None

    def read(self) -> list[tuple[str, str]] | None:
        """Les éléments de la fenêtre, dans l'ordre du document, en paires (nom, type). None sans fenêtre."""
        self._nodes, self._els = [], []
        window = self._window()
        if window is None:
            return None
        try:
            found = window.FindAllBuildCache(SCOPE_DESCENDANTS, self._uia.CreateTrueCondition(), self._page)
            self._els = [found.GetElement(i) for i in range(found.Length)]
            self._nodes = [self._node(i) for i in range(len(self._els))]
        except Exception:  # noqa: BLE001  (page en cours de changement : on réessaiera au tour suivant)
            self._nodes, self._els = [], []
        return self._nodes

    def _node(self, i: int) -> tuple[str, str]:
        e = self._els[i]
        name, ctype = e.CachedName or "", CONTROL_TYPES.get(e.CachedControlType, str(e.CachedControlType))
        if ctype == "ComboBox":             # une liste ne dit son choix que par sa valeur
            name = ": ".join(filter(None, (name, self.value(i))))
        return name, ctype

    def describe(self, which: Iterable[int] | None = None) -> list[dict]:
        """Tout ce que Windows sait des éléments `which` de la dernière lecture (sans eux, de toute la page, relue) : nom,
        type, identifiants, place, état, façons de les activer. Lent : tout est demandé élément par élément."""
        found = []
        for i in range(len(self.read() or [])) if which is None else which:
            name, ctype = self._nodes[i]
            try:
                e = self._els[i]
                found.append({"name": name, "type": ctype, "id": e.CurrentAutomationId, "class": e.CurrentClassName,
                              "help": e.CurrentHelpText, "rect": self.where(i),
                              "hidden": bool(e.CurrentIsOffscreen), "enabled": bool(e.CurrentIsEnabled),
                              "picked": self.picked(i),
                              "patterns": [p for p, pattern_id in PATTERNS.items() if e.GetCurrentPattern(pattern_id)]})
            except Exception:  # noqa: BLE001  (élément disparu entre-temps)
                found.append({"name": name, "type": ctype})
        return found

    def _id(self, name: str) -> int:
        return getattr(self._U, f"UIA_{name}PropertyId")

    def _property(self, element, name: str):
        """Une propriété UI Automation ; sa valeur par défaut si l'élément ne l'a pas."""
        return element.GetCurrentPropertyValue(self._id(name))

    def picked(self, i: int) -> bool:
        """Entrée cochée ou choisie d'un menu ou d'une liste. Ne lève jamais."""
        e = self._els[i]
        try:
            return bool(self._property(e, "SelectionItemIsSelected") or self._property(e, "ToggleToggleState") == TICKED
                        or self._property(e, "LegacyIAccessibleState") & PICKED_OR_TICKED)
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return False

    def look(self, i: int) -> str:
        """La classe d'un élément : dans une page, deux éléments dessinés pareil ont la même. Ne lève jamais."""
        try:
            return self._els[i].CurrentClassName or ""
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return ""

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
        """Ne lève jamais."""
        try:
            return bool(self._els[i].CurrentIsEnabled)
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            return False

    def invoke(self, i: int) -> bool:
        """Active l'élément `i` de la dernière lecture (lien, bouton). False s'il ne s'active pas. Ne lève jamais."""
        try:
            pat = self._pattern(self._els[i], "ScrollItem")
            if pat:
                pat.ScrollIntoView()
        except Exception:  # noqa: BLE001
            pass
        try:
            pat = self._pattern(self._els[i], "Invoke")
            if pat:
                pat.Invoke()
            return bool(pat)
        except Exception:  # noqa: BLE001  (élément disparu, ou désactivé depuis sa lecture : écran éteint, la page tarde)
            return False

    def activate(self, i: int) -> bool:
        """Comme `invoke`, pour un élément de menu ou de liste aussi : l'ouvre ou le choisit. Ne lève jamais."""
        for name, action in ACTIONS:
            try:
                pat = self._pattern(self._els[i], name)
                if pat:
                    getattr(pat, action)()
                    return True
            except Exception:  # noqa: BLE001  (élément disparu ou refusé : la façon suivante, puis la lecture suivante)
                continue
        return False

    def set_value(self, i: int, text: str) -> bool:
        pat = self._pattern(self._els[i], "Value")
        if not pat:
            return False
        pat.SetValue(text)
        return True


__all__ = ["App", "MIN_NODES", "NO_WINDOW", "exe_of", "find_by_label", "letters", "save_tree", "title_of", "windows_of"]
