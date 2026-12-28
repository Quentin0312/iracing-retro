"""L'application iRacing (iRacingUI.exe) lue et actionnée comme le ferait un lecteur d'écran.

L'interface d'accessibilité de Windows (UI Automation) donne la liste des éléments de sa fenêtre :
on en retrouve un par son nom, puis on l'active, sans souris ni clavier et sans prendre le premier
plan. Technique reprise de stevencase243/iracing-benchmark (code réécrit ici).

- `launch_replay` y ouvre un replay ; `display_mode` y règle où le jeu s'ouvre (écran ou casque VR).
- `App` : `read()` puis `invoke`, `activate`, `set_value` sur l'index d'un élément lu.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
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
INVOKE_PATTERN, VALUE_PATTERN, EXPAND_PATTERN = 10000, 10002, 10005
SELECTION_ITEM_PATTERN, SCROLL_ITEM_PATTERN = 10010, 10017
SCOPE_CHILDREN, SCOPE_DESCENDANTS = 2, 4


# ---------- fonctions pures (testées sans Windows) ----------
def letters(name: str) -> str:
    """« \\ue01eLaunch » -> « launch » : le lien porte un caractère d'icône invisible."""
    return re.sub(r"[^a-z]", "", (name or "").lower())


def find_by_label(nodes, labels, ctype_suffix):
    return next((i for i, (n, t) in enumerate(nodes) if t.endswith(ctype_suffix) and letters(n) in labels), None)


def save_tree(nodes, name: str) -> Path:
    """Ce que l'application montre, gardé dans `iRacingRetro/diagnostics` pour comprendre un échec."""
    from ..common import data_dir
    out = data_dir("diagnostics") / name
    out.write_text(json.dumps(nodes, ensure_ascii=False, indent=0), encoding="utf-8")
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
                nodes.append((e.CurrentName or "", CONTROL_TYPES.get(e.CurrentControlType, str(e.CurrentControlType))))
                self._els.append(e)
            except Exception:  # noqa: BLE001  (élément disparu entre-temps)
                continue
        return nodes

    def _pattern(self, i: int, pattern_id: int, name: str):
        pat = self._els[i].GetCurrentPattern(pattern_id)
        return pat.QueryInterface(getattr(self._U, f"IUIAutomation{name}Pattern")) if pat else None

    def enabled(self, i: int) -> bool:
        return bool(self._els[i].CurrentIsEnabled)

    def invoke(self, i: int) -> bool:
        """Active l'élément `i` de la dernière lecture (lien, bouton). False s'il ne s'active pas."""
        try:
            pat = self._pattern(i, SCROLL_ITEM_PATTERN, "ScrollItem")
            if pat:
                pat.ScrollIntoView()
        except Exception:  # noqa: BLE001
            pass
        pat = self._pattern(i, INVOKE_PATTERN, "Invoke")
        if not pat:
            return False
        pat.Invoke()
        return True

    def activate(self, i: int) -> bool:
        """Comme `invoke`, pour un élément de menu ou de liste aussi : l'ouvre ou le choisit. Ne lève jamais."""
        for pattern_id, name, action in ((INVOKE_PATTERN, "Invoke", "Invoke"), (EXPAND_PATTERN, "ExpandCollapse", "Expand"),
                                         (SELECTION_ITEM_PATTERN, "SelectionItem", "Select")):
            try:
                pat = self._pattern(i, pattern_id, name)
                if pat:
                    getattr(pat, action)()
                    return True
            except Exception:  # noqa: BLE001  (élément disparu ou refusé : la façon suivante, puis la lecture suivante)
                continue
        return False

    def set_value(self, i: int, text: str) -> bool:
        pat = self._pattern(i, VALUE_PATTERN, "Value")
        if not pat:
            return False
        pat.SetValue(text)
        return True


__all__ = ["App", "MIN_NODES", "NO_WINDOW", "exe_of", "find_by_label", "letters", "process_running", "save_tree"]
