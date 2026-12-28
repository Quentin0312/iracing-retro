"""Fenêtres de l'application iRacing (iRacingUI.exe) tenues hors de l'écran de Quentin.

Pendant la chaîne, le simulateur tourne sur l'écran virtuel (ecran_capture). L'application
iRacing, elle, s'ouvrait sur l'écran principal et revenait au premier plan à chaque étape.
Ici on déplace toutes ses fenêtres sur l'écran virtuel, sans jamais les activer (pas de vol
du clavier), dès qu'elles apparaissent. À la fin, la fenêtre principale retrouve sa position
d'origine, réduite : rien ne réapparaît devant Quentin, et quand il rouvre l'application
pour jouer, elle est là où il l'avait laissée.

Sonder ne suffit pas (essai du 19/12 : l'application s'est encore montrée devant Quentin
entre deux tours). `garder(ecran)` installe donc un crochet Windows (SetWinEventHook) qui
est prévenu à l'instant où une fenêtre d'iRacing devient visible, bouge, sort de la
réduction ou prend le premier plan : elle est renvoyée sur l'écran virtuel aussitôt, et
le premier plan rendu à la fenêtre de Quentin.

Brique indépendante : `garder(ecran)` avant d'ouvrir iRacing, `ranger(ecran)` en plus à
chaque tour d'attente, `liberer()` une fois le simulateur fermé, juste avant de fermer
l'application (fermer_iracing(..., avant_appli=liberer)). Sans écran virtuel (ecran=None),
les fenêtres restent où elles sont, mais une fenêtre réduite est rouverte sans être activée.
"""
import functools
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .ecran_capture import Ecran
from .fermeture import SIM_EXE, UI_EXE
from .filet import lancer_gardien, pid_vivant, reparer_runonce, runonce

RUNONCE_APPLI = "iRetroRemettreAppli"
_exes = {UI_EXE.lower()}   # programmes dont les fenêtres sont gardées (autre chose : essai)
SW_SHOWMINNOACTIVE, SW_SHOWNOACTIVATE = 7, 4
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x4, 0x10
PC_SERT_MS = 60_000        # clavier ou souris touchés depuis moins longtemps : quelqu'un est là


# ---------- fonctions pures (testées sans Windows) ----------
@dataclass(frozen=True)
class Rect:
    gauche: int
    haut: int
    droite: int
    bas: int

    @property
    def largeur(self) -> int:
        return self.droite - self.gauche

    @property
    def hauteur(self) -> int:
        return self.bas - self.haut


def rect_sur_ecran(r: Rect, ecran: Ecran) -> Rect:
    """La fenêtre posée en haut à gauche de l'écran, à sa taille si elle y tient."""
    lg, ht = min(max(r.largeur, 200), ecran.largeur), min(max(r.hauteur, 150), ecran.hauteur)
    return Rect(ecran.x, ecran.y, ecran.x + lg, ecran.y + ht)


def sur_ecran(r: Rect, ecran: Ecran) -> bool:
    cx, cy = (r.gauche + r.droite) // 2, (r.haut + r.bas) // 2
    return ecran.x <= cx < ecran.x + ecran.largeur and ecran.y <= cy < ecran.y + ecran.hauteur


def decaler(r: Rect, dx: int, dy: int) -> Rect:
    return Rect(r.gauche + dx, r.haut + dy, r.droite + dx, r.bas + dy)


def etat_fenetre_sur_ecran(texte: str, ecran: Ecran) -> str:
    """config.json de l'appli iRacing (Electron) avec sa fenêtre posée sur `ecran`, non
    agrandie, à sa taille si elle y tient. Les autres réglages restent tels quels."""
    import json
    donnees = json.loads(texte)
    ws = donnees.get("windowState") if isinstance(donnees.get("windowState"), dict) else {}
    r = rect_sur_ecran(Rect(0, 0, int(ws.get("width") or 1280), int(ws.get("height") or 720)), ecran)
    donnees["windowState"] = {**ws, "x": r.gauche, "y": r.haut, "width": r.largeur, "height": r.hauteur,
                              "isMaximized": False}
    return json.dumps(donnees, indent="\t", ensure_ascii=False)


