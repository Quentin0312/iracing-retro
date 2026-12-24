"""Ce que le PC publie sur la page web : les réponses du serveur local, l'interface, et les images.

La page web lit les mêmes réponses que l'appli (docs/api.md), calculées ici par les mêmes vues et envoyées
toutes faites : le VPS ne sait rien d'une course. Deux choses changent, parce que les vidéos restent sur le PC :

    l'image d'une course   une petite image envoyée avec le reste (`posters/`), au lieu d'un instant de la vidéo
    un moment              sa copie légère (`moments/`) ; un moment sans copie en ligne n'est pas publié : la page Mes
                           moments marche toujours, PC éteint. Il se revoit dans sa course, comme le reste

Ce qui coûte à calculer est gardé dans `iRacingRetro/distance/` ; tout s'y refait, rien n'y est à sauvegarder.
"""
from __future__ import annotations

import gzip
import hashlib
import re
from collections.abc import Callable
from pathlib import Path

from .. import moments_view, race_view, week_view
from ..config import REPO_DIR
from ..ffmpeg import Outils
from ..formats import INDEX, PUBLICATION, FormatError, dumps, write_bytes_atomic
from ..version import code_version
from . import clips

CACHE_DIR = "distance"
DIST = REPO_DIR / "app" / "dist"
# Les types de l'interface, écrits ici : sous Windows, `mimetypes` lit le registre, que d'autres programmes changent.
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml",
         ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff"}
JSON = TYPES[".json"]
COMPRESSED = (".png", ".jpg", ".ico", ".woff2", ".woff")     # déjà compressés : gzip n'y gagnerait rien
EMPTY = {"format": PUBLICATION.name, "version": PUBLICATION.version, "files": {}, "clips": []}     # rien : pour demander seulement ce qui attend
_CSP = re.compile(r"\s*<meta\s+http-equiv=\"Content-Security-Policy\".*?/>", re.S)


class Cache:
    """Des contenus rangés par ce qui les a produits ; ce qui n'a pas servi à cette publication est effacé."""

    def __init__(self, folder: Path):
        self.folder, self.used = Path(folder), set()

    def get(self, name: str, key: object, make: Callable[[], bytes]) -> bytes:
        path = self.folder / hashlib.sha256(f"{name}|{key!r}".encode()).hexdigest()[:32]
        self.used.add(path.name)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            data = make()
            write_bytes_atomic(path, data)
            return data

    def clean(self) -> None:
        for f in self.folder.glob("*"):
            if f.is_file() and f.name not in self.used:
                f.unlink(missing_ok=True)


