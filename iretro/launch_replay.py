"""Ouvre un replay iRacing sans clic : appuie sur « Launch » dans l'application iRacing.

Le simulateur ne s'ouvre pas sur un replay en ligne de commande, et aucun programme
n'est associé aux fichiers .rpy. On passe donc par l'application iRacing (iRacingUI.exe),
comme le ferait un lecteur d'écran : l'interface d'accessibilité de Windows
(UI Automation) donne la liste des éléments de la fenêtre, on y trouve la ligne du
replay par son nom de fichier, puis le lien « Launch » de cette ligne, et on l'active.
L'application fait tout le reste (connexion, anti-triche, démarrage du simulateur).
Technique reprise de stevencase243/iracing-benchmark (code réécrit ici).

Ensuite le script attend que le simulateur réponde au SDK avec le replay chargé.

Usage :
  python -m iretro.launch_replay                 le replay le plus récent
  python -m iretro.launch_replay "nom.rpy"       un replay précis (nom ou chemin)
  python -m iretro.launch_replay --liste         les replays trouvés, du plus récent au plus ancien
  python -m iretro.launch_replay --arbre         enregistre l'arbre d'accessibilité de l'application
                                                 (pour diagnostiquer si Launch n'est pas trouvé)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .config import config

UI_EXE = "iRacingUI.exe"
WINDOW_NAME = "iRacing"
NO_WINDOW = 0x08000000
COLD_START_S = 240.0     # démarrer l'application et se connecter peut prendre plusieurs minutes
POLL_S = 0.4             # on regarde l'état réel souvent plutôt que d'attendre un délai fixe

# Libellés reconnus (lettres seules, minuscules), anglais et français par précaution.
LAUNCH_LABELS = {"launch", "lancer"}
REPLAYS_LABELS = {"replays", "rediffusions"}
SEARCH_LABELS = {"search", "rechercher", "recherche"}
NEXT_PAGE_LABELS = {"nextpage", "pagesuivante"}

# Identifiants UI Automation
CONTROL_TYPES = {50000: "Button", 50004: "Edit", 50005: "Hyperlink", 50020: "Text", 50025: "Custom",
                 50026: "Group", 50029: "DataItem", 50030: "Document", 50032: "Window", 50033: "Pane"}
INVOKE_PATTERN, VALUE_PATTERN, SCROLL_ITEM_PATTERN = 10000, 10002, 10017
SCOPE_CHILDREN, SCOPE_DESCENDANTS = 2, 4


# ---------- fonctions pures (testées sans Windows) ----------
def letters(name: str) -> str:
    """« \\ue01eLaunch » -> « launch » : le lien porte un caractère d'icône invisible."""
    return re.sub(r"[^a-z]", "", (name or "").lower())


def find_launch_index(nodes, replay_file):
    """Index du lien Launch dans la ligne de `replay_file`, ou None.
    `nodes` : arbre d'accessibilité dans l'ordre du document, en paires (nom, type).
    La recherche s'arrête à la ligne du replay suivant."""
    target = replay_file.lower()
    start = next((i for i, (n, _t) in enumerate(nodes) if n.lower() == target), None)
    if start is None:
        return None
    for i in range(start + 1, len(nodes)):
        name, ctype = nodes[i]
        if name.lower().endswith(".rpy") and name.lower() != target:
            return None
        if ctype.endswith("Hyperlink") and letters(name) in LAUNCH_LABELS:
            return i
    return None


def find_by_label(nodes, labels, ctype_suffix):
    return next((i for i, (n, t) in enumerate(nodes) if t.endswith(ctype_suffix) and letters(n) in labels), None)


def replay_dir() -> Path:
    """Dossier des replays d'iRacing ([dossiers] replays dans config.toml)."""
    return config().dossiers.replays


def list_replays(folder: Path = None):
    folder = folder or replay_dir()
    if not folder.exists():
        return []
    return sorted(folder.glob("*.rpy"), key=lambda p: p.stat().st_mtime, reverse=True)


def resolve_replay(arg):
    """Nom de fichier du replay à ouvrir : celui donné (nom ou chemin) ou le plus récent."""
    if arg:
        p = Path(arg)
        name = p.name if p.suffix.lower() == ".rpy" else p.name + ".rpy"
        replays = list_replays()
        if any(r.name.lower() == name.lower() for r in replays):
            return next(r.name for r in replays if r.name.lower() == name.lower())
        # nom partiel (« oulton_park8 » pour « rf_1600_oulton_park8.rpy ») : le plus récent qui se termine ainsi,
        # sinon qui le contient
        stem = name[:-4].lower()
        for test in (lambda r: r.stem.lower().endswith(stem), lambda r: stem in r.stem.lower()):
            found = [r for r in replays if test(r)]
            if found:
                return found[0].name
        return name
    replays = list_replays()
    return replays[0].name if replays else None


