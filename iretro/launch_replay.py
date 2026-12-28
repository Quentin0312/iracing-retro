"""Ouvre un replay iRacing sans clic : appuie sur « Launch » dans l'application iRacing.

Le simulateur ne s'ouvre pas sur un replay en ligne de commande, et aucun programme
n'est associé aux fichiers .rpy. On passe donc par l'application iRacing (`iracing.app_ui`) :
on y trouve la ligne du replay par son nom de fichier, puis le lien « Launch » de cette
ligne, et on l'active. L'application fait tout le reste (connexion, anti-triche, démarrage
du simulateur).

Le jeu s'ouvre toujours à l'écran, jamais dans le casque VR, quel que soit le réglage de
l'application, retrouvé aussitôt après (`iracing.display_mode`).

Ensuite le script attend que le simulateur réponde au SDK avec le replay chargé.

Usage :
  python -m iretro.launch_replay                 le replay le plus récent
  python -m iretro.launch_replay "nom.rpy"       un replay précis (nom ou chemin)
  python -m iretro.launch_replay --liste         les replays trouvés, du plus récent au plus ancien
  python -m iretro.launch_replay --arbre         enregistre l'arbre d'accessibilité de l'application
                                                 (pour diagnostiquer si Launch n'est pas trouvé)
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .awake import press_unassigned_key, session_locked
from .config import config
from .fermeture import SIM_EXE, UI_EXE
from .iracing import display_mode
from .iracing.app_ui import MIN_NODES, NO_WINDOW, App, find_by_label, letters, process_running, save_tree

COLD_START_S = 240.0     # démarrer l'application et se connecter peut prendre plusieurs minutes
POLL_S = 0.4             # on regarde l'état réel souvent plutôt que d'attendre un délai fixe
SHOW_S = 8.0             # rien d'utile depuis ce temps : l'application est peut-être cachée

# Libellés reconnus (lettres seules, minuscules), en anglais et en français. L'application prend la langue choisie dans
# le jeu : ce qui ne se traduit pas (icône du lien, adresse de la page) sert quand le libellé n'est pas connu.
LAUNCH_LABELS, LAUNCH_ICON = {"launch", "lancer"}, "\ue01e"
REPLAYS_LABELS, REPLAYS_URL = {"replays", "rediffusions"}, re.compile(r"/replays?(?:[/?#]|$)", re.I)
SEARCH_LABELS = {"search", "rechercher", "recherche"}
NEXT_PAGE_LABELS = {"nextpage", "pagesuivante"}


# ---------- fonctions pures (testées sans Windows) ----------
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
        if ctype.endswith("Hyperlink") and (LAUNCH_ICON in name or letters(name) in LAUNCH_LABELS):
            return i
    return None


def find_replays_link(app, nodes):
    """Index du lien de la page Replays : par son libellé, sinon par son adresse."""
    link = find_by_label(nodes, REPLAYS_LABELS, "Hyperlink")
    if link is not None:
        return link
    return next((i for i, (_n, t) in enumerate(nodes) if t.endswith("Hyperlink") and REPLAYS_URL.search(app.value(i))), None)


def find_search_box(nodes):
    """Index du champ de recherche : par son libellé, sinon le seul champ de la page."""
    fields = [i for i, (_n, t) in enumerate(nodes) if t.endswith("Edit")]
    named = find_by_label(nodes, SEARCH_LABELS, "Edit")
    return named if named is not None or len(fields) != 1 else fields[0]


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


def start_app(ecran=None, say=print) -> bool:
    """Démarre l'application iRacing. False si elle n'est pas installée."""
    from .fenetres_ui import placer_appli
    exe = find_iracing_ui()
    if not exe:
        say("Application iRacing introuvable.")
        return False
    placer_appli(ecran, say=say)    # elle s'ouvre directement sur l'écran virtuel
    say("Démarrage de l'application iRacing…")
    subprocess.Popen(["explorer.exe", str(exe)], creationflags=NO_WINDOW)  # lancée comme l'utilisateur normal
    return True


def press_launch(replay_file, timeout=60.0, say=print, ecran=None, before_launch=None):
    """Active Launch sur la ligne de `replay_file` dans l'application iRacing, en la démarrant
    et en ouvrant sa page Replays si besoin. True si Launch a été activé.
    `ecran` : écran virtuel où tenir les fenêtres de l'application (jamais activées) ;
    None, elles restent où elles sont.
    `before_launch(app)` : appelé une fois, la ligne trouvée et avant de l'activer."""
    from .fenetres_ui import montrer, ranger
    try:
        app = App()
    except (OSError, ImportError) as e:
        say(f"UI Automation indisponible ({e}). Installer comtypes : pip install -r requirements.txt")
        return False
    started = not process_running(UI_EXE)
    if started:
        if not start_app(ecran, say):
            return False
        timeout = max(timeout, COLD_START_S)

    t0 = shown_at = time.time()
    replays_at = searched = None
    pages_seen = set()
    state = "fenêtre"
    while time.time() - t0 < timeout:
        if process_running("iRacingUpdater.exe"):
            say("iRacing est en train de se mettre à jour : réessayer une fois la mise à jour finie.")
            return False
        ranger(ecran)                   # dès qu'une fenêtre apparaît, hors de l'écran de Quentin
        if time.time() - shown_at > SHOW_S:   # couverte, ou écran éteint, elle ne dessine plus sa page
            montrer()
            shown_at = time.time()
            if state == "fenêtre" and not started:   # elle tourne sans fenêtre : démarrée de nouveau, elle en montre une
                started = start_app(ecran, say)
                timeout += COLD_START_S if started else 0
        nodes = app.read()
        if nodes is None:
            time.sleep(POLL_S)
            continue
        if len(nodes) <= MIN_NODES:     # la page n'est pas encore exposée (démarrage, connexion)
            state = "page"
            time.sleep(POLL_S)
            continue
        i = find_launch_index(nodes, replay_file)
        if i is not None and before_launch is not None:
            avant = time.time()
            before_launch(app)
            before_launch = None
            shown_at = time.time()
            t0 += shown_at - avant      # la page a changé : la ligne est relue avant de l'activer
            continue
        if i is not None and app.invoke(i):
            return True

        on_replays = any(n.lower().endswith(".rpy") for n, _t in nodes) or (
            replays_at is not None and find_by_label(nodes, SEARCH_LABELS, "Edit") is not None)
        if not on_replays:
            state = "replays"
            if replays_at is None or time.time() - replays_at > 15:
                link = find_replays_link(app, nodes)
                if link is not None and app.invoke(link):
                    replays_at = time.time()
            time.sleep(POLL_S)
            continue

        state = "ligne"
        # Le replay n'est pas sur la page affichée : d'abord la recherche, puis page par page.
        if searched is None:
            searched = time.time()
            box = find_search_box(nodes)
            if box is not None:
                try:
                    if app.set_value(box, Path(replay_file).stem):
                        time.sleep(1.0)
                        continue
                except Exception:  # noqa: BLE001
                    pass
        page_key = tuple(n for n, _t in nodes if n.lower().endswith(".rpy"))
        if page_key not in pages_seen:
            pages_seen.add(page_key)
            nxt = find_by_label(nodes, NEXT_PAGE_LABELS, "Button")
            if nxt is not None and app.enabled(nxt) and app.invoke(nxt):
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
    `display_mode.NotOnMonitor` si rien ne prouve que le jeu s'ouvre à l'écran (il est alors refermé), ou si la
    session Windows est verrouillée.
    `ecran` : écran virtuel où tenir les fenêtres d'iRacing ; fermer ensuite avec
    `fermer_iracing(..., avant_appli=fenetres_ui.liberer)`."""
    name = resolve_replay(replay)
    if not name:
        say(f"Aucun replay dans {replay_dir()}.")
        return None
    if process_running(SIM_EXE):
        say("Le simulateur est déjà ouvert : le fermer d'abord pour ouvrir un autre replay.")
        return None
    say(f"Ouverture de {name}…")
    from .fenetres_ui import garder, ranger
    press_unassigned_key()          # écran éteint : rallumé
    garder(ecran)                   # prévenu dès qu'une fenêtre d'iRacing se montre
    vu = {"app": None, "mode": None}
    deja = display_mode.game_pids()

    def a_l_ecran(app):
        vu.update(app=app, mode=display_mode.force_monitor(app, say=say))
    if not press_launch(name, say=say, ecran=ecran, before_launch=a_l_ecran):
        if session_locked():
            raise display_mode.NotOnMonitor("La session Windows est verrouillée : l'application iRacing ne montre rien, "
                                            "rien n'est filmé.")
        return None
    say("Launch activé, chargement du simulateur…")
    if not display_mode.check_launch(vu["mode"], deja, vu["app"], say=say, tick=lambda: ranger(ecran)):
        say(f"Le simulateur n'a pas démarré (ce que l'application montre : {save_tree(vu['app'], 'arbre-lancement.json')}).")
        return None
    display_mode.try_restore(vu["app"], say=say)    # le jeu a reçu son mode : le choix de Quentin revient tout de suite
    return wait_for_replay(say=say, ecran=ecran)


def dump_tree(say=print):
    app = App()
    if app.read() is None:
        say("Fenêtre de l'application iRacing introuvable.")
        return
    say(f"Arbre enregistré : {save_tree(app, f'arbre-{datetime.now():%Y%m%d-%H%M%S}.json')}")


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
    try:
        ir = open_replay(a.replay)
    except display_mode.NotOnMonitor as e:
        sys.exit(str(e))
    if ir is None:
        sys.exit(1)
    print(f"Replay chargé : {(ir['WeekendInfo'] or {}).get('TrackDisplayName', '?')}")
    ir.shutdown()


if __name__ == "__main__":
    main()
