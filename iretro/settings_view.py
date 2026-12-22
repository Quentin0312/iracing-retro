"""Page « Réglages » de l'appli : ce qu'elle montre (`GET /api/settings`) et l'enregistrement d'un réglage.

Les réglages vivent dans config.toml (`iretro.config`) ; cette page n'en montre que ceux de
l'utilisateur (choix de Quentin du 21/12) : ni seuil de détection, ni caméra, ni choix technique.
Un réglage changé s'applique tout de suite, un seul à la fois. Schéma :
docs/schemas/settings-view.schema.json ; adresses : docs/api.md.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from . import batch_state
from .config import RESOLUTIONS, Config, ErreurConfig, config, write_setting

FORMAT = "iretro.settings-view"
VERSION = "1.1"


class SettingError(Exception):
    """Un réglage refusé ; le message se montre tel quel."""


@dataclass(frozen=True)
class PathSetting:
    section: str
    key: str
    kind: str          # "folder" | "file"


@dataclass(frozen=True)
class ValueSetting:
    section: str
    key: str
    low: float = 0
    high: float = 0
    integer: bool = False
    choices: dict | None = None      # valeur de l'appli -> valeur du fichier
    anytime: bool = False            # peut changer pendant une analyse (ne la concerne pas)


# Le dossier des données est à part : le changer déplace tout (iretro.data_move).
DATA_FOLDER = ("dossiers", "sorties")
PATHS = {
    "iracing": PathSetting("dossiers", "iracing", "folder"),
    "replays": PathSetting("dossiers", "replays", "folder"),
    "videos": PathSetting("dossiers", "videos_iracing", "folder"),
    "telemetry": PathSetting("dossiers", "telemetrie", "folder"),
    "app_settings": PathSetting("dossiers", "appli_iracing", "folder"),
    "simulator": PathSetting("outils", "simulateur", "folder"),
    "app": PathSetting("outils", "iracing_ui", "file"),
    "ffmpeg": PathSetting("outils", "ffmpeg", "file"),
}
VALUES = {
    "frame_rate": ValueSetting("capture", "images_par_s", choices={60: 60, 30: 30}),
    "resolution": ValueSetting("capture", "resolution", choices={h: h for h in RESOLUTIONS}),
    "sound": ValueSetting("capture", "son", choices={"virtual": "virtuel", "speakers": "enceintes"}),
    "max_tries": ValueSetting("lot", "max_essais", 1, 20, integer=True),
    "max_race_hours": ValueSetting("lot", "duree_max_course_h", 0.5, 24),
    "max_wait_hours": ValueSetting("lot", "attente_sim_max_h", 0, 24),
    "min_free_gb": ValueSetting("lot", "espace_min_go", 5, 2000),
    "video_lead_s": ValueSetting("appli", "avance_video_s", 0, 60, anytime=True),
}


def _locked(cfg: Config, section: str, key: str) -> bool:
    """Imposé par une variable d'environnement (un essai) : l'écrire dans le fichier n'aurait aucun effet."""
    return cfg.origines.get(f"{section}.{key}", "").startswith("IRETRO_")


def data_locked(cfg: Config, root: Path) -> bool:
    """Le dossier servi n'est pas celui des réglages (option --dossier, variable) : il ne se déplace pas d'ici."""
    return _locked(cfg, *DATA_FOLDER) or cfg.sorties.resolve() != Path(root).resolve()


def _found(name: str, cfg: Config) -> Path | None:
    """L'emplacement utilisé : celui du réglage, sinon celui trouvé sur la machine."""
    spec = PATHS[name]
    value = getattr(getattr(cfg, spec.section), spec.key)
    if value is None and name == "app":
        from .launch_replay import find_iracing_ui
        value = find_iracing_ui()
    elif value is None and name == "simulator":
        from .compat import sim_dirs
        value = next((d for d in sim_dirs() if d.is_dir()), None)
    elif name == "ffmpeg" and value and not Path(value).is_absolute():
        value = shutil.which(value) or value
    return Path(value) if value else None


