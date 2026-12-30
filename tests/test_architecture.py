"""Règles d'architecture (CLAUDE.md, « Règles de conception ») vérifiées sur le code, pour que le
découplage des briques ne régresse pas sans qu'on le voie.

- Aucune brique n'importe une fonction privée (`_nom`) d'un autre module : la rendre publique ou la
  déplacer au bon endroit.
- La capture ne charge ni la détection des moments forts (`highlights`) ni celle des événements
  (`events`) : elle ne filme que ce qu'on lui donne (règle des caméras : `cameras`).
- Aucun module de la capture n'est pris dans un import circulaire (les fichiers vidéo d'iRacing
  se partagent par `iracing.videos`, les groupes de caméras par `common`).
- Le serveur local et ses vues ne connaissent le lot de nuit que par son interface publique
  (`batch_state`), jamais par `lot`.
- Le serveur de la page web, sur le VPS, ne charge rien d'autre du paquet que les formats et l'allumage du PC.
- L'allumage à distance (`remote_pc`) ne se lance que par sa propre tâche : rien d'autre ne le charge, et sa
  partie du VPS (`remote_pc.hub`) s'y copie seule, sans le reste d'iretro.
- Le texte d'un autre programme se lit avec `errors=` : un caractère d'une autre langue ou d'un autre réglage de
  Windows n'arrête rien (30/12 : la capture s'arrêtait sur une espace de `tasklist`).

Analyse statique (ast) : aucun module n'est importé, rien ne dépend de Windows.
"""
from __future__ import annotations

import ast
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent.parent / "iretro"

# Modules qui filment (pilotent la capture d'iRacing et le son).
CAPTURE = {"iretro.replay_session", "iretro.course_entiere", "iretro.scan_replay", "iretro.synchro",
           "iretro.enregistreur_son", "iretro.son_capture", "iretro.iracing.car_recorder", "iretro.seen_laps.filming"}
# Le serveur local de l'appli et les vues qu'il calcule.
SERVER = {"iretro.server", "iretro.race_view", "iretro.week_view", "iretro.analyses_view", "iretro.analyses_actions",
          "iretro.settings_view", "iretro.data_move", "iretro.moments_view", "iretro.background_view", "iretro.pc_view",
          "iretro.share"}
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


def test_pas_d_import_prive():
    found = sorted(set(PRIVATES))
    assert found == [], "fonctions privées importées d'un autre module (les rendre publiques) : " + repr(found)


def test_la_capture_ne_charge_pas_la_detection():
    found = sorted({(m, t) for m, t in IMPORTS if m in CAPTURE and _within(t, DETECTION)})
    assert found == [], repr(found)


# Ce qui tourne sur le VPS : aucun réglage du PC, aucune donnée de course, seulement les formats et l'allumage du PC.
VPS = {"iretro.remote.server", "iretro.remote.store", "iretro.remote.access", "iretro.remote.admin"}


def test_le_vps_ne_charge_que_les_formats():
    found = sorted({(m, t) for m, t in IMPORTS if m in VPS and not _within(t, VPS | {"iretro.formats", "iretro.remote_pc.hub"})} - {(m, t) for m in VPS for t in ("iretro.remote", "iretro.remote_pc")})
    assert found == [], repr(found)


def _cycles(imports) -> list[list[str]]:
    """Groupes de modules qui s'importent en boucle (composantes fortement connexes, Tarjan)."""
    graph: dict[str, set[str]] = {}
    for a, b in imports:
        if a != b:
            graph.setdefault(a, set()).add(b)
            graph.setdefault(b, set())
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    found: list[list[str]] = []

    def visit(v: str) -> None:
        index[v] = low[v] = len(index)
        stack.append(v)
        for w in graph[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                group.append(w)
                if w == v:
                    break
            if len(group) > 1:
                found.append(sorted(group))

    for v in sorted(graph):
        if v not in index:
            visit(v)
    return found


def test_la_capture_n_a_pas_d_import_circulaire():
    found = [c for c in _cycles(IMPORTS) if set(c) & CAPTURE]
    assert found == [], "imports circulaires dans la capture : " + repr(found)


def test_le_serveur_ne_connait_le_lot_que_par_son_interface_publique():
    found = sorted({(m, t) for m, t in IMPORTS if m in SERVER and _within(t, ("iretro.lot",))})
    assert found == [], "le serveur passe par iretro.batch_state, jamais par iretro.lot : " + repr(found)


def test_l_allumage_a_distance_reste_a_part():
    assert sorted({(m, t) for m, t in IMPORTS if m == "iretro.remote_pc.hub"}) == []
    outside = sorted({(m, t) for m, t in IMPORTS if _within(t, ("iretro.remote_pc",)) and not _within(m, ("iretro.remote_pc", "iretro.remote"))})
    assert outside == [], repr(outside)


def _fragile_outputs(package_dir: Path = PACKAGE_DIR) -> list[str]:
    """Les programmes lancés dont le texte est lu sans dire quoi faire d'un caractère inattendu."""
    found = []
    for path in sorted(package_dir.rglob("*.py")):
        for call in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            words = {k.arg: ast.unparse(k.value) for k in call.keywords} if isinstance(call, ast.Call) else {}
            as_text = words.get("text") == "True" or ("encoding" in words and {"capture_output", "stdout"} & words.keys())
            if as_text and "errors" not in words:
                found.append(f"{path.relative_to(package_dir)}:{call.lineno}")
    return found


def test_le_texte_d_un_autre_programme_n_arrete_rien():
    assert _fragile_outputs() == []


def test_le_detecteur_voit_les_violations(tmp_path):
    """Contrôle du contrôle, sur un faux paquet : import et accès d'attribut privés, imports relatifs."""
    pkg = tmp_path / "iretro"
    (pkg / "sous").mkdir(parents=True)
    for f in ("__init__.py", "a.py", "b.py", "lot.py", "sous/__init__.py"):
        (pkg / f).write_text("", encoding="utf-8")
    (pkg / "a.py").write_text("def _cache():\n    pass\n", encoding="utf-8")
    (pkg / "b.py").write_text("from .a import _cache\nfrom . import a\nx = a._cache\n", encoding="utf-8")
    (pkg / "sous" / "c.py").write_text("from ..lot import selection\nfrom .. import lot\n", encoding="utf-8")
    (pkg / "d.py").write_text("run(c, text=True)\nrun(c, stdout=P, encoding='u8')\nrun(c, text=True, errors='replace')\nrun(c, text=x)\n",
                              encoding="utf-8")
    assert _fragile_outputs(pkg) == ["d.py:1", "d.py:2"]
    imports, privates = scan(pkg)
    assert sorted(set(privates)) == [("iretro.b", "iretro.a", "_cache")]
    assert ("iretro.sous.c", "iretro.lot") in imports
    assert _cycles([("x", "y"), ("y", "z"), ("z", "x"), ("z", "w")]) == [["x", "y", "z"]]
