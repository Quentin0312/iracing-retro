"""Socle commun des formats de données : lecture, écriture, contrôle de version.

Chaque fichier durable (course.json, analyse.json…) est décrit par un objet
`Format` : son nom (`iretro.course`), sa version courante, son nom de fichier,
sa page de documentation et son schéma JSON. Toutes les briques lisent et
écrivent ces fichiers par lui, jamais avec leur propre `json.loads` :

    from iretro.formats import COURSE
    doc = COURSE.load(dossier)        # lève une erreur claire si absent ou incompatible
    doc = COURSE.read(dossier)        # None si absent, illisible ou incompatible
    COURSE.write(dossier, doc)        # écriture atomique, JSON standard, format + version posés

Règles des versions (« majeur.mineur ») :
  - mineur : champs ajoutés. Un fichier d'une version mineure plus ancienne
    est complété en mémoire à la lecture (fonction `upgrade` du format), sans
    réécrire le fichier ; un fichier d'une version mineure plus récente se lit
    tel quel (les champs inconnus sont ignorés) ;
  - majeur : changement incompatible. Un fichier d'une version majeure plus
    récente que l'outil est refusé ; une plus ancienne est convertie par
    `upgrade` si le format sait encore la lire (`oldest_major`).
Le champ « version » d'un document lu garde la version écrite dans le
fichier : c'est ce qui permet de savoir s'il faut le recalculer.

Bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

import copy
import glob
import gzip
import json
import os
import random
import re
import time
import uuid
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..compat import json_safe, major

DOCS_DIR = Path(__file__).resolve().parent.parent.parent / "docs"
SCHEMAS_DIR = DOCS_DIR / "schemas"
FILE_SUFFIXES = (".json", ".gz", ".jsonl")


class FormatError(ValueError):
    """Fichier lisible mais d'un autre format, ou d'une version que l'outil ne sait pas lire."""


# ---------------------------------------------------------------- fichiers occupés (Windows)
# Pendant qu'un programme remplace un fichier, Windows refuse aux autres de le lire ou de le remplacer,
# et refuse de remplacer un fichier en cours de lecture. Cela dure quelques millisecondes : on réessaie
# souvent, à intervalles courts et tirés au hasard. Peu d'essais de plus en plus espacés ne suffisent
# pas : chacun peut retomber sur l'accès d'un autre (mesuré en CI : jusqu'à un essai sur quatre refusé).
# Plus rarement, le fichier remplacé paraît même absent un instant ; son provisoire .part est alors là.
REPLACE_FOR_S = 5.0          # pire attente mesurée : 0,2 s, huit programmes écrivant sans arrêt
READ_FOR_S = 2.0             # l'appli attend la réponse
RETRY_PAUSE_S = 0.05         # au plus, entre deux essais


def _is_locked(error: OSError) -> bool:
    return isinstance(error, PermissionError)


def retry_while_locked(action: Callable[[], Any], for_s: float, locked: Callable[[OSError], bool] = _is_locked) -> Any:
    """Résultat de `action`, retentée pendant `for_s` secondes au plus tant que `locked` reconnaît
    dans son erreur un fichier occupé ; la dernière erreur remonte."""
    deadline = time.monotonic() + for_s
    while True:
        try:
            return action()
        except OSError as e:
            if not locked(e) or time.monotonic() >= deadline:
                raise
        time.sleep(random.uniform(0.001, RETRY_PAUSE_S))


def _being_written(path: Path) -> bool:
    """Une écriture de ce fichier est-elle en cours ? Un provisoire ancien vient d'une écriture morte."""
    for part in path.parent.glob(f"{glob.escape(path.name)}.*.part"):
        try:
            if time.time() - part.stat().st_mtime < 2 * REPLACE_FOR_S:
                return True
        except OSError:            # il vient de prendre sa place
            pass
    return False


def file_exists(path: str | Path) -> bool:
    """Le fichier existe-t-il ? Celui qu'une écriture est en train de remplacer existe, même s'il paraît
    absent un instant."""
    path, deadline = Path(path), time.monotonic() + READ_FOR_S
    while not os.path.isfile(path):
        if not _being_written(path) or time.monotonic() >= deadline:
            return os.path.isfile(path)          # il vient peut-être d'arriver
        time.sleep(random.uniform(0.001, RETRY_PAUSE_S))
    return True


