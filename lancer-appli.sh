#!/usr/bin/env sh
# Lance l'appli (serveur + interface) en arrière-plan et ouvre le navigateur.
# Option : --arreter pour tout fermer.
cd "$(dirname "$0")" || exit 1
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
command -v "$PY" >/dev/null 2>&1 || { echo "Python est introuvable : installer Python 3.11 ou plus récent." >&2; exit 1; }
exec "$PY" -m iretro.lancer "$@"