def origine_depuis_note(texte: str):
    """(Rect en coordonnées d'écran, agrandie) d'après le windowState d'un config.json de
    l'appli ; None s'il est illisible."""
    import json
    try:
        ws = json.loads(texte).get("windowState") or {}
        x, y, w, h = (int(ws[k]) for k in ("x", "y", "width", "height"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    return Rect(x, y, x + w, y + h), bool(ws.get("isMaximized"))


# ---------- réglages de l'appli (config.json), appli fermée ----------
def _config_appli() -> Path:
    from .config import config
    return config().dossiers.appli_iracing / "config.json"


def _note_appli() -> Path:
    from .common import DATA_DIR
    return DATA_DIR / "etat" / "appli-iracing-config.json"


def _appli_ouverte() -> bool:
    from .iracing.app_ui import process_running
    return sys.platform == "win32" and process_running(UI_EXE)


def remettre_appli(say=print) -> bool:
    """Remet config.json de l'appli tel qu'il était (octet pour octet), une fois l'appli
    fermée (elle le réécrit en se fermant). False si l'appli est encore ouverte : la copie
    est gardée et remise la fois suivante."""
    note = _note_appli()
    if not note.exists():
        return True
    if _appli_ouverte():
        say("Appli iRacing encore ouverte : sa position d'origine sera remise plus tard.")
        return False
    cible = _config_appli()
    tmp = cible.with_name(cible.name + ".iretro-tmp")
    tmp.write_bytes(note.read_bytes())
    tmp.replace(cible)
    note.unlink()
    runonce(RUNONCE_APPLI, "fenetres_ui", ["--remettre-appli"], False)
    return True


def appli_deplacee() -> bool:
    """La chaîne a déplacé l'appli iRacing (sa position d'origine attend d'être remise) : c'est
    donc elle qui l'a ouverte (`placer_appli` n'agit que sur l'appli fermée)."""
    return _note_appli().exists()


def remettre_appli_plus_tard(say=print) -> bool:
    """`remettre_appli`, et si l'appli est encore ouverte, un gardien qui le fera à sa fermeture
    (celui de la chaîne a pu mourir avec elle). True si c'est déjà fait."""
    if remettre_appli(say):
        return True
    lancer_gardien("fenetres_ui", ["--gardien"], say)
    return False


def reparer_filet(say=print) -> None:
    """Entrée RunOnce de l'appli laissée par une chaîne tuée net, dont le script a disparu."""
    fait = reparer_runonce(RUNONCE_APPLI, "fenetres_ui", ["--remettre-appli"], appli_deplacee())
    if fait:
        say(f"Appli iRacing : remise à l'ouverture de session {fait}.")


def placer_appli(ecran: Ecran | None, say=print) -> bool:
    """Avant de démarrer l'appli (fermée) : elle s'ouvrira directement sur `ecran`.
    True si config.json a été modifié : appeler `remettre_appli` une fois l'appli fermée."""
    if ecran is None or _appli_ouverte():
        return False
    remettre_appli(say)                      # reste d'un traitement interrompu
    cible = _config_appli()
    if not cible.exists():
        return False
    brut = cible.read_bytes()
    try:
        neuf = etat_fenetre_sur_ecran(brut.decode("utf-8"), ecran)
    except (ValueError, UnicodeDecodeError) as e:
        say(f"Réglages de l'appli iRacing illisibles ({e}) : position inchangée.")
        return False
    note = _note_appli()
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_bytes(brut)                   # l'original d'abord, puis la modification
    runonce(RUNONCE_APPLI, "fenetres_ui", ["--remettre-appli"], True)   # PC coupé net
    tmp = cible.with_name(cible.name + ".iretro-tmp")
    tmp.write_text(neuf, encoding="utf-8")
    tmp.replace(cible)
    lancer_gardien("fenetres_ui", ["--gardien"], say)                    # chaîne plantée
    return True


def _attendre_puis_remettre(pid: int | None = None) -> None:
    """Gardien / RunOnce : attend la fin de la chaîne (pid), puis la fermeture de l'appli."""
    while pid and pid_vivant(pid) and _note_appli().exists():
        time.sleep(2.0)
    while _note_appli().exists() and _appli_ouverte():
        time.sleep(5.0)
    remettre_appli(say=lambda _m: None)


# ---------- Windows ----------
_origines: dict = {}   # hwnd -> WINDOWPLACEMENT d'origine (vu la première fois)
_etat = {"laisser_reduites": False}   # vrai après reduire() : la garde ne rouvre plus l'appli
journal: list = []     # ce que ranger a vu et fait (diagnostic)


def _noter(*infos) -> None:
    if len(journal) < 500:
        journal.append((round(time.time(), 2),) + infos)


@functools.lru_cache(maxsize=1)
def _api():
    import ctypes
    from ctypes import wintypes

    class WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                    ("rcNormalPosition", wintypes.RECT)]
    return ctypes, wintypes, ctypes.WinDLL("user32", use_last_error=True), WINDOWPLACEMENT


def _fenetres_ui() -> list:
    """Fenêtres visibles de premier niveau de l'application iRacing."""
    ctypes, wintypes, user32, _ = _api()
    from .iracing.app_ui import exe_of
    trouvees = []
    Proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def rappel(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if exe_of(pid.value).lower() in _exes:
                trouvees.append(hwnd)
        return True

    user32.EnumWindows(Proc(rappel), 0)
    return trouvees


def _decalage_espace_travail():
    """rcNormalPosition est en coordonnées de l'espace de travail (écran principal sans la
    barre des tâches) : décalage à ajouter aux coordonnées d'écran."""
    ctypes, wintypes, user32, _ = _api()
    zone = wintypes.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(zone), 0)   # SPI_GETWORKAREA
    return -zone.left, -zone.top


def ranger(ecran: Ecran | None) -> None:
    """Envoie les fenêtres de l'application sur `ecran`, sans les activer. Ne lève jamais."""
    if sys.platform != "win32":
        return
    try:
        ctypes, wintypes, user32, WP = _api()
        try:
            user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
        dx, dy = _decalage_espace_travail()
        for hwnd in _fenetres_ui():
            wp = WP()
            wp.length = ctypes.sizeof(WP)
            if not user32.GetWindowPlacement(hwnd, ctypes.byref(wp)):
                continue
            if hwnd not in _origines:
                copie = WP()
                ctypes.memmove(ctypes.byref(copie), ctypes.byref(wp), ctypes.sizeof(WP))
                _origines[hwnd] = copie
            n = wp.rcNormalPosition
            normal = decaler(Rect(n.left, n.top, n.right, n.bottom), -dx, -dy)   # en coordonnées d'écran
            reduite = wp.showCmd in (2, 6, 7) or user32.IsIconic(hwnd)
            if ecran is None:
                if reduite:   # une fenêtre réduite n'expose pas sa page
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                continue
            if reduite and _etat["laisser_reduites"]:
                # Réduite exprès : elle le reste, mais se rouvrirait sur l'écran virtuel.
                if not sur_ecran(normal, ecran):
                    cible = decaler(rect_sur_ecran(normal, ecran), dx, dy)
                    wp.rcNormalPosition = wintypes.RECT(cible.gauche, cible.haut, cible.droite, cible.bas)
                    wp.showCmd, wp.flags = SW_SHOWMINNOACTIVE, 0
                    user32.SetWindowPlacement(hwnd, ctypes.byref(wp))
                continue
            if sur_ecran(normal, ecran) and not reduite and not user32.IsZoomed(hwnd):
                continue
            cible = decaler(rect_sur_ecran(normal, ecran), dx, dy)
            wp.rcNormalPosition = wintypes.RECT(cible.gauche, cible.haut, cible.droite, cible.bas)
            wp.showCmd = SW_SHOWNOACTIVATE
            wp.flags = 0
            ok1 = user32.SetWindowPlacement(hwnd, ctypes.byref(wp))
            e1 = ctypes.get_last_error()
            r = rect_sur_ecran(normal, ecran)
            ok2 = user32.SetWindowPos(hwnd, 0, r.gauche, r.haut, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
            e2 = ctypes.get_last_error()
            apres = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(apres))
            _noter("déplacée", hwnd, user32.GetWindow(hwnd, 4), (normal.gauche, normal.haut, normal.droite, normal.bas),
                   ok1, e1, ok2, e2, (apres.left, apres.top, apres.right, apres.bottom))
    except Exception as e:  # noqa: BLE001
        _noter("erreur", repr(e))


def reduire() -> None:
    """Réduit l'application (le simulateur a pris le relais), sans l'activer."""
    if sys.platform != "win32":
        return
    _etat["laisser_reduites"] = True
    try:
        _, _, user32, _ = _api()
        for hwnd in _fenetres_ui():
            user32.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)
    except Exception:  # noqa: BLE001
        pass