def read_file(path: str | Path) -> bytes:
    """Contenu d'un fichier, relu tant qu'une écriture est en train de le remplacer. OSError s'il
    reste inaccessible, FileNotFoundError (sans attendre) s'il n'existe pas."""
    path = Path(path)

    def locked(error: OSError) -> bool:
        if isinstance(error, FileNotFoundError):      # absent, ou en train d'être remplacé ?
            return _being_written(path) or os.path.exists(path)
        return _is_locked(error)

    return retry_while_locked(path.read_bytes, READ_FOR_S, locked)


# ---------------------------------------------------------------- fichiers JSON

def read_json(path: str | Path) -> Any | None:
    """Contenu d'un fichier JSON (compressé en gzip si son nom finit par .gz) ;
    None s'il est absent, illisible, tronqué ou abîmé. Ne lève jamais.
    Un BOM UTF-8 en tête (fichier corrigé à la main dans le Bloc-notes) est accepté.
    Un fichier que l'on remplace à cet instant est relu, pas pris pour absent."""
    path = Path(path)
    try:
        data = read_file(path)
        if path.name.endswith(".gz"):
            data = gzip.decompress(data)
        return json.loads(data.decode("utf-8-sig"))
    except (OSError, ValueError, EOFError, zlib.error):
        return None


def dumps(obj, compact: bool = False) -> bytes:
    """JSON standard en UTF-8 : NaN et infinis deviennent null (l'appli le
    relit en JavaScript, qui ne les accepte pas)."""
    kw = {"separators": (",", ":")} if compact else {"indent": 1}
    return json.dumps(json_safe(obj), ensure_ascii=False, **kw).encode("utf-8")


STALE_PART_S = 3600          # un provisoire plus vieux que ça vient d'une écriture morte


_PART_NAME = re.compile(r".+\.[0-9a-f]{12}\.part")     # nom donné par write_bytes_atomic


def replace_file(src: str | Path, dst: str | Path) -> None:
    """os.replace, retenté tant que Windows le refuse parce qu'un des fichiers est ouvert ailleurs."""
    retry_while_locked(lambda: os.replace(src, dst), REPLACE_FOR_S)


def remove_file(path: str | Path) -> None:
    """Efface un fichier (absent : rien à faire), retenté comme replace_file."""
    retry_while_locked(lambda: Path(path).unlink(missing_ok=True), REPLACE_FOR_S)


