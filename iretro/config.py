"""Configuration unique de l'outil : chemins, dossier de sortie, réglages de capture et du lot.

Ordre de priorité, du plus fort au plus faible :

1. les options de la ligne de commande (``--camera-course``, ``--ffmpeg``...) ;
2. les variables d'environnement ``IRETRO_*`` (voir ``VARIABLES``), pratiques pour un essai ;
3. le fichier de réglages de l'utilisateur (voir plus bas), ou celui que désigne ``IRETRO_CONFIG`` ;
4. les valeurs par défaut ci-dessous, déduites de la machine (dossier Documents, PATH...).

Le fichier de réglages vit hors du dossier du code, pour qu'une appli installée le retrouve et
qu'une mise à jour ne l'écrase pas : ``%APPDATA%\\iRacingRetro\\config.toml`` sous Windows,
``~/.config/iRacingRetro/config.toml`` ailleurs (``IRETRO_CONFIG_DIR`` désigne un autre dossier,
pour les tests). Au premier lancement, ``config()`` le crée à partir de l'ancien ``config.toml``
de la racine du dépôt s'il existe (chemins relatifs rendus absolus), et y fixe le dossier des
sorties actuel : les données déjà produites restent où elles sont. L'ancien fichier n'est plus lu
ensuite (``python -m iretro.config`` le signale).

Sans réglage, tout fonctionne avec les valeurs par défaut : le fichier ne sert qu'à changer
quelque chose. ``config.exemple.toml`` liste chaque réglage avec sa valeur par défaut (un test
vérifie qu'il reste aligné sur ce module) ; c'est aussi le modèle commenté du fichier créé.
``python -m iretro.config`` affiche la configuration effective et d'où vient chaque valeur.

Les chemins relatifs du fichier partent du dossier du fichier ; ``~`` désigne le dossier
personnel. Rien ici ne dépend d'iRacing : le module tourne sous Windows comme sous Linux.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import tomllib
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path

from .formats import REPLACE_FOR_S, file_exists, read_file, retry_while_locked, write_bytes_atomic
from .version import BUILD_FILE

REPO_DIR = Path(__file__).resolve().parent.parent
# Appli installée (docs/installation.md) : le dossier du code n'est pas un dépôt, il n'y a ni ancien
# config.toml ni dossier frère iRacingRetro à y chercher. Elle se reconnaît au build.json posé à
# côté du paquet à sa construction (ou à un exécutable figé, par prudence).
INSTALLED = BUILD_FILE.is_file() or bool(getattr(sys, "frozen", False))
# ffmpeg livré avec l'appli installée, dans le dossier frère du code (resources/ffmpeg).
BUNDLED_FFMPEG = REPO_DIR.parent / "ffmpeg" / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")


def main_checkout(code_dir: Path) -> Path:
    """Le dépôt principal quand ``code_dir`` est un worktree git (son ``.git`` est alors un fichier
    « gitdir: <dépôt>/.git/worktrees/<nom> ») ; sinon ``code_dir`` lui-même. Un worktree n'a pas le
    config.toml du dépôt (ignoré par git) : c'est celui du dépôt principal qu'il faut reprendre."""
    try:
        texte = (code_dir / ".git").read_text(encoding="utf-8").strip()
    except OSError:
        return code_dir
    if texte.startswith("gitdir:"):
        gitdir = Path(texte.removeprefix("gitdir:").strip())
        gitdir = gitdir if gitdir.is_absolute() else code_dir / gitdir
        if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
            return gitdir.parent.parent.parent
    return code_dir


# Ancien emplacement, relu une fois (migration) : à la racine du dépôt, ou du dépôt principal.
LEGACY_FILE = next((d / "config.toml" for d in (REPO_DIR, main_checkout(REPO_DIR)) if (d / "config.toml").is_file()),
                   REPO_DIR / "config.toml")
TEMPLATE_FILE = REPO_DIR / "config.exemple.toml"  # modèle commenté du fichier créé
SETTINGS_DIR_NAME = "iRacingRetro"

# Variables d'environnement reconnues : (section, clé). Elles priment sur le fichier.
VARIABLES = {
    "IRETRO_DIR": ("dossiers", "sorties"),
    "IRETRO_IRACING_DIR": ("dossiers", "iracing"),
    "IRETRO_REPLAY_DIR": ("dossiers", "replays"),
    "IRETRO_TELEMETRIE": ("dossiers", "telemetrie"),
    "IRETRO_FFMPEG": ("outils", "ffmpeg"),
    "IRETRO_POLICE": ("outils", "police"),
    "IRETRO_SORTIE_SON": ("capture", "sortie_son"),
    "IRETRO_SIM_DIR": ("outils", "simulateur"),
}


class ErreurConfig(ValueError):
    """Fichier de configuration illisible ou réglage invalide."""


# ---------- schéma : chaque réglage, son type et sa valeur par défaut ----------
# None = « détecté sur la machine » (voir resoudre()).

@dataclass(frozen=True)
class Dossiers:
    sorties: Path | None = None          # défaut : iRacingRetro/, à côté du dossier du code
                                         # (appli installée : <Documents>/iRacingRetro)
    iracing: Path | None = None          # défaut : <Documents>/iRacing (dossier Documents réel sous Windows)
    replays: Path | None = None          # défaut : <iracing>/replay
    videos_iracing: Path | None = None   # défaut : <iracing>/videos (où la capture native dépose ses fichiers)
    appli_iracing: Path | None = None    # défaut : %APPDATA%/iracing-electron (réglages de l'appli iRacing)
    telemetrie: Path | None = None       # défaut : <iracing>/telemetry (où iRacing écrit les .ibt)


@dataclass(frozen=True)
class Outils:
    ffmpeg: str | None = None            # défaut : celui de l'appli installée, sinon ffmpeg du PATH
                                         # (ffprobe est cherché à côté)
    police: Path | None = None           # défaut : Arial/Segoe sous Windows, DejaVu/Liberation sous Linux
    iracing_ui: Path | None = None       # défaut : d'après le lien iracing:// enregistré par iRacing
    simulateur: Path | None = None       # dossier d'installation du simulateur ; défaut : cherché dans Program Files


@dataclass(frozen=True)
class Capture:
    images_par_s: int = 60               # capture native : 60 ou 30 (60 choisi par Quentin le 19/12)
    camera_course: str = "Chase"         # caméra de la course entière
    sortie_son: str | None = None        # morceau du nom de la sortie virtuelle ; défaut : VB-CABLE
    marge_apres_damier_s: float = 5.0    # course entière : arrêt ce nombre de secondes après ma ligne d'arrivée


@dataclass(frozen=True)
class Lot:
    max_essais: int = 3                  # une course ratée est retentée au plus ce nombre de soirs
    duree_max_course_h: float = 4.0      # au-delà, la course est arrêtée et retentée un autre soir
    attente_sim_max_h: float = 2.0       # simulateur ouvert au lancement : attente maximale
    espace_min_go: float = 30.0          # en dessous, plus aucune capture n'est lancée
    silence_max_min: float = 20.0        # étape sans signe de vie (journal, fichiers) : arrêtée net


@dataclass(frozen=True)
class Appli:
    port: int = 8765                     # port du serveur local de l'appli (python -m iretro.server)
    avance_video_s: float = 5.0          # La semaine : la vidéo démarre ce temps avant l'événement cliqué


@dataclass(frozen=True)
class Distance:
    adresse: str | None = None           # la page web privée (docs/acces-distance.md) ; vide : rien ne part
    jeton: str | None = None             # le jeton de ce PC, donné par le VPS


@dataclass(frozen=True)
class Reveil:
    """Allumage du PC à distance (docs/allumage-a-distance.md) ; sans adresse ni jeton, rien ne tourne."""
    adresse: str | None = None           # https:// du VPS
    jeton: str | None = None             # jeton de ce PC, donné par le VPS (secret)
    extinction: bool = False             # éteindre le PC réveillé à distance quand plus personne ne regarde
    delai_extinction_min: float = 15.0   # après ce temps sans personne


@dataclass(frozen=True)
class Config:
    dossiers: Dossiers = field(default_factory=Dossiers)
    outils: Outils = field(default_factory=Outils)
    capture: Capture = field(default_factory=Capture)
    lot: Lot = field(default_factory=Lot)
    appli: Appli = field(default_factory=Appli)
    distance: Distance = field(default_factory=Distance)
    reveil: Reveil = field(default_factory=Reveil)
    fichier: Path | None = None          # fichier lu (None : aucun, valeurs par défaut)
    origines: dict = field(default_factory=dict, compare=False)  # "section.clé" -> "fichier" | "IRETRO_..." | "défaut"

    # Raccourcis vers les chemins les plus utilisés.
    @property
    def sorties(self) -> Path:
        return self.dossiers.sorties

    @property
    def videos_iracing(self) -> Path:
        return self.dossiers.videos_iracing


SECTIONS = {"dossiers": Dossiers, "outils": Outils, "capture": Capture, "lot": Lot, "appli": Appli, "reveil": Reveil,
            "distance": Distance}
# Réglages retirés : encore acceptés, sans effet, dans le config.toml d'un utilisateur.
RETIRED = {("capture", "prise_unique"),   # 22/12 : une seule façon de filmer
           ("capture", "son")}            # 25/12 : jamais dans les enceintes
SECRETS = {("reveil", "jeton"), ("distance", "jeton")}   # jamais affichés
VALEURS_CAPTURE = {"images_par_s": (30, 60)}


# ---------- détection sur la machine ----------

def dossier_documents() -> Path:
    """Dossier Documents de l'utilisateur. Sous Windows, le vrai (il peut être déplacé, par
    exemple dans OneDrive) ; ailleurs ``~/Documents``."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

            # FOLDERID_Documents = {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            guid = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            ptr = ctypes.c_wchar_p()
            shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ptr)) == 0:
                chemin = ptr.value
                ole32.CoTaskMemFree(ptr)
                if chemin:
                    return Path(chemin)
        except (OSError, AttributeError):
            pass
    return Path.home() / "Documents"