class Builder:
    """Une publication en préparation : `files` (chemin -> fiche) et `contents` (empreinte -> contenu à envoyer)."""

    def __init__(self, root: Path, tools: Outils, dist: Path = DIST, say: Callable[[str], None] = print,
                 check: Callable[[], None] = lambda: None):
        """`check` est appelé avant chaque calcul long, et peut tout arrêter en levant une exception."""
        self.root, self.tools, self.dist, self.say, self.check = Path(root), tools, Path(dist), say, check
        self.cache = Cache(self.root / CACHE_DIR / "cache")
        self.files: dict[str, dict] = {}
        self.contents: dict[str, bytes] = {}
        self.moments: list[dict] = []

    def _add(self, path: str, data: bytes, content_type: str, *, gzipped: bool = False) -> None:
        sha = hashlib.sha256(data).hexdigest()
        self.contents[sha] = data
        self.files[path] = {"sha256": sha, "type": content_type, "gzip": gzipped}

    def _add_json(self, path: str, doc: object) -> None:
        self._add(path, _gzip(dumps(doc, compact=True)), JSON, gzipped=True)

    def build(self) -> Builder:
        self._interface()
        races = self._races()
        self._add_json("api/races", races)
        self._weeks()
        self.moments = moments_view.build(self.root)["moments"]
        self.cache.clean()
        return self

    # ---------------------------------------------------------------- ce qui est publié
    def _interface(self) -> None:
        """L'interface construite de l'appli, la même : `data-remote` lui dit qu'elle est lue à distance."""
        if not (self.dist / "index.html").is_file():
            raise FileNotFoundError(f"interface non construite : {self.dist}")
        for f in sorted(p for p in self.dist.rglob("*") if p.is_file()):
            content_type = TYPES.get(f.suffix.lower())
            if content_type is None:
                continue
            data = f.read_bytes()
            if f.name == "index.html":
                data = remote_page(data.decode("utf-8")).encode()
            packed = f.suffix.lower() not in COMPRESSED
            self._add(f.relative_to(self.dist).as_posix(), _gzip(data) if packed else data, content_type, gzipped=packed)

    def _races(self) -> dict:
        """Chaque course de la liste, et la liste, où l'image de la course remplace l'instant de la vidéo."""
        index = INDEX.read(self.root / "courses") or {"format": INDEX.name, "version": INDEX.version, "courses": []}
        entries = []
        for entry in index["courses"]:
            self.check()
            race, folder = str(entry["id"]), self.root / "courses" / str(entry["id"])
            try:
                self._race(race, folder)
            except (FormatError, FileNotFoundError) as e:       # la page dira « pas encore envoyé » pour celle-là
                self.say(f"{race} : pas envoyée ({e})")
            entries.append({**entry, "vignette": self._poster(race, entry.get("vignette"))})
        return {**index, "courses": entries}

    def _race(self, race: str, folder: Path) -> None:
        view = self.cache.get(f"race {race}", (code_version(), _state(folder)),
                              lambda: _gzip(dumps(race_view.build(folder, self.root), compact=True)))
        self._add(f"api/races/{race}", view, JSON, gzipped=True)

    def _poster(self, race: str, thumbnail: dict | None) -> dict | None:
        source = self.root / thumbnail["fichier"] if thumbnail else None
        if source is None or not source.is_file():
            return None

        def make() -> bytes:
            target = self.root / CACHE_DIR / "poster.tmp"
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                clips.poster(self.tools, source, thumbnail["instant_s"], target)
                return target.read_bytes()
            finally:
                target.unlink(missing_ok=True)
        try:
            image = self.cache.get(f"poster {race}", (thumbnail["fichier"], source.stat().st_size, thumbnail["instant_s"]), make)
        except (RuntimeError, FileNotFoundError) as e:
            self.say(f"{race} : pas d'image ({e})")
            return None
        path = f"posters/{race}.jpg"
        self._add(path, image, TYPES[".jpg"])
        return {"fichier": path, "instant_s": 0}

    def _weeks(self) -> None:
        listing = week_view.listing(self.root)
        self._add_json("api/weeks", listing)
        # Un bilan regarde aussi mes semaines d'avant : une course qui change les refait tous.
        state = (code_version(), [_state(d) for d in sorted((self.root / "courses").glob("*/"))],
                 [_state(d) for d in sorted((self.root / "semaines").glob("*/"))])
        for week in listing["weeks"]:
            self.check()
            key = week["key"]
            try:
                view = self.cache.get(f"week {key}", state, lambda key=key: _gzip(dumps(week_view.build(self.root, key), compact=True)))
            except FormatError as e:
                self.say(f"Semaine {key} : pas envoyée ({e})")
                continue
            self._add(f"api/weeks/{key}", view, JSON, gzipped=True)

    # ---------------------------------------------------------------- les moments et leurs copies
    def wanted(self, max_bytes: int | None) -> list[tuple[str, dict]]:
        """Les copies à tenir en ligne, (nom, moment), dans la place permise : mes préférés d'abord, puis les plus
        récents."""
        kept, total = [], 0
        for m in sorted(self.moments, key=lambda m: not m["favorite"]):     # tri stable : le plus récent d'abord
            total += clips.max_bytes(m)
            if max_bytes is not None and total > max_bytes:
                break
            kept.append((clips.clip_path(self.root, m), m))
        return kept

    def document(self, online: dict[str, str]) -> dict:
        """La publication, avec les copies en ligne : `online`, id du moment -> nom de sa copie."""
        moments = []
        for m in self.moments:
            if m["id"] in online:
                length = round(m["video"]["end_s"] - m["video"]["start_s"], 3)
                moments.append({**m, "video": {"path": online[m["id"]], "start_s": 0, "end_s": length}})
        self._add_json("api/moments", {"format": moments_view.FORMAT, "version": moments_view.VERSION, "moments": moments})
        return {"format": PUBLICATION.name, "version": PUBLICATION.version, "files": dict(self.files),
                "clips": sorted(set(online.values()))}


def _state(folder: Path) -> list[tuple[str, int]]:
    """Ce qui change quand un fichier de ce dossier est refait."""
    return sorted((p.name, p.stat().st_mtime_ns) for p in folder.iterdir() if p.is_file())


def _gzip(data: bytes) -> bytes:
    return gzip.compress(data, compresslevel=6, mtime=0)       # sans l'heure : même contenu, même empreinte


def remote_page(html: str) -> str:
    """index.html pour la page web : repérée par `data-remote`, et sans la règle de sécurité prévue pour le PC
    (le VPS envoie la sienne, qui permet de lire les copies dans le stockage en ligne)."""
    page = _CSP.sub("", html, count=1).replace("<html", "<html data-remote", 1)
    if "data-remote" not in page or "Content-Security-Policy" in page:
        raise ValueError("index.html inattendu")
    return page
