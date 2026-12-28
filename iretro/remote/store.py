"""Ce que le VPS garde : la dernière publication du PC, et les étoiles posées à distance.

    publication.json   ce qui est servi : chemin -> empreinte
    files/<sha256>     les réponses, l'interface et les images, rangées par empreinte
    stars.json         les étoiles que la publication ne montre pas encore (`taken` : le PC les a déjà)

Une publication remplace la précédente d'un coup, une fois tous ses fichiers arrivés : la page ne montre jamais
un mélange de deux envois. Rien d'autre qu'une étoile ne naît ici : si le VPS est perdu, le PC renvoie tout.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import threading
from pathlib import Path

from ..formats import PUBLICATION, FormatError, dumps, read_json, write_bytes_atomic, write_json

MOMENTS = "api/moments"                 # la seule réponse que le VPS complète : les étoiles pas encore reprises
MAX_FILE = 32 << 20
STAR_KEYS = ("race", "type", "peak_s", "opponent_car_idx")   # ce qui désigne un moment (docs/format-favoris.md)

_SHA = re.compile(r"[0-9a-f]{64}")
# Une course porte le nom de son replay, donc tout ce que Windows permet : accents, parenthèses, apostrophes.
_PATH = re.compile(r"(?!(?:.*/)?\.\.?(?:/|$))[^\x00-\x1f\x7f\\]{1,290}")


class StoreError(ValueError):
    """Une demande du PC ou de la page qui ne tient pas ; le message est répondu tel quel."""


def star_key(moment: dict) -> tuple:
    return tuple(moment.get(k) for k in STAR_KEYS)


def check(doc: object) -> dict:
    """La publication envoyée par le PC, contrôlée."""
    try:
        doc = PUBLICATION.check(doc)
    except FormatError as e:
        raise StoreError(str(e)) from e
    files = doc.get("files")
    if not isinstance(files, dict):
        raise StoreError("publication incomplète")
    for path, entry in files.items():
        if not _PATH.fullmatch(path) or not isinstance(entry, dict) or not _SHA.fullmatch(str(entry.get("sha256"))) \
                or not re.fullmatch(r"[\w.+\-/]+(; charset=utf-8)?", str(entry.get("type")), re.ASCII):
            raise StoreError(f"fichier refusé : {path}")
    return doc


class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._lock = threading.RLock()
        self._published: dict = PUBLICATION.read(self.folder) or {"files": {}}
        self._stars: dict = read_json(self.folder / "stars.json") or {"last": 0, "waiting": []}

    def _file(self, sha: str) -> Path:
        return self.folder / "files" / sha

    # ---------------------------------------------------------------- ce que le PC envoie
    def plan(self, doc: object) -> dict:
        """Ce qui manque pour cette publication, et les étoiles posées à distance depuis le dernier envoi."""
        doc = check(doc)
        with self._lock:
            missing = sorted({e["sha256"] for e in doc["files"].values() if not self._file(e["sha256"]).is_file()})
            return {"files": missing, "stars": [s for s in self._stars["waiting"] if not s.get("taken")], "stars_last": self._stars["last"]}

    def put_file(self, sha: str, data: bytes) -> None:
        if not _SHA.fullmatch(sha) or hashlib.sha256(data).hexdigest() != sha:
            raise StoreError("fichier abîmé en route")
        write_bytes_atomic(self._file(sha), data)

    def stars_taken(self, last: object) -> None:
        """Le PC a repris les étoiles jusqu'à `last` : il ne les recevra plus, même si son envoi s'arrête là. La page
        les montre d'ici jusqu'à la prochaine publication, qui les compte."""
        if not isinstance(last, int):
            raise StoreError("étoiles : numéro attendu")
        with self._lock:
            self._stars["waiting"] = [{**s, "taken": True} if s["n"] <= last else s for s in self._stars["waiting"]]
            write_json(self.folder / "stars.json", self._stars)

    def publish(self, doc: object, stars_last: object) -> dict:
        """Sert cette publication. Les étoiles jusqu'à `stars_last` sont chez le PC : elles y sont déjà comptées.
        La précédente reste entière un tour de plus : une page ouverte à ce moment-là lit encore ses images."""
        doc = check(doc)
        with self._lock:
            absent = [e["sha256"] for e in doc["files"].values() if not self._file(e["sha256"]).is_file()]
            if absent:
                raise StoreError(f"{len(absent)} fichier(s) pas encore reçus")
            before, self._published = self._published, doc
            PUBLICATION.write(self.folder, doc)
            if isinstance(stars_last, int):
                self._stars["waiting"] = [s for s in self._stars["waiting"] if s["n"] > stars_last]
                write_json(self.folder / "stars.json", self._stars)
            self._clean(before)
        return {"files": len(doc["files"])}

    def _clean(self, before: dict) -> None:
        """Efface ce que ni cette publication ni la précédente ne montrent."""
        kept = {e["sha256"] for d in (before, self._published) for e in d["files"].values()}
        for f in (self.folder / "files").glob("*"):
            if f.name not in kept:
                f.unlink(missing_ok=True)

    # ---------------------------------------------------------------- ce que la page lit
    def read(self, path: str) -> tuple[bytes, dict] | None:
        """Le contenu publié à ce chemin, tel que rangé (`gzip` : compressé), et sa fiche ; None s'il n'y est pas."""
        with self._lock:
            entry = self._published["files"].get(path)
        if entry is None:
            return None
        try:
            data = self._file(entry["sha256"]).read_bytes()
        except FileNotFoundError:
            return None
        if path != MOMENTS:
            return data, entry
        return gzip.compress(dumps(self._starred(self._json(data, entry)), compact=True), 5), {**entry, "gzip": True}

    @staticmethod
    def _json(data: bytes, entry: dict) -> dict:
        return json.loads(gzip.decompress(data) if entry.get("gzip") else data)

    def _starred(self, view: dict) -> dict:
        with self._lock:
            waiting = {star_key(s): s["favorite"] for s in self._stars["waiting"]}
        for m in view.get("moments") or []:
            m["favorite"] = waiting.get(star_key(m), m["favorite"])
        return view

    def star(self, body: dict) -> dict:
        """Pose ou retire une étoile : montrée tout de suite, reprise par le PC à son prochain envoi.
        LookupError si le moment n'est plus publié."""
        wanted = body.get("favorite")
        if not isinstance(wanted, bool):
            raise StoreError("favorite : true ou false attendu")
        with self._lock:
            entry = self._published["files"].get(MOMENTS)
            view = self._json(self._file(entry["sha256"]).read_bytes(), entry) if entry else {}
            moment = next((m for m in view.get("moments") or [] if m["id"] == body.get("id")), None)
            if moment is None:
                raise LookupError(body.get("id"))
            key = star_key(moment)
            waiting = [s for s in self._stars["waiting"] if star_key(s) != key]
            number = self._stars["last"] + 1
            # Même revenue à ce que montre la publication, elle repart : le PC a pu reprendre le clic d'avant.
            waiting.append({"n": number, **dict(zip(STAR_KEYS, key, strict=True)), "favorite": wanted})
            self._stars = {"last": number, "waiting": waiting}
            write_json(self.folder / "stars.json", self._stars)
        return {"id": moment["id"], "favorite": wanted}
