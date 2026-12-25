"""Sortie audio d'un seul programme, comme dans Paramètres > Son > Volume des applications.

Windows sait envoyer un programme précis sur une autre sortie que celle par défaut
(« préférences de périphérique par application »). Ce réglage n'a pas d'API publique :
on passe par l'interface interne IAudioPolicyConfigFactory, celle qu'utilisent la page
des Paramètres, EarTrumpet ou SoundVolumeView.

Le réglage est enregistré par Windows pour l'exécutable (il vaut aussi aux lancements
suivants) : il faut donc le remettre à la fin, et seulement tant que le programme
tourne, car l'API le désigne par un numéro de processus.

Appelée dès le démarrage du programme, l'API répond 0x80070057 (essai du 19/12, Windows 11
build 26300) : Windows ne connaît le programme qu'une fois sa première session audio ouverte.
Il faut donc redemander sans cesse jusqu'à ce qu'elle accepte (`son_capture`).

Brique indépendante, sans rien de propre à iRacing.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass

E_RENDER = 0
ROLES = (0, 1)   # eConsole, eMultimedia : ceux que règle la page des Paramètres
_PREFIXE = "\\\\?\\SWD#MMDEVAPI#"
_SUFFIXE_RENDU = "#{e6327cad-dcec-4949-ae8a-991e976a79d2}"
# L'interface a changé d'identifiant avec Windows 10 21H2 ; ses méthodes, non.
_IIDS = ("{ab3d4648-e242-459f-b02f-541c70306324}", "{2a59116d-6c4f-45e0-a74f-707e3fef9258}")
_SET, _GET = 25, 26   # rangs dans la table : IInspectable (6) + 19 méthodes avant


@dataclass(frozen=True)
class Sortie:
    id: str        # id Windows : {0.0.0.00000000}.{guid}
    nom: str


# ---------- fonctions pures (testées sans Windows) ----------
def chemin_peripherique(sortie_id: str) -> str:
    """{0.0.0.00000000}.{guid} -> la forme attendue par l'API."""
    return f"{_PREFIXE}{sortie_id}{_SUFFIXE_RENDU}" if sortie_id else ""


def id_sortie(chemin: str) -> str:
    """Inverse de chemin_peripherique ; « » pour « sortie par défaut »."""
    m = re.search(r"(\{[0-9.]+\}\.\{[0-9a-fA-F-]{36}\})", chemin or "")
    return m.group(1) if m else ""


# ---------- Windows ----------
def lister_sorties() -> tuple[list[Sortie], str | None]:
    """(sorties audio actives, id de la sortie par défaut)."""
    if sys.platform != "win32":
        return [], None
    import comtypes
    from pycaw.constants import CLSID_MMDeviceEnumerator
    from pycaw.pycaw import IMMDeviceEnumerator
    from pycaw.utils import AudioUtilities
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator,
                                     comtypes.CLSCTX_INPROC_SERVER)
    try:
        defaut = enum.GetDefaultAudioEndpoint(0, 0).GetId()  # eRender, eConsole
    except comtypes.COMError:
        defaut = None
    coll = enum.EnumAudioEndpoints(0, 1)  # eRender, DEVICE_STATE_ACTIVE
    sorties = []
    for i in range(coll.GetCount()):
        try:
            d = AudioUtilities.CreateDevice(coll.Item(i))
            sorties.append(Sortie(d.id, d.FriendlyName or ""))
        except Exception:  # noqa: BLE001
            continue
    return sorties, defaut


_fabrique = None


def reset_policy_factory() -> None:
    """Oublie la fabrique COM du routage : elle est liée au fil qui l'a créée, la suivante sera
    recréée pour le fil courant (`son_capture`, à chaque nouveau fil qui touche au routage)."""
    global _fabrique
    _fabrique = None