def default_outputs_dir() -> Path:
    """Dossier des sorties sans réglage : iRacingRetro/ à côté du dossier du code (le rangement
    du PC de Quentin), ou dans Documents pour une appli installée."""
    return (dossier_documents() if INSTALLED else REPO_DIR.parent) / "iRacingRetro"


def bundled_ffmpeg() -> str | None:
    """Le ffmpeg livré avec l'appli installée, s'il est là (avec l'encodeur de la carte NVIDIA)."""
    return str(BUNDLED_FFMPEG) if INSTALLED and BUNDLED_FFMPEG.is_file() else None


def settings_dir(env: dict | None = None) -> Path:
    """Dossier des réglages de l'utilisateur, hors du dossier du code : ``%APPDATA%\\iRacingRetro``
    sous Windows, ``$XDG_CONFIG_HOME/iRacingRetro`` (``~/.config``) ailleurs."""
    env = os.environ if env is None else env
    if env.get("IRETRO_CONFIG_DIR"):
        return Path(env["IRETRO_CONFIG_DIR"])
    if sys.platform == "win32":
        base = Path(env.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / SETTINGS_DIR_NAME


def is_redirected(fichier: Path, base: Path) -> bool:
    """Vrai si ``fichier``, qui vient d'être écrit sous le dossier existant ``base``, se trouve en
    réalité ailleurs. C'est le cas d'un processus lancé depuis une appli empaquetée MSIX (l'appli
    Claude, vu sur le PC de Quentin le 20/12) : Windows écrit tout nouveau fichier d'AppData dans une
    copie privée à l'appli, invisible du reste du PC, sans que le processus ait l'identité du paquet.
    Un fichier qui existe déjà, lui, est lu et modifié à sa vraie place."""
    attendu = Path(os.path.realpath(base)) / fichier.relative_to(base)
    return os.path.normcase(os.path.realpath(fichier)) != os.path.normcase(str(attendu))


def user_file(env: dict | None = None) -> Path:
    """Le fichier de réglages de l'utilisateur (il peut ne pas exister encore)."""
    return settings_dir(env) / "config.toml"


def _chemin(valeur, base: Path) -> Path:
    p = Path(os.path.expandvars(str(valeur))).expanduser()
    return Path(os.path.normpath(p if p.is_absolute() else (base / p)))   # « .. » résolus


# ---------- lecture ----------

def _verifier_type(section: str, cle: str, valeur, defaut_type: str):
    nom = f"[{section}] {cle}"
    if "Path" in defaut_type or defaut_type.startswith("str"):
        if not isinstance(valeur, str) or not valeur.strip():
            raise ErreurConfig(f"{nom} : un texte non vide est attendu, pas {valeur!r}")
        return valeur
    if defaut_type == "int":
        if isinstance(valeur, bool) or not isinstance(valeur, int):
            raise ErreurConfig(f"{nom} : un nombre entier est attendu, pas {valeur!r}")
        return valeur
    if defaut_type == "bool":
        if not isinstance(valeur, bool):
            raise ErreurConfig(f"{nom} : true ou false est attendu, pas {valeur!r}")
        return valeur
    if defaut_type == "float":
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or valeur < 0:
            raise ErreurConfig(f"{nom} : un nombre positif est attendu, pas {valeur!r}")
        return float(valeur)
    return valeur


def lire_fichier(chemin: Path) -> dict:
    """Contenu brut du fichier TOML, vérifié : sections et clés connues, types attendus."""
    return _lire_texte(read_file(chemin).decode("utf-8"), chemin)


def _lire_texte(texte: str, chemin: Path) -> dict:
    """Comme lire_fichier, pour un contenu déjà lu ou pas encore écrit dans `chemin`."""
    try:
        brut = tomllib.loads(texte)
    except tomllib.TOMLDecodeError as e:
        raise ErreurConfig(f"{chemin} : {e}. Astuce : sous Windows, écrire les chemins entre "
                           f"apostrophes ('C:\\dossier'), les guillemets interprètent les \\.") from e
    propre: dict[str, dict] = {}
    for section, contenu in brut.items():
        if section not in SECTIONS:
            raise ErreurConfig(f"{chemin} : section [{section}] inconnue (connues : {', '.join(SECTIONS)})")
        if not isinstance(contenu, dict):
            raise ErreurConfig(f"{chemin} : {section} doit être une section [{section}]")
        types = {f.name: str(f.type) for f in fields(SECTIONS[section])}
        for cle, valeur in contenu.items():
            if (section, cle) in RETIRED:
                continue
            if cle not in types:
                raise ErreurConfig(f"{chemin} : réglage [{section}] {cle} inconnu "
                                   f"(connus : {', '.join(types)})")
            propre.setdefault(section, {})[cle] = _verifier_type(section, cle, valeur, types[cle])
    for cle, permises in VALEURS_CAPTURE.items():
        v = propre.get("capture", {}).get(cle)
        if v is not None and v not in permises:
            raise ErreurConfig(f"{chemin} : [capture] {cle} = {v} (valeurs possibles : {permises})")
    return propre


def file_to_read(env: dict | None = None) -> tuple[Path | None, bool]:
    """Le fichier de réglages à lire, et s'il doit exister : celui de ``IRETRO_CONFIG`` (obligatoire),
    sinon celui de l'utilisateur, sinon l'ancien ``config.toml`` du dépôt (tant qu'il n'est pas repris)."""
    env = os.environ if env is None else env
    if env.get("IRETRO_CONFIG"):
        return Path(env["IRETRO_CONFIG"]), True
    fichier = user_file(env)
    if file_exists(fichier):         # sinon, les valeurs par défaut désigneraient un autre dossier de données
        return fichier, False
    if not INSTALLED and LEGACY_FILE.is_file():
        return LEGACY_FILE, False
    return None, False


def charger(chemin: Path | str | None = None, env: dict | None = None) -> Config:
    """Lit la configuration : fichier, puis variables d'environnement, puis détection.
    Ne crée rien : la reprise de l'ancien fichier se fait dans ``config()``."""
    env = os.environ if env is None else env
    if chemin is None:
        chemin, obligatoire = file_to_read(env)
    else:
        chemin, obligatoire = Path(chemin), True
    if chemin is not None and file_exists(chemin):
        brut, lu = lire_fichier(chemin), chemin.resolve()
    elif obligatoire:
        raise ErreurConfig(f"Fichier de configuration introuvable : {chemin}")
    else:
        brut, lu = {}, None
    base = lu.parent if lu else REPO_DIR

    origines = {f"{s}.{k}": "fichier" for s, d in brut.items() for k in d}
    for var, (s, k) in VARIABLES.items():
        if env.get(var):
            # Un chemin relatif donné par variable part du dossier courant, pas du dossier du fichier.
            brut.setdefault(s, {})[k] = str(_chemin(env[var], Path.cwd())) if _is_path(s, k, env[var]) else env[var]
            origines[f"{s}.{k}"] = var
    return resoudre(brut, base, lu, origines)


def _is_path(section: str, cle: str, valeur: str) -> bool:
    """Le réglage est-il un chemin ? ffmpeg l'est seulement s'il contient un séparateur (sinon
    c'est un nom cherché dans le PATH)."""
    if cle == "ffmpeg":
        return os.sep in valeur or "/" in valeur
    return "Path" in next(str(f.type) for f in fields(SECTIONS[section]) if f.name == cle)


# ---------- premier lancement : création du fichier de l'utilisateur ----------

def toml_value(valeur) -> str:
    """Une valeur écrite en TOML. Un texte va entre apostrophes (les \\ de Windows restent tels
    quels), ou entre guillemets échappés s'il contient une apostrophe."""
    if isinstance(valeur, bool):
        return "true" if valeur else "false"
    if isinstance(valeur, (int, float)):
        return repr(valeur)
    texte = str(valeur)
    if "'" not in texte and not any(c in texte for c in "\n\r\t"):
        return f"'{texte}'"
    return json.dumps(texte, ensure_ascii=False)   # échappements JSON = échappements TOML


def fill_template(template: str, valeurs: dict[str, dict]) -> str:
    """Le modèle commenté, où chaque réglage de ``valeurs`` remplace sa ligne commentée
    ``# clé = ...`` dans sa section. Un réglage absent du modèle va en tête de sa section
    (ou dans une section ajoutée à la fin)."""
    lignes, section, places = [], None, set()
    for ligne in template.splitlines():
        if m := re.match(r"^\[([a-z_]+)\]\s*$", ligne):
            section = m.group(1)
        elif (m := re.match(r"^# ([a-z_]+) = ", ligne)) and m.group(1) in valeurs.get(section, {}):
            lignes.append(f"{m.group(1)} = {toml_value(valeurs[section][m.group(1)])}")
            places.add((section, m.group(1)))
            continue
        lignes.append(ligne)
    for section, d in valeurs.items():
        reste = [f"{k} = {toml_value(v)}" for k, v in d.items() if (section, k) not in places]
        if not reste:
            continue
        entete = f"[{section}]"
        if entete in lignes:
            i = lignes.index(entete) + 1
            lignes[i:i] = reste
        else:
            lignes += ["", entete, *reste]
    return "\n".join(lignes).strip("\n") + "\n"


def initial_settings(legacy: Path | None, template: Path | None) -> str:
    """Contenu du fichier de l'utilisateur au premier lancement : les réglages de l'ancien fichier
    (chemins relatifs rendus absolus, puisque le fichier change de dossier) et le dossier des
    sorties actuel s'il existe, pour que les courses déjà produites restent où elles sont."""
    valeurs: dict[str, dict] = {}
    if legacy is not None and legacy.is_file():
        base = legacy.resolve().parent
        for section, d in lire_fichier(legacy).items():
            for cle, v in d.items():
                valeurs.setdefault(section, {})[cle] = str(_chemin(v, base)) if _is_path(section, cle, v) else v
    sorties = default_outputs_dir()
    if not INSTALLED and "sorties" not in valeurs.get("dossiers", {}) and sorties.is_dir():
        valeurs.setdefault("dossiers", {})["sorties"] = str(sorties)

    entete = [f"# Créé le {date.today():%d/%m/%Y}"
              + (f" à partir de l'ancien fichier {legacy}, qui n'est plus lu." if legacy and legacy.is_file()
                 else ".")]
    modele = template.read_text(encoding="utf-8") if template and template.is_file() else ""
    return "\n".join(entete) + "\n" + fill_template(modele, valeurs)


_tried: set[Path] = set()
_skipped: dict[Path, str] = {}   # fichier pas créé -> pourquoi (montré par python -m iretro.config)


def ensure_user_file(env: dict | None = None, legacy: Path | None = None,
                     template: Path | None = None) -> Path | None:
    """Premier lancement : crée le fichier de réglages de l'utilisateur, en reprenant l'ancien
    ``config.toml`` du dépôt (``legacy``, par défaut ``LEGACY_FILE``) sur le modèle commenté
    (``template``, par défaut ``TEMPLATE_FILE``). Rend le fichier créé ; None s'il existait déjà, si
    ``IRETRO_CONFIG`` désigne un autre fichier, ou si la création échoue (message sur la sortie
    d'erreur ; l'ancien fichier reste lu, rien ne casse)."""
    env = os.environ if env is None else env
    if env.get("IRETRO_CONFIG"):
        return None
    cible = user_file(env)
    if cible in _tried or file_exists(cible):
        return None
    _tried.add(cible)
    legacy = None if INSTALLED else (legacy or LEGACY_FILE)
    template = template or TEMPLATE_FILE
    tmp = cible.with_name(f"{cible.name}.{os.getpid()}.tmp")
    try:
        base = next(d for d in cible.parents if d.exists())   # dossier existant le plus proche
        texte = initial_settings(legacy, template)
        cible.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(texte, encoding="utf-8")
        if is_redirected(tmp, base):
            # Copie privée d'une appli empaquetée : on la retire, l'ancien fichier reste lu, et le
            # premier lancement normal (terminal, tâche de nuit, appli installée) créera le vrai.
            tmp.unlink()
            for d in cible.relative_to(base).parents:
                if d != Path("."):
                    try:
                        (base / d).rmdir()
                    except OSError:
                        break
            _skipped[cible] = "écriture redirigée vers la copie privée d'une appli empaquetée"
            return None
        lire_fichier(tmp)   # relu avant d'être mis en place : jamais de fichier illisible

        def mettre_en_place() -> bool:
            if file_exists(cible):   # un autre processus l'a créé entre-temps : on garde le sien
                return False
            os.replace(tmp, cible)
            return True

        if not retry_while_locked(mettre_en_place, REPLACE_FOR_S):
            tmp.unlink()
            return None
    except Exception as e:   # noqa: BLE001 : quoi qu'il arrive, ne jamais empêcher l'outil de démarrer
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"Réglages : {cible} n'a pas pu être créé ({e}).", file=sys.stderr)
        _skipped[cible] = "création impossible"
        return None
    return cible