def rouvrir() -> None:
    """L'application, réduite pendant le filmage, est rouverte sur l'écran virtuel : réduite, elle
    n'expose pas sa page. Sans effet si la garde ne tourne pas."""
    if _garde.get("ecran") is not None:
        _etat["laisser_reduites"] = False
        ranger(_garde["ecran"])


def montrer() -> None:
    """L'application passe devant les autres fenêtres, sans être activée, et l'écran éteint se rallume. Couverte, ou
    écran éteint, elle ne dessine plus sa page : ses menus ne s'ouvrent pas. Ne lève jamais."""
    if sys.platform != "win32":
        return
    try:
        ctypes, wintypes, user32, _ = _api()
        _touche_sans_effet()
        for hwnd in _fenetres_ui():
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            # Décalée d'un point puis remise : c'est en bougeant qu'elle vérifie si elle est visible.
            for devant, dx in ((-1, 1), (-2, 0)):          # HWND_TOPMOST, puis HWND_NOTOPMOST
                user32.SetWindowPos(hwnd, wintypes.HWND(devant), r.left + dx, r.top, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:  # noqa: BLE001
        pass


def regardee() -> bool:
    """Quelqu'un peut avoir l'application sous les yeux : le PC vient de servir, et elle n'est ni réduite ni couverte.
    Sinon elle ne dessine pas sa page (voir `montrer`)."""
    if sys.platform != "win32":
        return False
    ctypes, wintypes, user32, _ = _api()

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    saisie = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO))
    user32.GetLastInputInfo(ctypes.byref(saisie))
    if (ctypes.windll.kernel32.GetTickCount() - saisie.dwTime) % 2 ** 32 > PC_SERT_MS:
        return False
    for hwnd in _fenetres_ui():
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        points = [wintypes.POINT(r.left + (r.right - r.left) * i // 10, r.top + (r.bottom - r.top) * j // 10)
                  for i in range(1, 10) for j in range(1, 10)]
        if not user32.IsIconic(hwnd) and any(user32.GetAncestor(user32.WindowFromPoint(p), 2) == hwnd for p in points):
            return True
    return False


def remettre() -> None:
    """Position d'origine pour chaque fenêtre encore ouverte, réduite et sans activation.
    À appeler avant de fermer iRacing : l'application enregistre alors sa vraie position."""
    if sys.platform != "win32" or not _origines:
        return
    try:
        ctypes, wintypes, user32, _ = _api()
        # Appli démarrée par la chaîne : sa première position vue est déjà celle de l'écran
        # virtuel (placer_appli) ; la vraie origine est dans la copie de config.json.
        note = _note_appli()
        vraie = origine_depuis_note(note.read_text(encoding="utf-8")) if note.exists() else None
        dx, dy = _decalage_espace_travail()
        for hwnd, wp in list(_origines.items()):
            if user32.IsWindow(hwnd):
                if vraie is not None:
                    r, agrandie = vraie
                    c = decaler(r, dx, dy)
                    wp.rcNormalPosition = wintypes.RECT(c.gauche, c.haut, c.droite, c.bas)
                    wp.showCmd = 3 if agrandie else 1
                if wp.showCmd == 3:          # elle était agrandie : elle le sera en la rouvrant
                    wp.flags |= 2            # WPF_RESTORETOMAXIMIZED
                wp.showCmd = SW_SHOWMINNOACTIVE
                user32.SetWindowPlacement(hwnd, ctypes.byref(wp))
        _origines.clear()
    except Exception:  # noqa: BLE001
        pass


# ---------- garde par crochet Windows ----------
EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MINIMIZEEND = 0x0003, 0x0017
EVENT_OBJECT_SHOW, EVENT_OBJECT_LOCATIONCHANGE = 0x8002, 0x800B
WINEVENT_OUTOFCONTEXT, WINEVENT_SKIPOWNPROCESS = 0x0, 0x2
_garde = {}   # "thread", "tid", "ecran"


def _exe_fenetre(hwnd, cache: dict) -> str:
    ctypes, wintypes, user32, _ = _api()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value not in cache:
        from .iracing.app_ui import exe_of
        cache[pid.value] = exe_of(pid.value).lower()
    return cache[pid.value]


def _touche_sans_effet() -> None:
    """Une saisie pour Windows, sans rien écrire : code de touche non attribué (0xE8), appuyée puis relâchée."""
    _, _, user32, _ = _api()
    user32.keybd_event(0xE8, 0, 0, 0)
    user32.keybd_event(0xE8, 0, 2, 0)          # KEYEVENTF_KEYUP


def _rendre_premier_plan(hwnd) -> None:
    """Redonne le premier plan à `hwnd` (la fenêtre où Quentin était)."""
    ctypes, wintypes, user32, _ = _api()
    if not hwnd or not user32.IsWindow(hwnd):
        return
    _touche_sans_effet()      # Windows ne cède le premier plan qu'au programme qui a reçu la dernière saisie
    k32 = ctypes.windll.kernel32
    moi = k32.GetCurrentThreadId()
    lui = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    attache = lui and lui != moi and user32.AttachThreadInput(moi, lui, True)
    try:
        user32.SetForegroundWindow(hwnd)
    finally:
        if attache:
            user32.AttachThreadInput(moi, lui, False)


def _boucle_garde(ecran: Ecran, pret: threading.Event) -> None:
    ctypes, wintypes, user32, WP = _api()
    try:
        user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass
    _garde["tid"] = ctypes.windll.kernel32.GetCurrentThreadId()
    cache, dernier = {}, {"hwnd": user32.GetForegroundWindow()}
    Proc = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                              wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

    def rappel(_h, event, hwnd, id_objet, id_enfant, _t, _ms):
        try:
            if not hwnd or id_objet != 0 or id_enfant != 0 or user32.GetAncestor(hwnd, 2) != hwnd:
                return
            exe = _exe_fenetre(hwnd, cache)
            if not exe.startswith("iracing") and exe not in _exes:
                if event == EVENT_SYSTEM_FOREGROUND:
                    dernier["hwnd"] = hwnd
                return
            if event == EVENT_SYSTEM_FOREGROUND:
                rendre(exe)
            if exe in _exes:
                ranger(ecran)
            elif exe == SIM_EXE.lower() and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                if not sur_ecran(Rect(r.left, r.top, r.right, r.bottom), ecran):
                    user32.SetWindowPos(hwnd, 0, ecran.x, ecran.y, 0, 0,
                                        SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        except Exception:  # noqa: BLE001
            pass

    def rendre(exe):
        if not dernier["hwnd"]:
            return
        rendus = [t for t in dernier.get("rendus", []) if time.time() - t < 10]
        if len(rendus) < 20:                         # pas de partie de ping-pong sans fin
            rendus.append(time.time())
            _rendre_premier_plan(dernier["hwnd"])
            _noter("premier plan rendu", exe, user32.GetForegroundWindow() == dernier["hwnd"])
        dernier["rendus"] = rendus

    rappel_c = Proc(rappel)
    crochets = [user32.SetWinEventHook(a, b, None, rappel_c, 0, 0,
                                       WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS)
                for a, b in ((EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND),
                             (EVENT_SYSTEM_MINIMIZEEND, EVENT_SYSTEM_MINIMIZEEND),
                             (EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW),
                             (EVENT_OBJECT_LOCATIONCHANGE, EVENT_OBJECT_LOCATIONCHANGE))]
    pret.set()
    msg = wintypes.MSG()
    try:
        while True:
            # Les événements arrivent par la file de messages ; toutes les 0,25 s on vérifie
            # aussi le premier plan, au cas où une tentative de le rendre a échoué.
            user32.MsgWaitForMultipleObjects(0, None, False, 250, 0x04FF)   # QS_ALLINPUT
            fini = False
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):   # PM_REMOVE
                if msg.message == 0x0012:                                    # WM_QUIT
                    fini = True
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            if fini:
                break
            avant = user32.GetForegroundWindow()
            if avant and avant != dernier["hwnd"]:
                exe = _exe_fenetre(avant, cache)
                if exe.startswith("iracing") or exe in _exes:
                    rendre(exe)
    finally:
        for c in crochets:
            if c:
                user32.UnhookWinEvent(c)


def garder(ecran: Ecran | None, exes=None) -> None:
    """Tient les fenêtres d'iRacing sur `ecran` jusqu'à `liberer()`. Sans effet hors
    Windows, sans écran, ou si la garde tourne déjà. `exes` : autres programmes (essai)."""
    if sys.platform != "win32" or ecran is None or _garde.get("thread"):
        return
    if exes:
        _exes.clear()
        _exes.update(e.lower() for e in exes)
    _etat["laisser_reduites"] = False
    ranger(ecran)
    pret = threading.Event()
    t = threading.Thread(target=_boucle_garde, args=(ecran, pret), daemon=True, name="garde-fenetres")
    _garde.update(thread=t, ecran=ecran)
    t.start()
    pret.wait(5)


def liberer(attente_s: float = 1.5) -> None:
    """Fin de la garde. Le simulateur vient de fermer : on laisse à l'application le temps
    de réagir (elle se remontre souvent), toujours gardée, puis la garde s'arrête et
    l'application retrouve sa position d'origine, réduite."""
    t = _garde.get("thread")
    if t is not None:
        time.sleep(attente_s)
        # La garde d'abord arrêtée : sinon elle renverrait aussitôt la fenêtre remise.
        _, _, user32, _ = _api()
        if _garde.get("tid"):
            user32.PostThreadMessageW(_garde["tid"], 0x0012, 0, 0)   # WM_QUIT
        t.join(3)
        _garde.clear()
    remettre()


# ---------- essai sans iRacing ----------
_FENETRE_ESSAI = r"""
import ctypes, sys, time
from ctypes import wintypes
u = ctypes.WinDLL("user32", use_last_error=True)
u.SetProcessDPIAware()
u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.DefWindowProcW.restype = ctypes.c_ssize_t
x, y = int(sys.argv[1]), int(sys.argv[2])
# Fenêtre invisible pour l'oeil (calque transparent à 100 %, ne prend ni clic ni clavier)
WS_EX = 0x80000 | 0x20 | 0x08000000 | 0x80   # LAYERED | TRANSPARENT | NOACTIVATE | TOOLWINDOW
h = u.CreateWindowExW(WS_EX, "STATIC", "iretro-essai-fenetre", 0x80000000 | 0x00C00000, x, y, 400, 300,
                      None, None, None, None)                 # WS_POPUP | WS_CAPTION, pas encore visible
u.SetLayeredWindowAttributes(h, 0, 0, 2)                      # LWA_ALPHA = 0
u.ShowWindow(h, 4)                                            # SW_SHOWNOACTIVATE
t0 = time.time()
while time.time() - t0 < 2.0:
    m = wintypes.MSG()
    while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
        u.TranslateMessage(ctypes.byref(m)); u.DispatchMessageW(ctypes.byref(m))
    time.sleep(0.01)
r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r))
print(r.left, r.top, r.right, r.bottom)
u.DestroyWindow(h)
"""


def essai() -> bool:
    """Prouve sans iRacing que la garde renvoie aussitôt sur l'écran virtuel une fenêtre
    d'un autre programme qui s'ouvre sur l'écran principal. La fenêtre d'essai est
    transparente et ne prend jamais le clavier : rien ne se voit."""
    from .ecran_capture import EcranOccupe, EcranVirtuelAbsent, choisir_ecran, ecran_d_essai, lister_ecrans
    try:
        with ecran_d_essai() as virtuel:
            return _essai_sur(virtuel or choisir_ecran(lister_ecrans()), lister_ecrans())
    except (EcranOccupe, EcranVirtuelAbsent) as e:
        print(e)
        return False


def _essai_sur(ecran: Ecran | None, ecrans: list[Ecran]) -> bool:
    import subprocess
    principal = next((e for e in ecrans if e.principal), None)
    if ecran is None or principal is None:
        print("Pas d'écran virtuel : rien à essayer.")
        return False
    exe = Path(sys.executable)
    garder(ecran, exes={exe.name})
    try:
        out = subprocess.run([str(exe), "-I", "-c", _FENETRE_ESSAI, str(principal.x + 100), str(principal.y + 100)],
                             capture_output=True, text=True, timeout=20).stdout.split()
    finally:
        liberer(attente_s=0)
        _exes.clear()
        _exes.add(UI_EXE.lower())
    if len(out) != 4:
        print("Fenêtre d'essai sans réponse.")
        return False
    r = Rect(*map(int, out))
    ok = sur_ecran(r, ecran)
    print(f"Fenêtre d'essai ouverte en {principal.x + 100},{principal.y + 100} (écran principal), "
          f"finie en {r.gauche},{r.haut} : {'sur l’écran virtuel, OK' if ok else 'PAS déplacée'}.")
    for ligne in journal:
        print(" ", ligne)
    return ok


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--remettre-appli", action="store_true",
                   help="remet la position d'origine de l'appli iRacing (dès qu'elle est fermée)")
    g.add_argument("--gardien", type=int, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.gardien:
        return _attendre_puis_remettre(a.gardien)
    if a.remettre_appli:
        return _attendre_puis_remettre()
    sys.exit(0 if essai() else 1)


if __name__ == "__main__":
    main()
