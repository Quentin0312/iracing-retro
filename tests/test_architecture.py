"""Règles d'architecture (CLAUDE.md, « Règles de conception ») vérifiées sur le code, pour que le
découplage des briques ne régresse pas sans qu'on le voie.

- Aucune brique n'importe une fonction privée (`_nom`) d'un autre module : la rendre publique ou la
  déplacer au bon endroit.
- La capture ne charge ni la détection des moments forts (`highlights`) ni celle des événements
  (`events`) : elle ne filme que ce qu'on lui donne.
- Le serveur local et ses vues ne connaissent le lot de nuit que par son interface publique
  (`batch_state`), jamais par `lot`.

Les règles que la chaîne de capture enfreint encore sont marquées attendues (xfail strict) jusqu'à
sa correction (correction B du diagnostic de découplage, un seul chantier à la fois sur la capture) :
quand elle est faite, le test passe et pytest le signale, il faut alors retirer la marque.
Analyse statique (ast) : aucun module n'est importé, rien ne dépend de Windows.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "iretro"

# Modules qui filment (pilotent la capture d'iRacing et le son).
CAPTURE = {"iretro.capture_clips", "iretro.course_entiere", "iretro.scan_replay", "iretro.synchro",
           "iretro.enregistreur_son", "iretro.son_capture"}
# Le serveur local de l'appli et les vues qu'il calcule.
SERVER = {"iretro.server", "iretro.race_view", "iretro.week_view", "iretro.analyses_view", "iretro.analyses_actions"}
DETECTION = ("iretro.highlights", "iretro.events")


def _module_name(path: Path, package_dir: Path) -> str:
    parts = list(path.relative_to(package_dir.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _resolve(current: str, is_package: bool, level: int, module: str | None) -> str | None:
    if level == 0:
        return module
    base = current.split(".")
    if not is_package:
        base = base[:-1]
    if level > 1:
        base = base[:len(base) - (level - 1)]
    return ".".join(base + ([module] if module else []))


def _is_module(name: str, package_dir: Path) -> bool:
    path = package_dir.parent / Path(*name.split("."))
    return path.with_suffix(".py").exists() or (path / "__init__.py").exists()


def _private(name: str) -> bool:
    return name.startswith("_") and not name.startswith("__")


def scan(package_dir: Path = PACKAGE_DIR) -> tuple[list[tuple[str, str]], list[tuple[str, str, str]]]:
    """(imports, accès privés) de tout le paquet :
    imports = (module, ce qu'il importe d'iretro), privés = (module, module visé, nom privé)."""
    imports, privates = [], []
    for path in sorted(package_dir.rglob("*.py")):
        me = _module_name(path, package_dir)
        is_package = path.name == "__init__.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules: dict[str, str] = {}      # nom local → module d'iretro importé sous ce nom
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                source = _resolve(me, is_package, node.level, node.module)
                if not source or not source.startswith("iretro"):
                    continue
                for alias in node.names:
                    target = f"{source}.{alias.name}"
                    if _is_module(target, package_dir):
                        imports.append((me, target))
                        modules[alias.asname or alias.name] = target
                    else:
                        imports.append((me, source))
                        if _private(alias.name) and source != me:
                            privates.append((me, source, alias.name))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("iretro"):
                        imports.append((me, alias.name))
                        if alias.asname:
                            modules[alias.asname] = alias.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and _private(node.attr):
                target = modules.get(node.value.id)
                if target and target != me:
                    privates.append((me, target, node.attr))
    return imports, privates


IMPORTS, PRIVATES = scan()


def _within(name: str, group) -> bool:
    return any(name == g or name.startswith(g + ".") for g in group)


def test_le_scan_voit_le_code():
    assert len({m for m, _ in IMPORTS}) > 40 and ("iretro.server", "iretro.analyses_actions") in IMPORTS


def test_pas_d_import_prive_hors_capture():
    found = sorted({p for p in PRIVATES if p[0] not in CAPTURE})
    assert found == [], "fonctions privées importées d'un autre module (les rendre publiques) : " + repr(found)


@pytest.mark.xfail(strict=True, reason="correction B : la capture partage encore _files, _group_nums, _wait_new_file, _lire_wav")
def test_pas_d_import_prive_dans_la_capture():
    found = sorted({p for p in PRIVATES if p[0] in CAPTURE})
    assert found == [], repr(found)


@pytest.mark.xfail(strict=True, reason="correction B : la capture lit encore highlights.is_forbidden (futur cameras.py)")
def test_la_capture_ne_charge_pas_la_detection():
    found = sorted({(m, t) for m, t in IMPORTS if m in CAPTURE and _within(t, DETECTION)})
    assert found == [], repr(found)


def test_le_serveur_ne_connait_le_lot_que_par_son_interface_publique():
    found = sorted({(m, t) for m, t in IMPORTS if m in SERVER and _within(t, ("iretro.lot",))})
    assert found == [], "le serveur passe par iretro.batch_state, jamais par iretro.lot : " + repr(found)


def test_le_detecteur_voit_les_violations(tmp_path):
    """Contrôle du contrôle, sur un faux paquet : import et accès d'attribut privés, imports relatifs."""
    pkg = tmp_path / "iretro"
    (pkg / "sous").mkdir(parents=True)
    for f in ("__init__.py", "a.py", "b.py", "lot.py", "sous/__init__.py"):
        (pkg / f).write_text("", encoding="utf-8")
    (pkg / "a.py").write_text("def _cache():\n    pass\n", encoding="utf-8")
    (pkg / "b.py").write_text("from .a import _cache\nfrom . import a\nx = a._cache\n", encoding="utf-8")
    (pkg / "sous" / "c.py").write_text("from ..lot import selection\nfrom .. import lot\n", encoding="utf-8")
    imports, privates = scan(pkg)
    assert sorted(set(privates)) == [("iretro.b", "iretro.a", "_cache")]
    assert ("iretro.sous.c", "iretro.lot") in imports