# ---------- changer un réglage (page Réglages de l'appli) ----------
_write_lock = threading.Lock()


def set_in_text(texte: str, section: str, cle: str, valeur) -> str:
    """Le fichier de réglages où ``[section] cle`` vaut ``valeur`` ; ``None`` : retour à la valeur par
    défaut (la ligne est remise en commentaire). Tout le reste, commentaires compris, est gardé."""
    lignes = texte.splitlines()
    debut = next((i for i, x in enumerate(lignes) if re.match(rf"^\s*\[\s*{section}\s*\]\s*(#.*)?$", x)), None)
    if debut is None:
        if valeur is None:
            return texte
        return "\n".join([*lignes, "", f"[{section}]", f"{cle} = {toml_value(valeur)}"]) + "\n"
    fin = next((i for i in range(debut + 1, len(lignes)) if re.match(r"^\s*\[", lignes[i])), len(lignes))
    active = next((i for i in range(debut + 1, fin) if re.match(rf"^\s*{cle}\s*=", lignes[i])), None)
    if valeur is None:
        if active is not None:
            lignes[active] = f"# {lignes[active].strip()}"
    else:
        ligne = f"{cle} = {toml_value(valeur)}"
        modele = next((i for i in range(debut + 1, fin) if re.match(rf"^#\s*{cle} = ", lignes[i])), None)
        if active is not None:
            lignes[active] = ligne
        elif modele is not None:
            lignes[modele] = ligne
        else:
            lignes.insert(debut + 1, ligne)
    return "\n".join(lignes) + "\n"