# ---------- application iRacing ----------
def find_iracing_ui():
    """Chemin d'iRacingUI.exe : celui de config.toml ([outils] iracing_ui), sinon d'après le lien
    iracing:// enregistré par iRacing, sinon Program Files."""
    if config().outils.iracing_ui:
        return config().outils.iracing_ui
    try:
        import winreg
        cmd = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"iracing\shell\open\command")
        m = re.match(r'\s*"([^"]+\.exe)"', cmd) or re.match(r"\s*(\S+\.exe)", cmd, re.I)
        if m:
            return Path(m.group(1))
    except (OSError, ImportError):
        pass
    for base in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", "")):
        exe = Path(base) / "iRacing" / "ui" / UI_EXE
        if exe.exists():
            return exe
    return None


def process_running(exe: str) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}"], capture_output=True, text=True,
                         creationflags=NO_WINDOW).stdout
    return exe.lower() in out.lower()


def _uia():
    import comtypes.client
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U
    return comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation), U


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


def _window(uia):
    kids = uia.GetRootElement().FindAll(SCOPE_CHILDREN, uia.CreateTrueCondition())
    for i in range(kids.Length):
        try:
            el = kids.GetElement(i)
            if el.CurrentName == WINDOW_NAME and exe_of(el.CurrentProcessId).lower() == UI_EXE.lower():
                return el
        except Exception:  # noqa: BLE001  (fenêtre qui disparaît pendant le parcours : COMError)
            continue
    return None


def _elements(uia, window):
    try:
        found = window.FindAll(SCOPE_DESCENDANTS, uia.CreateTrueCondition())
        n = found.Length
    except Exception:  # noqa: BLE001  (page en cours de changement : on réessaiera au tour suivant)
        return [], []
    els, nodes = [], []
    for i in range(n):
        try:
            e = found.GetElement(i)
            nodes.append((e.CurrentName or "", CONTROL_TYPES.get(e.CurrentControlType, str(e.CurrentControlType))))
            els.append(e)
        except Exception:  # noqa: BLE001  (élément disparu entre-temps)
            continue
    return els, nodes


def _pattern(el, pattern_id, iface):
    pat = el.GetCurrentPattern(pattern_id)
    return pat.QueryInterface(iface) if pat else None


def _invoke(el, U):
    try:
        pat = _pattern(el, SCROLL_ITEM_PATTERN, U.IUIAutomationScrollItemPattern)
        if pat:
            pat.ScrollIntoView()
    except Exception:  # noqa: BLE001
        pass
    pat = _pattern(el, INVOKE_PATTERN, U.IUIAutomationInvokePattern)
    if not pat:
        return False
    pat.Invoke()
    return True


def press_launch(replay_file, timeout=60.0, say=print, ecran=None):
    """Active Launch sur la ligne de `replay_file` dans l'application iRacing, en la démarrant
    et en ouvrant sa page Replays si besoin. True si Launch a été activé.
    `ecran` : écran virtuel où tenir les fenêtres de l'application (jamais activées) ;
    None, elles restent où elles sont."""
    from .fenetres_ui import ranger
    try:
        uia, U = _uia()
    except (OSError, ImportError) as e:
        say(f"UI Automation indisponible ({e}). Installer comtypes : pip install -r requirements.txt")
        return False
    if not process_running(UI_EXE):
        exe = find_iracing_ui()
        if not exe:
            say("Application iRacing introuvable.")
            return False
        from .fenetres_ui import placer_appli
        placer_appli(ecran, say=say)    # elle s'ouvre directement sur l'écran virtuel
        say("Démarrage de l'application iRacing…")
        subprocess.Popen(["explorer.exe", str(exe)], creationflags=NO_WINDOW)  # lancée comme l'utilisateur normal
        timeout = max(timeout, COLD_START_S)

    t0 = time.time()
    replays_at = searched = None
    pages_seen = set()
    state = "fenêtre"
    while time.time() - t0 < timeout:
        if process_running("iRacingUpdater.exe"):
            say("iRacing est en train de se mettre à jour : réessayer une fois la mise à jour finie.")
            return False
        ranger(ecran)                   # dès qu'une fenêtre apparaît, hors de l'écran de Quentin
        w = _window(uia)
        if w is None:
            time.sleep(POLL_S)
            continue
        els, nodes = _elements(uia, w)
        if len(nodes) <= 20:            # la page n'est pas encore exposée (démarrage, connexion)
            state = "page"
            time.sleep(POLL_S)
            continue
        i = find_launch_index(nodes, replay_file)
        if i is not None and _invoke(els[i], U):
            return True

        on_replays = any(n.lower().endswith(".rpy") for n, _t in nodes) or (
            replays_at is not None and find_by_label(nodes, SEARCH_LABELS, "Edit") is not None)
        if not on_replays:
            state = "replays"
            if replays_at is None or time.time() - replays_at > 15:
                link = find_by_label(nodes, REPLAYS_LABELS, "Hyperlink")
                if link is not None and _invoke(els[link], U):
                    replays_at = time.time()
            time.sleep(POLL_S)
            continue

        state = "ligne"
        # Le replay n'est pas sur la page affichée : d'abord la recherche, puis page par page.
        if searched is None:
            searched = time.time()
            box = find_by_label(nodes, SEARCH_LABELS, "Edit")
            if box is not None:
                try:
                    vp = _pattern(els[box], VALUE_PATTERN, U.IUIAutomationValuePattern)
                    if vp:
                        vp.SetValue(Path(replay_file).stem)
                        time.sleep(1.0)
                        continue
                except Exception:  # noqa: BLE001
                    pass
        page_key = tuple(n for n, _t in nodes if n.lower().endswith(".rpy"))
        if page_key not in pages_seen:
            pages_seen.add(page_key)
            nxt = find_by_label(nodes, NEXT_PAGE_LABELS, "Button")
            if nxt is not None and els[nxt].CurrentIsEnabled and _invoke(els[nxt], U):
                time.sleep(POLL_S)
                continue
        time.sleep(POLL_S)

    say({
        "fenêtre": "La fenêtre de l'application iRacing n'est pas apparue (connexion faite ?).",
        "page": "L'application n'a affiché aucune page exploitable (connexion ou mise à jour en cours ?).",
        "replays": "Impossible d'ouvrir la page Replays de l'application.",
        "ligne": f"{replay_file} n'apparaît pas dans la liste des replays de l'application.",
    }[state] + " Lancer `python -m iretro.launch_replay --arbre` pour un diagnostic.")
    return False