def _api():
    import ctypes
    from ctypes import wintypes
    combase = ctypes.windll.combase
    combase.WindowsCreateString.argtypes = [wintypes.LPCWSTR, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
    combase.WindowsGetStringRawBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    combase.WindowsGetStringRawBuffer.restype = wintypes.LPCWSTR
    return ctypes, combase


def _hstring(texte: str):
    ctypes, combase = _api()
    h = ctypes.c_void_p()
    if texte:
        combase.WindowsCreateString(texte, len(texte), ctypes.byref(h))
    return h


def _fabrique_policy():
    global _fabrique
    if _fabrique is not None:
        return _fabrique
    # comtypes d'abord : à son import il initialise COM dans ce fil dans son propre mode
    # (STA). Initialiser d'abord en multithread (RoInitialize(1)) faisait échouer tout
    # `import comtypes` qui suivait (RPC_E_CHANGED_MODE), donc l'ouverture du replay par
    # UI Automation et la liste des sorties audio : lot du 20/12, 8 replays sur 8 en échec.
    import comtypes  # noqa: F401
    ctypes, combase = _api()
    # Fil où COM n'est pas encore prêt : l'initialiser. Déjà prêt : code d'erreur renvoyé
    # (windll ne lève rien), sans effet.
    combase.RoInitialize(1)              # RO_INIT_MULTITHREADED
    nom = _hstring("Windows.Media.Internal.AudioPolicyConfig")
    try:
        for iid in _IIDS:
            guid = (ctypes.c_byte * 16)()
            ctypes.oledll.ole32.IIDFromString(iid, ctypes.byref(guid))
            p = ctypes.c_void_p()
            if combase.RoGetActivationFactory(nom, ctypes.byref(guid), ctypes.byref(p)) == 0 and p.value:
                _fabrique = p
                return p
    finally:
        combase.WindowsDeleteString(nom)
    raise OSError("préférences audio par application indisponibles sur ce Windows")


def _methode(rang, *types):
    ctypes, _ = _api()
    p = _fabrique_policy()
    table = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)
    return proto(table[rang]), p


def lire(pid: int) -> str:
    """Sortie imposée au programme `pid` (id Windows), « » s'il suit la sortie par défaut."""
    ctypes, combase = _api()
    get, p = _methode(_GET, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
    h = ctypes.c_void_p()
    hr = get(p, pid, E_RENDER, ROLES[1], ctypes.byref(h))   # eConsole y est refusé (0x80070057)
    if hr != 0:
        raise OSError(f"lecture refusée (0x{hr & 0xFFFFFFFF:08X})")
    try:
        return id_sortie(combase.WindowsGetStringRawBuffer(h, None) or "") if h.value else ""
    finally:
        if h.value:
            combase.WindowsDeleteString(h)


def imposer(pid: int, sortie_id: str) -> None:
    """Envoie le programme `pid` sur `sortie_id` ; « » le rend à la sortie par défaut."""
    ctypes, combase = _api()
    set_, p = _methode(_SET, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
    h = _hstring(chemin_peripherique(sortie_id))
    try:
        for role in ROLES:
            hr = set_(p, pid, E_RENDER, role, h)
            if hr != 0:
                raise OSError(f"réglage refusé (0x{hr & 0xFFFFFFFF:08X})")
    finally:
        if h.value:
            combase.WindowsDeleteString(h)


def disponible() -> bool:
    if sys.platform != "win32":
        return False
    try:
        _fabrique_policy()
        return True
    except OSError:
        return False


def _sessions(pid: int):
    """Les sessions audio du programme `pid` : (sortie, contrôle de la session)."""
    import comtypes
    from pycaw.pycaw import IAudioSessionControl2, IAudioSessionManager2
    from pycaw.utils import AudioUtilities
    for d in AudioUtilities.GetAllDevices(0, 1):  # eRender, actives
        try:
            mgr = d._dev.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
            en = mgr.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            siennes = [c for c in (en.GetSession(j) for j in range(en.GetCount()))
                       if c.QueryInterface(IAudioSessionControl2).GetProcessId() == pid]
        except Exception:  # noqa: BLE001  (sortie débranchée pendant le parcours)
            continue
        yield from ((d, c) for c in siennes)


def a_une_session(pid: int) -> bool:
    """Le programme `pid` a-t-il une session audio ouverte (sur n'importe quelle sortie) ?"""
    return any(True for _ in _sessions(pid))


def entendu_ailleurs(pid: int, sortie_id: str, seuil: float = 0.001) -> str | None:
    """Nom d'une sortie autre que `sortie_id` où le programme `pid` se fait entendre en ce moment, sinon None.
    Le réglage peut être bien en place et un flux déjà ouvert être resté où il était."""
    from pycaw.pycaw import IAudioMeterInformation
    for sortie, session in _sessions(pid):
        try:
            if sortie.id != sortie_id and session.QueryInterface(IAudioMeterInformation).GetPeakValue() > seuil:
                return sortie.FriendlyName or sortie.id
        except Exception:  # noqa: BLE001  (session fermée entre-temps)
            continue
    return None