def write_setting(section: str, cle: str, valeur) -> Config:
    """Écrit un réglage dans le fichier de l'utilisateur et rend la configuration à jour. Le nouveau
    contenu est relu et vérifié avant de remplacer l'ancien, d'un coup : le fichier reste toujours lisible.
    ErreurConfig si la valeur est refusée ou si l'écriture est impossible."""
    with _write_lock:
        fichier = config().fichier
        if fichier is None or fichier == LEGACY_FILE.resolve():
            raise ErreurConfig(f"Le fichier de réglages {user_file()} n'a pas pu être créé.")
        try:
            texte = read_file(fichier).decode("utf-8").replace("\r\n", "\n")
        except OSError as e:
            raise ErreurConfig(f"Réglage pas enregistré : {e}") from e
        avant = _lire_texte(texte, fichier)
        attendu = {s: dict(d) for s, d in avant.items()}
        if valeur is None:
            attendu.get(section, {}).pop(cle, None)
        else:
            attendu.setdefault(section, {})[cle] = str(valeur) if isinstance(valeur, Path) else valeur
        nouveau = set_in_text(texte, section, cle, valeur)
        if {s: d for s, d in _lire_texte(nouveau, fichier).items() if d} != {s: d for s, d in attendu.items() if d}:
            raise ErreurConfig(f"[{section}] {cle} : ce fichier de réglages ne se modifie qu'à la main ({fichier}).")
        try:
            write_bytes_atomic(fichier, nouveau.replace("\n", os.linesep).encode("utf-8"))
        except OSError as e:
            raise ErreurConfig(f"Réglage pas enregistré : {e}") from e
        _cache.clear()
        return config()


