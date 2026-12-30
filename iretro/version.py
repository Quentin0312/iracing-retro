"""Version du code qui tourne : celle de l'appli installée, ou le commit du dépôt.

L'appli installée (voir docs/installation.md) porte, à côté du paquet `iretro`, un fichier
`build.json` écrit à sa construction : ``{"version": "0.1.234", "commit": "<sha complet>"}``.
Sa présence est aussi ce qui dit que le code tourne depuis une appli installée
(`config.INSTALLED`). Depuis le dépôt, il n'existe pas et la version est le commit de git.

Rien ici ne dépend de Windows ni d'iRacing.
"""
from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
BUILD_FILE = CODE_DIR / "build.json"


@lru_cache(maxsize=1)
def build_info() -> dict | None:
    """Le contenu de build.json, ou None hors d'une appli installée (ou fichier illisible)."""
    try:
        info = json.loads(BUILD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and isinstance(info.get("version"), str) else None


def app_version() -> str | None:
    """Le numéro de version de l'appli installée (« 0.1.234 »), None depuis le dépôt."""
    info = build_info()
    return info["version"] if info else None


def code_version() -> str | None:
    """Le commit du code, en court (7 caractères) : noté dans les fichiers produits pour savoir
    quel code les a faits. Celui de build.json dans l'appli installée, sinon celui de git."""
    info = build_info()
    if info:
        commit = info.get("commit")
        return str(commit)[:7] if commit else info["version"]
    try:
        r = subprocess.run(["git", "-C", str(CODE_DIR), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, errors="replace", timeout=5)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None
