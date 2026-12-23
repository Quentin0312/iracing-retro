"""Sorties redirigées : aucun module ne doit planter sur un caractère hors de l'encodage
de la console (« → » sous Windows en cp1252, nom de pilote non latin...)."""
import os
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def _lancer(code, encodage):
    env = {**os.environ, "PYTHONIOENCODING": encodage}
    return subprocess.run([sys.executable, "-c", code], cwd=RACINE, env=env, capture_output=True)


def test_sortie_redirigee_cp1252_ne_plante_pas():
    # Sans le correctif, ce print lève UnicodeEncodeError (c'est le plantage vu sous Windows)
    r = _lancer("import iretro; print('P5 → P4, Łukasz 日本'); import sys; print('≤', file=sys.stderr)", "cp1252")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert r.stdout.decode("utf-8").strip() == "P5 → P4, Łukasz 日本"
    assert r.stderr.decode("utf-8").strip() == "≤"


def test_sans_iretro_le_plantage_existe():
    # Témoin : confirme que le test ci-dessus reproduit bien le problème
    r = _lancer("print('P5 → P4')", "cp1252")
    assert r.returncode != 0 and b"UnicodeEncodeError" in r.stderr


def test_resume_de_la_detection_redirige(tmp_path):
    code = ("import sys; from iretro import simulate; from iretro.highlights.__main__ import main;"
            f"p = r'{tmp_path / 'c.jsonl.gz'}';"
            "h, rows = simulate.generate(simulate.demo_scenario()); simulate.write(p, h, rows);"
            "main([p])")
    r = _lancer(code, "cp1252")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert "→" in r.stdout.decode("utf-8")