def resoudre(brut: dict, base: Path, fichier: Path | None = None, origines: dict | None = None) -> Config:
    """Complète les valeurs absentes par la détection et rend les chemins absolus."""
    origines = dict(origines or {})
    d, o = brut.get("dossiers", {}), brut.get("outils", {})

    def chemin(section: dict, cle: str, defaut: Path) -> Path:
        return _chemin(section[cle], base) if section.get(cle) else defaut

    iracing = chemin(d, "iracing", dossier_documents() / "iRacing")
    dossiers = Dossiers(
        sorties=chemin(d, "sorties", default_outputs_dir()),
        iracing=iracing,
        replays=chemin(d, "replays", iracing / "replay"),
        videos_iracing=chemin(d, "videos_iracing", iracing / "videos"),
        appli_iracing=chemin(d, "appli_iracing",
                             Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "iracing-electron"),
        telemetrie=chemin(d, "telemetrie", iracing / "telemetry"),
    )
    ff = o.get("ffmpeg")
    if ff and (os.sep in ff or "/" in ff):
        ff = str(_chemin(ff, base))
    outils = Outils(
        ffmpeg=ff or bundled_ffmpeg() or shutil.which("ffmpeg"),
        police=_chemin(o["police"], base) if o.get("police") else None,
        iracing_ui=_chemin(o["iracing_ui"], base) if o.get("iracing_ui") else None,
        simulateur=_chemin(o["simulateur"], base) if o.get("simulateur") else None,
    )
    for s, classe in SECTIONS.items():
        for f in fields(classe):
            origines.setdefault(f"{s}.{f.name}", "défaut")
    return Config(dossiers=dossiers, outils=outils,
                  capture=Capture(**brut.get("capture", {})), lot=Lot(**brut.get("lot", {})),
                  appli=Appli(**brut.get("appli", {})), reveil=Reveil(**brut.get("reveil", {})),
                  distance=Distance(**brut.get("distance", {})),
                  fichier=fichier, origines=origines)


