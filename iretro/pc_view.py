"""Ce qu'il faut sur le PC pour analyser une course, et ce qui manque : iRacing, l'écran virtuel, la sortie audio
virtuelle (VB-CABLE), la carte NVIDIA, l'enregistrement de la télémétrie.

Servi par le serveur local (`GET /api/pc-check`) à la page Réglages, et à la fenêtre de l'appli qui ouvre cette page
quand il manque quelque chose de nouveau (premier lancement, mise à jour de Windows ou d'iRacing). Rien n'est lancé
ni mesuré : seulement des lectures, sans effet sur le jeu. Aucun texte ici : l'appli écrit les libellés.
Schéma : docs/schemas/pc-view.schema.json ; adresses : docs/api.md.
"""
from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

from . import batch_state
from .config import Config, config
from .formats import write_bytes_atomic
from .ini_iracing import lire_section, modifier_ini
from .settings_view import SettingError, found

FORMAT = "iretro.pc-view"
VERSION = "1.0"
APP_INI = "app.ini"
TELEMETRY_KEY = "irsdkEnableDisk"     # app.ini : 1, iRacing écrit un .ibt à chaque passage en piste


def has_iracing(cfg: Config) -> bool:
    """Le simulateur et l'appli iRacing, qui ouvre les replays."""
    simulator, app = found("simulator", cfg), found("app", cfg)
    return bool(simulator and simulator.is_dir() and app and app.is_file())


def has_screen(cfg: Config) -> bool:
    """Le pilote de l'écran virtuel ; son écran, lui, n'existe que pendant le filmage."""
    from .ecran_capture import lister_virtuels
    return bool(lister_virtuels())


def _sound(cfg: Config) -> tuple[bool, bool]:
    """(une sortie virtuelle est installée, l'analyse peut s'en servir)."""
    from .son_capture import choisir_sortie, lister_sorties
    outputs, default = lister_sorties()
    wanted = cfg.capture.sortie_son
    return choisir_sortie(outputs, None, wanted) is not None, choisir_sortie(outputs, default, wanted) is not None


def has_sound(cfg: Config) -> bool:
    """Une sortie audio virtuelle installée, ou le choix de garder le son dans les enceintes."""
    return cfg.capture.son != "virtuel" or _sound(cfg)[0]


def has_sound_free(cfg: Config) -> bool:
    """La sortie virtuelle n'est pas celle par défaut de Windows (l'analyse ne s'en servirait pas). Vrai si elle
    n'est pas installée : `sound` le dit déjà."""
    if cfg.capture.son != "virtuel":
        return True
    installed, usable = _sound(cfg)
    return usable or not installed


def has_graphics(cfg: Config) -> bool:
    """L'encodeur vidéo d'une carte NVIDIA, posé par son pilote. Présence seulement : un encodage d'essai
    ferait travailler la carte graphique à chaque ouverture de la page."""
    system = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32"
    return (system / "nvEncodeAPI64.dll").is_file()


def telemetry_section(text: str) -> tuple[str, bool] | None:
    """(section d'app.ini qui porte le réglage de la télémétrie, activé) ; None s'il n'y est pas."""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            value = lire_section(text, line[1:-1].strip()).get(TELEMETRY_KEY)
            if value is not None:
                return line[1:-1].strip(), value == "1"
    return None


def _read_ini(cfg: Config) -> str:
    return (cfg.dossiers.iracing / APP_INI).read_bytes().decode("utf-8", errors="surrogateescape")


def has_telemetry(cfg: Config) -> bool:
    try:
        setting = telemetry_section(_read_ini(cfg))
    except OSError:
        return False
    return setting is not None and setting[1]


# Dans l'ordre de la page.
CHECKS: dict[str, Callable[[Config], bool]] = {
    "iracing": has_iracing, "telemetry": has_telemetry, "screen": has_screen, "sound": has_sound,
    "sound_free": has_sound_free, "graphics": has_graphics}


def _state(check: Callable[[Config], bool], cfg: Config) -> bool | None:
    """Vrai, faux, ou None si Windows n'a pas répondu : une panne de la question n'est pas un manque."""
    try:
        return check(cfg)
    except Exception as e:  # noqa: BLE001 : COM, pilote… une vérification ne fait jamais échouer les autres
        print(f"Vérification du PC, {check.__name__} : {e!r}", file=sys.stderr)
        return None


def build(checks: dict[str, Callable[[Config], bool]] | None = None, supported: bool | None = None) -> dict:
    """La vue ; `items` vide hors de Windows, où rien ne s'analyse."""
    cfg = config()
    supported = sys.platform == "win32" if supported is None else supported
    items = [{"id": name, "ok": _state(check, cfg)} for name, check in (checks or CHECKS).items()] if supported else []
    return {"format": FORMAT, "version": VERSION, "items": items}


def enable_telemetry(root: Path, sim_open: Callable[[], bool]) -> None:
    """Active l'enregistrement de la télémétrie dans app.ini, une fois pour toutes. Refusé quand iRacing ou une
    analyse tourne : le simulateur réécrit ce fichier en se fermant, et l'analyse remet sa copie d'origine."""
    # Le verrou est tenu pendant l'écriture : une analyse qui démarrerait au milieu change ce même fichier.
    lock = batch_state.Lock(Path(root) / "lot")
    try:
        lock.__enter__()
    except SystemExit as e:
        raise SettingError("Une analyse est en cours : recommence une fois finie.") from e
    try:
        if sim_open():
            raise SettingError("iRacing est ouvert : ferme-le, puis recommence.")
        _write_telemetry(config())
    finally:
        lock.__exit__()


def _write_telemetry(cfg: Config) -> None:
    try:
        text = _read_ini(cfg)
        setting = telemetry_section(text)
        if setting is None:
            raise SettingError("iRacing n'a pas encore créé ce réglage : ouvre une session, ferme-la, puis recommence.")
        if not setting[1]:
            changed = modifier_ini(text, setting[0], {TELEMETRY_KEY: "1"})
            write_bytes_atomic(cfg.dossiers.iracing / APP_INI, changed.encode("utf-8", errors="surrogateescape"))
    except OSError as e:
        raise SettingError("Le fichier de réglages d'iRacing (app.ini) ne s'ouvre pas.") from e


__all__ = ["FORMAT", "VERSION", "CHECKS", "build", "enable_telemetry", "telemetry_section"]
