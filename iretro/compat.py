"""Lecture tolérante des données d'iRacing, d'une version à l'autre.

iRacing ajoute, renomme ou retire parfois des variables de télémétrie et des
champs des infos de session. Rien ne doit casser pour autant : un champ
manquant devient « inconnu » (None), un champ nouveau est ignoré par ceux qui
ne le connaissent pas, un champ renommé est retrouvé sous son nom habituel.

Ce module est le seul endroit qui connaît ces variations :
  - ALIASES : les noms qu'une variable a pu porter ; après une mise à jour
    d'iRacing qui en renomme une, c'est la seule ligne à ajouter ;
  - get, to_float, to_int, as_dict, as_list : lecture qui ne lève jamais
    d'exception sur une donnée absente ou d'un type inattendu ;
  - iracing_info : la version d'iRacing qui a produit les données, notée dans
    chaque fichier extrait (bloc « iracing ») ;
  - major : lit la version majeure d'un de nos formats de fichier ;
  - json_safe : rend une donnée écrivable en JSON standard (NaN → null),
    pour que l'appli (JavaScript) puisse toujours la relire.

Il ne dépend pas d'iRacing : il tourne sous Windows et Linux.
"""
from __future__ import annotations

import math
import os
from collections.abc import Iterable, Mapping
from pathlib import Path

# Nom habituel → autres noms qu'iRacing a donnés (ou donnera) à la même
# donnée, du plus récent au plus ancien. Le nom habituel est toujours essayé
# en premier ; un alias ne sert que s'il manque.
ALIASES: dict[str, tuple[str, ...]] = {
    # TrackTemp est marquée « obsolète » par iRacing au profit de
    # TrackTempCrew : on lit l'une ou l'autre.
    "TrackTempCrew": ("TrackTemp",),
}

# Variables de télémétrie sans lesquelles une trace n'a pas de sens : leur
# absence est signalée (diagnostic), le reste est facultatif.
ESSENTIAL_VARS = ("SessionTime", "SessionState", "CarIdxLapDistPct")


# ---------------------------------------------------------------- accès tolérant

def as_dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def as_list(x) -> list:
    return list(x) if isinstance(x, (list, tuple)) else []


def get(data, *path, default=None):
    """data[k1][k2]... sans jamais lever : default dès qu'un maillon manque
    ou n'est pas du bon type. Un entier dans path indexe une liste."""
    cur = data
    for k in path:
        if isinstance(k, int) and isinstance(cur, (list, tuple)):
            if -len(cur) <= k < len(cur):
                cur = cur[k]
                continue
            return default
        if isinstance(cur, Mapping) and k in cur:
            cur = cur[k]
            continue
        return default
    return default if cur is None else cur


def to_float(x) -> float | None:
    """Nombre, ou None (absent, texte illisible, NaN, infini). Les booléens
    ne sont pas des nombres ici."""
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float)):
        f = float(x)
    else:
        try:
            f = float(str(x).strip().split()[0].replace(",", "."))
        except (ValueError, IndexError):
            return None
    return f if math.isfinite(f) else None


def to_int(x) -> int | None:
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, int):
        return x
    f = to_float(x)
    return int(f) if f is not None and f == int(f) else None


def major(version, default: int = 1) -> int:
    """Version majeure d'un de nos formats : « 1.2 » → 1, 2 → 2, « v3 » → 3.
    default si elle est absente ou illisible (les premiers fichiers n'en
    avaient pas toujours)."""
    if isinstance(version, bool) or version is None:
        return default
    if isinstance(version, int):
        return version
    head = str(version).strip().lstrip("vV").split(".")[0]
    try:
        return int(head)
    except ValueError:
        return default


# ---------------------------------------------------------------- variables renommées

def resolve_vars(wanted: Iterable[str], available: Iterable[str]) -> dict[str, str]:
    """Pour chaque variable voulue, le nom sous lequel le simulateur la donne
    vraiment (elle-même ou un alias). Les variables introuvables sont absentes
    du résultat : on ne les lit pas, sans erreur."""
    avail = set(available or ())
    out = {}
    for name in wanted:
        for cand in (name, *ALIASES.get(name, ())):
            if cand in avail:
                out[name] = cand
                break
    return out