def _value(name: str, cfg: Config):
    spec = VALUES[name]
    value = getattr(getattr(cfg, spec.section), spec.key)
    if spec.choices:
        return next((shown for shown, stored in spec.choices.items() if stored == value), value)
    return value


def build(root: Path, move: dict | None = None, move_error: str | None = None) -> dict:
    """La vue de la page. `move` : le déplacement en cours (iretro.data_move.Mover.state)."""
    cfg = config()
    root = Path(root)
    paths = []
    for name, spec in PATHS.items():
        path = _found(name, cfg)
        paths.append({"id": name, "kind": spec.kind, "path": str(path) if path else None,
                      "exists": bool(path) and (path.is_dir() if spec.kind == "folder" else path.is_file()),
                      "custom": cfg.origines.get(f"{spec.section}.{spec.key}") == "fichier",
                      "locked": _locked(cfg, spec.section, spec.key)})
    return {"format": FORMAT, "version": VERSION,
            "analysis_running": move is None and batch_state.read_lock(root / "lot") is not None,
            "data": {"path": str(root), "locked": data_locked(cfg, root)},
            "move": move, "move_error": move_error,
            "paths": paths, "values": {name: _value(name, cfg) for name in VALUES}}


def _checked_path(name: str, value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise SettingError("Chemin vide.")
    path = Path(value.strip().strip('"'))
    if not path.is_absolute():
        raise SettingError("Écris le chemin complet, par exemple D:\\iRacing\\replays.")
    if PATHS[name].kind == "folder":
        if not path.is_dir():
            raise SettingError(f"Ce dossier n'existe pas : {path}")
    elif not path.is_file():
        raise SettingError(f"Ce fichier n'existe pas : {path}")
    expected = {"app": "iracingui", "ffmpeg": "ffmpeg"}.get(name)
    if expected and path.stem.lower() != expected:
        raise SettingError(f"Ce n'est pas le bon programme : {path.name}")
    if name == "ffmpeg" and not path.with_name(path.name.replace(path.stem, "ffprobe")).is_file():
        raise SettingError("Il manque ffprobe dans le même dossier que ffmpeg.")
    return str(path)


def _checked_value(name: str, value):
    spec = VALUES[name]
    if spec.choices:
        if isinstance(value, bool) or not isinstance(value, (int, str)) or value not in spec.choices:
            raise SettingError("Valeur inconnue.")
        return spec.choices[value]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (spec.integer and value != int(value)):
        raise SettingError("Un nombre est attendu.")
    if not spec.low <= value <= spec.high:
        raise SettingError(f"Entre {spec.low} et {spec.high}.")
    return int(value) if spec.integer else float(value)


def save(root: Path, body: dict) -> None:
    """Enregistre un réglage : `{"id": ..., "value": ...}` ; pour un chemin, `null` revient à celui trouvé tout seul."""
    name, value = body.get("id"), body.get("value")
    if name in PATHS:
        spec, stored, anytime = PATHS[name], _checked_path(name, value), False
    elif name in VALUES:
        spec, stored, anytime = VALUES[name], _checked_value(name, value), VALUES[name].anytime
    else:
        raise SettingError("Réglage inconnu.")
    if not anytime and batch_state.read_lock(Path(root) / "lot") is not None:
        raise SettingError("Une analyse est en cours : ce réglage se change une fois finie.")
    if _locked(config(), spec.section, spec.key):
        raise SettingError("Ce réglage est bloqué sur ce PC (variable d'environnement).")
    try:
        write_setting(spec.section, spec.key, stored)
    except ErreurConfig as e:
        raise SettingError(str(e)) from e


__all__ = ["FORMAT", "VERSION", "PATHS", "VALUES", "SettingError", "build", "save", "data_locked"]