# ---------- accès partagé ----------
_cache: dict = {}


def config() -> Config:
    """La configuration courante, après la création du fichier de l'utilisateur au premier
    lancement. Relue si le fichier ou une variable ``IRETRO_*`` a changé (un test peut donc
    changer une variable d'environnement sans rien d'autre)."""
    ensure_user_file()
    chemin, _ = file_to_read()
    try:
        mtime = chemin.stat().st_mtime_ns if chemin else None
    except OSError:
        mtime = None
    cle = (str(chemin), mtime, tuple(os.environ.get(v) for v in ("IRETRO_CONFIG", "IRETRO_CONFIG_DIR", *VARIABLES)))
    if cle not in _cache:
        _cache.clear()
        _cache[cle] = charger()
    return _cache[cle]


# ---------- affichage ----------

def decrire(c: Config) -> str:
    if c.fichier:
        lignes = [f"Fichier : {c.fichier}"]
    else:
        lignes = [f"Fichier : aucun ({user_file()} absent, valeurs par défaut)"]
    if not INSTALLED and LEGACY_FILE.is_file() and c.fichier != LEGACY_FILE.resolve():
        lignes.append(f"Ancien fichier, plus lu (ses réglages sont repris à la création du fichier ci-dessus ; "
                      f"le supprimer une fois vérifié) : {LEGACY_FILE}")
    elif c.fichier == LEGACY_FILE.resolve():
        raison = _skipped.get(user_file(), "création impossible")
        lignes.append(f"Ancien fichier lu, car {user_file()} n'est pas encore créé ({raison}).")
    for s in SECTIONS:
        lignes.append(f"\n[{s}]")
        for f in fields(SECTIONS[s]):
            v = getattr(getattr(c, s), f.name)
            vide = "(aucun)" if s in ("distance", "reveil") else "(détection automatique)"
            montre = vide if v is None else "(réglé)" if (s, f.name) in SECRETS else str(v)
            lignes.append(f"  {f.name:<20} {montre}"
                          f"   <- {c.origines.get(f'{s}.{f.name}', 'défaut')}")
    return "\n".join(lignes)


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="Affiche la configuration effective de l'outil.")
    p.add_argument("--fichier", help="lire ce fichier plutôt que les réglages de l'utilisateur")
    a = p.parse_args(argv)
    try:
        if not a.fichier:
            ensure_user_file()
        c = charger(a.fichier)
    except ErreurConfig as e:
        print(f"Erreur de configuration : {e}", file=sys.stderr)
        return 2
    print(decrire(c))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