def write_bytes_atomic(path: str | Path, data: bytes) -> Path:
    """Écrit d'un coup : un fichier à moitié écrit (PC éteint, plantage) ne
    remplace jamais le précédent. Crée le dossier s'il manque. Deux écritures
    simultanées du même fichier ne se gênent pas : la dernière l'emporte."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:12]}.part")   # propre à cette écriture
    try:
        with open(tmp, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())     # sur le disque avant de remplacer : PC éteint, pas de fichier vide
        replace_file(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)    # raté ou interrompu : rien ne traîne
    _remove_stale_parts(path.parent)
    return path


def _remove_stale_parts(folder: Path) -> None:
    """Efface les provisoires qu'un PC éteint en pleine écriture a laissés dans ce dossier, quel que
    soit leur fichier (certains ne s'écrivent qu'une fois). Seulement ceux de write_bytes_atomic, et
    jamais les récents : une autre écriture peut être en cours."""
    for part in folder.glob("*.part"):
        try:
            if _PART_NAME.fullmatch(part.name) and time.time() - part.stat().st_mtime > STALE_PART_S:
                part.unlink()
        except OSError:
            pass


def write_json(path: str | Path, obj, compact: bool = False) -> Path:
    """Écriture atomique en JSON standard ; compressé en gzip (sans date dans
    l'en-tête, pour un résultat identique d'une fois à l'autre) si le nom
    finit par .gz."""
    data = dumps(obj, compact)
    if Path(path).name.endswith(".gz"):
        data = gzip.compress(data, mtime=0)
    return write_bytes_atomic(path, data)


# ---------------------------------------------------------------- formats

def _version_key(version) -> tuple[int, ...]:
    """« 1.10 » → (1, 10), pour comparer deux versions ; (0,) si illisible."""
    try:
        return tuple(int(x) for x in str(version).split("."))
    except ValueError:
        return (0,)


@dataclass(frozen=True)
class Format:
    name: str                       # valeur du champ « format », ex. "iretro.course"
    version: str                    # version écrite par l'outil, "majeur.mineur"
    filename: str                   # nom du fichier dans son dossier
    page: str                       # page de documentation dans docs/
    compact: bool = False           # JSON sans espaces (gros fichiers)
    legacy_unnamed: bool = False    # les premiers fichiers n'avaient pas de champ « format »
    oldest_major: int = 1           # plus ancienne version majeure encore lisible
    upgrade: Callable[[dict], dict] | None = None   # complète / convertit un document plus ancien

    @property
    def major(self) -> int:
        return major(self.version)

    @property
    def schema(self) -> Path:
        """Schéma JSON du format (docs/schemas/<nom court>.schema.json)."""
        return SCHEMAS_DIR / f"{self.name.split('.', 1)[-1]}.schema.json"

    def path(self, where: str | Path) -> Path:
        """Chemin du fichier : `where` est soit le fichier lui-même, soit le dossier qui le contient."""
        where = Path(where)
        if where.name == self.filename or where.suffix in FILE_SUFFIXES:
            return where
        return where / self.filename

    # -------------------------------------------------- contrôle

    def check(self, doc) -> dict:
        """Vérifie qu'un document est de ce format et d'une version lisible, et
        le complète au format courant (en place). FormatError sinon."""
        if not isinstance(doc, dict):
            raise FormatError(f"{self.filename} : contenu inattendu ({type(doc).__name__})")
        name = doc.get("format")
        if name != self.name and not (name is None and self.legacy_unnamed):
            raise FormatError(f"{self.filename} : format {name!r}, attendu {self.name!r}")
        m = major(doc.get("version"))
        if m > self.major:
            raise FormatError(f"{self.filename} en version {doc.get('version')}, "
                              f"plus récente que cet outil ({self.version}) : mettre l'outil à jour")
        if m < self.oldest_major:
            raise FormatError(f"{self.filename} en version {doc.get('version')}, trop ancienne "
                              f"(au moins {self.oldest_major}.0) : relancer l'étape qui le produit")
        return self.upgrade(doc) if self.upgrade else doc

    def accepts(self, doc) -> bool:
        try:
            self.check(copy.deepcopy(doc))   # sans toucher au document (upgrade complète en place)
            return True
        except FormatError:
            return False

    # -------------------------------------------------- lecture

    def load(self, where: str | Path) -> dict:
        """Lit et contrôle le fichier. FileNotFoundError s'il est absent ou
        illisible, FormatError s'il est d'un autre format ou d'une version
        incompatible."""
        path = self.path(where)
        doc = read_json(path)
        if doc is None:
            raise FileNotFoundError(f"{self.filename} absent ou illisible : {path}")
        return self.check(doc)

    def read(self, where: str | Path) -> dict | None:
        """Comme load, mais None au lieu d'une erreur : pour lister des
        dossiers sans qu'un fichier abîmé ne casse tout."""
        try:
            return self.load(where)
        except (FileNotFoundError, FormatError):
            return None

    def up_to_date(self, where: str | Path, inputs: Iterable[Path]) -> bool:
        """Le fichier existe, à la version courante au moins, et n'est pas plus ancien que ce dont il est
        tiré (`inputs` ; un fichier absent ne compte pas). D'une version plus ancienne, il lui manque des
        champs : à refaire. Illisible pour l'outil (abîmé, version majeure plus récente) : à refaire aussi."""
        path = self.path(where)
        doc = self.read(path)   # garde la version écrite dans le fichier
        if doc is None or _version_key(doc.get("version")) < _version_key(self.version):
            return False
        written = path.stat().st_mtime
        return all(not p.exists() or p.stat().st_mtime <= written for p in inputs)

    # -------------------------------------------------- écriture

    def stamp(self, doc: dict) -> dict:
        """Le document avec « format » et « version » courants en tête."""
        rest = {k: v for k, v in doc.items() if k not in ("format", "version")}
        return {"format": self.name, "version": self.version, **rest}

    def write(self, where: str | Path, doc: dict) -> Path:
        """Écrit le document (atomique, JSON standard) au format et à la version
        courants. FormatError si le document porte le nom d'un autre format."""
        if doc.get("format") not in (None, self.name):
            raise FormatError(f"document {doc.get('format')!r} écrit comme {self.name!r}")
        return write_json(self.path(where), self.stamp(doc), compact=self.compact)