def wait_for_replay(timeout=300.0, say=print, ecran=None):
    """Attend que le simulateur ait chargé le replay. Renvoie la connexion SDK, ou None.
    Pendant l'attente, les fenêtres de l'application restent sur `ecran` ; une fois le
    replay chargé, l'application est réduite (sans être activée)."""
    from .common import connect
    from .fenetres_ui import ranger, reduire
    ir = None
    fin = time.time() + timeout
    while ir is None and time.time() < fin:
        if ecran is not None:
            ranger(ecran)               # l'application peut ouvrir une fenêtre pendant le chargement
        ir = connect()
        if ir is None:
            time.sleep(0.5)
    if ir is None:
        say("Le simulateur ne répond pas au SDK.")
        return None
    deadline = time.time() + 60
    while time.time() < deadline:
        if ecran is not None:
            ranger(ecran)
        if ir["IsReplayPlaying"] and ir["SessionInfo"]:
            if ecran is not None:
                reduire()
            return ir
        time.sleep(0.25)
    say("Simulateur lancé mais aucun replay en lecture.")
    return ir


def open_replay(replay=None, say=print, ecran=None):
    """Ouvre un replay et renvoie la connexion SDK, prête à être pilotée. None en cas d'échec.
    `ecran` : écran virtuel où tenir les fenêtres d'iRacing ; fermer ensuite avec
    `fermer_iracing(..., avant_appli=fenetres_ui.liberer)`."""
    name = resolve_replay(replay)
    if not name:
        say(f"Aucun replay dans {replay_dir()}.")
        return None
    if process_running("iRacingSim64DX11.exe"):
        say("Le simulateur est déjà ouvert : le fermer d'abord pour ouvrir un autre replay.")
        return None
    say(f"Ouverture de {name}…")
    from .fenetres_ui import garder
    garder(ecran)                   # prévenu dès qu'une fenêtre d'iRacing se montre
    if not press_launch(name, say=say, ecran=ecran):
        return None
    say("Launch activé, chargement du simulateur…")
    return wait_for_replay(say=say, ecran=ecran)


def dump_tree(say=print):
    uia, _U = _uia()
    w = _window(uia)
    if w is None:
        say("Fenêtre de l'application iRacing introuvable.")
        return
    from .common import data_dir
    out = data_dir("diagnostics") / f"arbre-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(_elements(uia, w)[1], ensure_ascii=False, indent=0), encoding="utf-8")
    say(f"Arbre enregistré : {out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("replay", nargs="?", help="nom ou chemin du .rpy (défaut : le plus récent)")
    p.add_argument("--liste", action="store_true")
    p.add_argument("--arbre", action="store_true")
    a = p.parse_args()
    if a.liste:
        for r in list_replays():
            print(f"{datetime.fromtimestamp(r.stat().st_mtime):%d/%m/%Y %H:%M}  {r.name}")
        return
    if a.arbre:
        return dump_tree()
    ir = open_replay(a.replay)
    if ir is None:
        sys.exit(1)
    print(f"Replay chargé : {(ir['WeekendInfo'] or {}).get('TrackDisplayName', '?')}")
    ir.shutdown()


if __name__ == "__main__":
    main()