def normalise_row(row: dict) -> dict:
    """Échantillon d'une trace avec les noms habituels : une variable lue sous
    un ancien ou un nouveau nom est recopiée sous son nom habituel. Les champs
    inconnus restent tels quels (ils seront ignorés)."""
    for name, alts in ALIASES.items():
        if row.get(name) is None:
            for alt in alts:
                if row.get(alt) is not None:
                    row[name] = row[alt]
                    break
    return row


def missing_vars(names: Iterable[str]) -> list[str]:
    """Variables essentielles absentes d'une liste de noms (diagnostic)."""
    have = set(names or ())
    return [v for v in ESSENTIAL_VARS if not ({v, *ALIASES.get(v, ())} & have)]


# ---------------------------------------------------------------- version d'iRacing

def sdk_version(ir) -> int | None:
    """Version de l'interface de télémétrie (en-tête du SDK), si connue."""
    return to_int(getattr(getattr(ir, "_header", None), "version", None))


INFO_KEYS = ("version", "source", "build", "sdk")

# Fichier posé par iRacing à la racine de son installation, qui contient la
# version du simulateur (ex. « 2026.12.16.02 »). Vérifié sur le PC le 19/12 :
# dans un replay, WeekendInfo.BuildVersion vaut null, d'où ce recours.
SIM_VERSION_FILE = "version_system.txt"


def sim_dirs(env: Mapping | None = None, extra: Iterable = ()) -> list[Path]:
    """Dossiers où chercher l'installation du simulateur, du plus probable au
    moins probable : ceux donnés (réglage outils.simulateur...), puis Program Files."""
    env = os.environ if env is None else env
    out = [Path(p) for p in extra if p]
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if env.get(var):
            out.append(Path(env[var]) / "iRacing")
    return out


def installed_version(dirs: Iterable) -> str | None:
    """Version du simulateur installé, lue dans version_system.txt ; None si
    aucun dossier ne la donne. Ne lève jamais."""
    for d in dirs:
        try:
            txt = (Path(d) / SIM_VERSION_FILE).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if txt and len(txt) < 64 and "\n" not in txt:
            return txt
    return None


def iracing_info(session: dict | None, sdk: int | None = None, installed: str | None = None) -> dict:
    """Le bloc « iracing » noté dans chaque fichier extrait : quelle version
    du simulateur a produit les données. Toujours les mêmes clés ; None pour
    ce qui n'est pas connu (anciennes traces, données simulées).

    version : WeekendInfo.BuildVersion s'il est renseigné, sinon la version du
    simulateur installé au moment du parcours du replay (`installed`), qui est
    celui qui a lu le replay et produit les données. source dit laquelle."""
    wk = as_dict(as_dict(session).get("WeekendInfo"))
    version = wk.get("BuildVersion")
    if version not in (None, ""):
        version, source = str(version), "WeekendInfo"
    elif installed:
        version, source = str(installed), "installation"
    else:
        version, source = None, None
    return {
        "version": version, "source": source,
        "build": str(wk["BuildType"]) if wk.get("BuildType") not in (None, "") else None,
        "sdk": sdk,
    }


def merge_info(*blocks) -> dict:
    """Premier renseignement connu pour chaque clé, dans l'ordre donné."""
    out = dict.fromkeys(INFO_KEYS)
    for b in blocks:
        for k in out:
            if out[k] is None and isinstance(b, dict) and b.get(k) is not None:
                out[k] = b[k]
    return out


# ---------------------------------------------------------------- écriture

def json_safe(x):
    """Copie écrivable en JSON standard : NaN et infinis → None, tuples →
    listes, clés en texte, types inconnus → texte. Le JSON de Python accepte
    NaN mais pas celui de JavaScript, qui lira ces fichiers dans l'appli."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if x is None or isinstance(x, (str, int, bool)):
        return x
    if isinstance(x, Mapping):
        return {str(k): json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [json_safe(v) for v in x]
    if isinstance(x, (bytes, bytearray)):
        return x.decode("utf-8", errors="replace")
    return str(x)
