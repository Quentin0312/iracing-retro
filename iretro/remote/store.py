"""Ce que le VPS garde : la dernière publication du PC, et les étoiles posées à distance.

    publication.json   ce qui est servi : chemin -> empreinte, et les copies de Mes moments en ligne
    files/<sha256>     les réponses, l'interface et les images, rangées par empreinte
    clips.json         les copies déposées dans le stockage, et leur taille
    stars.json         les étoiles que le PC n'a pas encore reprises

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
from .s3 import Bucket, StorageError

MOMENTS = "api/moments"                 # la seule réponse que le VPS complète : les étoiles pas encore reprises
CLIP_PREFIX = "moments/"                # chemins des copies légères ; toute autre vidéo se lit sur le PC
MAX_FILE = 32 << 20
UPLOAD_EXPIRY_S = 6 * 3600
WATCH_EXPIRY_S = 6 * 3600               # une page laissée ouverte relit sa vidéo ; ensuite, le serveur redonne une adresse
STAR_KEYS = ("race", "type", "peak_s", "opponent_car_idx")   # ce qui désigne un moment (docs/format-favoris.md)

_SHA = re.compile(r"[0-9a-f]{64}")
_PATH = re.compile(r"(?!.*\.\.)[\w.\- /]{1,200}")
_CLIP = re.compile(r"moments/(?!.*\.\.)[\w.\- /]{1,200}\.mp4")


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
    files, clips = doc.get("files"), doc.get("clips")
    if not isinstance(files, dict) or not isinstance(clips, list):
        raise StoreError("publication incomplète")
    for path, entry in files.items():
        if not _PATH.fullmatch(path) or not isinstance(entry, dict) or not _SHA.fullmatch(str(entry.get("sha256"))) \
                or not re.fullmatch(r"[\w.+\-/]+(; charset=utf-8)?", str(entry.get("type"))):
            raise StoreError(f"fichier refusé : {path}")
    for path in clips:
        if not isinstance(path, str) or not _CLIP.fullmatch(path):
            raise StoreError(f"vidéo refusée : {path}")
    return doc


class Store:
    def __init__(self, folder: Path, bucket: Bucket | None = None, max_bytes: int | None = None):
        self.folder, self.bucket, self.max_bytes = Path(folder), bucket, max_bytes
        self._lock = threading.RLock()
        self._published: dict = PUBLICATION.read(self.folder) or {"files": {}, "clips": []}
        self._clips: dict[str, int] = read_json(self.folder / "clips.json") or {}
        self._stars: dict = read_json(self.folder / "stars.json") or {"last": 0, "waiting": []}

    def _file(self, sha: str) -> Path:
        return self.folder / "files" / sha

    # ---------------------------------------------------------------- ce que le PC envoie
    def plan(self, doc: object) -> dict:
        """Ce qui manque pour cette publication : fichiers à envoyer, copies à déposer (adresses signées), et les
        étoiles posées à distance depuis le dernier envoi."""
        doc = check(doc)
        with self._lock:
            missing = sorted({e["sha256"] for e in doc["files"].values() if not self._file(e["sha256"]).is_file()})
            clips = [{"path": p, "url": self.bucket.url("PUT", p, UPLOAD_EXPIRY_S)}
                     for p in doc["clips"] if p not in self._clips] if self.bucket else []
            return {"files": missing, "clips": clips, "stars": list(self._stars["waiting"]), "stars_last": self._stars["last"],
                    "used_bytes": sum(self._clips.values()), "max_bytes": self.max_bytes}

    def put_file(self, sha: str, data: bytes) -> None:
        if not _SHA.fullmatch(sha) or hashlib.sha256(data).hexdigest() != sha:
            raise StoreError("fichier abîmé en route")
        write_bytes_atomic(self._file(sha), data)

    def clip_uploaded(self, path: object, size: object) -> None:
        if not isinstance(path, str) or not _CLIP.fullmatch(path) or not isinstance(size, int) or size <= 0:
            raise StoreError("vidéo refusée")
        with self._lock:
            self._clips[path] = size
            write_json(self.folder / "clips.json", self._clips)

    def publish(self, doc: object, stars_last: object) -> dict:
        """Sert cette publication. Les étoiles jusqu'à `stars_last` sont chez le PC : elles y sont déjà comptées.
        La précédente reste entière un tour de plus : une page ouverte à ce moment-là lit encore ses vidéos."""
        doc = check(doc)
        with self._lock:
            absent = [e["sha256"] for e in doc["files"].values() if not self._file(e["sha256"]).is_file()]
            absent += [p for p in doc["clips"] if p not in self._clips]
            if absent:
                raise StoreError(f"{len(absent)} fichier(s) pas encore reçus")
            before, self._published = self._published, doc
            PUBLICATION.write(self.folder, doc)
            if isinstance(stars_last, int):
                self._stars["waiting"] = [s for s in self._stars["waiting"] if s["n"] > stars_last]
                write_json(self.folder / "stars.json", self._stars)
            self._clean(before)
        return {"files": len(doc["files"]), "clips": len(doc["clips"])}

    def _clean(self, before: dict) -> None:
        """Efface ce que ni cette publication ni la précédente ne montrent."""
        kept = {e["sha256"] for d in (before, self._published) for e in d["files"].values()}
        for f in (self.folder / "files").glob("*"):
            if f.name not in kept:
                f.unlink(missing_ok=True)
        for path in set(self._clips) - set(before["clips"]) - set(self._published["clips"]):
            try:
                if self.bucket:
                    self.bucket.delete(path)
            except StorageError:
                continue       # retenté à la prochaine publication
            del self._clips[path]
        write_json(self.folder / "clips.json", self._clips)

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

    def clip_url(self, path: str) -> str | None:
        """L'adresse signée d'une copie de Mes moments, ou None si elle n'est pas en ligne."""
        with self._lock:
            online = self.bucket is not None and path in self._clips
        return self.bucket.url("GET", path, WATCH_EXPIRY_S) if online and self.bucket else None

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
