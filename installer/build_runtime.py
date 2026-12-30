"""Construit le « runtime » de l'appli installée : Python embarqué, dépendances, code iretro, ffmpeg.

    python installer/build_runtime.py                 construit app/build/runtime/
    python installer/build_runtime.py --version 0.1.42 --out <dossier>

Résultat (repris tel quel par l'installateur, dans resources/runtime/ de l'appli) :

    runtime/
      python/   Python officiel « embeddable » de python.org (python.exe signé), isolé de la
                machine par python3XX._pth ; dépendances de requirements.txt dans Lib/site-packages
      code/     le paquet iretro, config.exemple.toml, docs/schemas/, build.json (version, commit)
      ffmpeg/   ffmpeg.exe, ffprobe.exe et leurs DLL (build « full shared » de gyan.dev, avec NVENC)

Pourquoi ce choix plutôt que PyInstaller, et comment l'appli s'en sert : docs/installation.md.

Doit tourner sous Windows avec le même Python (version mineure) que le Python embarqué : pip y
installe les dépendances pour cette version, et le résultat est vérifié en le lançant. La CI le fait
(.github/workflows/tests.yml, job « Appli installable »). Les téléchargements sont vérifiés par leur
empreinte SHA-256, notée ci-dessous, et gardés dans un cache (--cache) entre deux constructions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Download:
    url: str
    sha256: str

    @property
    def name(self) -> str:
        return self.url.rsplit("/", 1)[-1]


# Versions livrées avec l'appli. Changer une version = changer l'adresse et l'empreinte ensemble ;
# la CI refuse un fichier dont l'empreinte diffère (et affiche celle qu'elle a trouvée).
PYTHON_VERSION = "3.14.11"
PYTHON = Download(f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip",
                  "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964")
FFMPEG_VERSION = "9.0.2"
FFMPEG = Download(f"https://github.com/GyanD/codexffmpeg/releases/download/{FFMPEG_VERSION}/"
                  f"ffmpeg-{FFMPEG_VERSION}-full_build-shared.zip",
                  "8d31e162f1616e37aab3fa2db991b97e1b8dbeb1c8465fd81a81be16ff91b328")

# Ce que le code lit à côté du paquet iretro (voir config.TEMPLATE_FILE, formats.SCHEMAS_DIR).
CODE_FILES = ["config.exemple.toml", "LICENSE"]
CODE_DIRS = ["iretro", "docs/schemas"]
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
FFMPEG_SKIPPED = {"ffplay.exe"}  # le lecteur de ffmpeg ne sert pas


class BuildError(Exception):
    pass


# ---------------------------------------------------------------- fonctions pures (testées partout)

def python_tag(version: str = PYTHON_VERSION) -> str:
    """« 3.14.11 » -> « 314 », comme dans python314.zip et python314._pth."""
    major, minor = version.split(".")[:2]
    return f"{major}{minor}"


def pth_text(version: str = PYTHON_VERSION) -> str:
    """Le fichier python3XX._pth : le chemin des modules, et rien d'autre (ni PYTHONPATH, ni dossier
    utilisateur, ni registre). `import site` fait lire Lib/site-packages et sitecustomize.py."""
    return "\n".join([f"python{python_tag(version)}.zip", ".", r"Lib\site-packages", r"..\code", "import site", ""])


def build_json(version: str, commit: str | None) -> dict:
    return {"version": version, "commit": commit}


def ffmpeg_member(name: str) -> str | None:
    """Où ranger un fichier de l'archive de ffmpeg dans runtime/ffmpeg (None : on ne le garde pas).
    L'archive contient « ffmpeg-<v>-full_build-shared/bin/ffmpeg.exe », « …/LICENSE »…"""
    parts = name.replace("\\", "/").split("/")
    if len(parts) == 3 and parts[1] == "bin" and parts[2] and parts[2] not in FFMPEG_SKIPPED:
        return parts[2]
    if len(parts) == 2 and parts[1] in ("LICENSE", "README.txt"):
        return parts[1]
    return None


def app_version() -> str:
    return json.loads((REPO_DIR / "app" / "package.json").read_text(encoding="utf-8"))["version"]


# ---------------------------------------------------------------- étapes

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(item: Download, cache: Path) -> Path:
    """Télécharge (ou reprend du cache) et vérifie l'empreinte."""
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / item.name
    if not target.is_file():
        print(f"Téléchargement de {item.url}", flush=True)
        tmp = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(item.url, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        tmp.replace(target)
    found = sha256(target)
    if found != item.sha256:
        target.unlink()
        raise BuildError(f"Empreinte inattendue pour {item.name} : {found} (attendue : {item.sha256 or 'non notée'}). "
                         "Vérifier la source, puis noter l'empreinte dans installer/build_runtime.py.")
    return target


def check_builder() -> None:
    want = tuple(int(x) for x in PYTHON_VERSION.split(".")[:2])
    if sys.platform != "win32" or sys.version_info[:2] != want:
        raise BuildError(f"À lancer sous Windows avec Python {want[0]}.{want[1]} (le Python embarqué) : "
                         f"ici {sys.platform}, Python {sys.version_info[0]}.{sys.version_info[1]}.")


def build_python(out: Path, cache: Path) -> Path:
    py = out / "python"
    with zipfile.ZipFile(fetch(PYTHON, cache)) as z:
        z.extractall(py)
    (py / f"python{python_tag()}._pth").write_text(pth_text(), encoding="ascii")
    site = py / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-compile",
                    "--target", str(site), "-r", str(REPO_DIR / "requirements.txt")], check=True)
    shutil.rmtree(site / "bin", ignore_errors=True)  # scripts de console de pip : inutiles ici
    shutil.copy2(Path(__file__).with_name("sitecustomize.py"), site / "sitecustomize.py")
    return py / "python.exe"


def build_code(out: Path, version: str, commit: str | None) -> None:
    code = out / "code"
    for d in CODE_DIRS:
        shutil.copytree(REPO_DIR / d, code / d, ignore=IGNORED)
    for f in CODE_FILES:
        shutil.copy2(REPO_DIR / f, code / f)
    (code / "build.json").write_text(json.dumps(build_json(version, commit), indent=2) + "\n", encoding="utf-8")


def build_ffmpeg(out: Path, cache: Path) -> None:
    dest = out / "ffmpeg"
    dest.mkdir(parents=True)
    with zipfile.ZipFile(fetch(FFMPEG, cache)) as z:
        for info in z.infolist():
            name = ffmpeg_member(info.filename)
            if name and not info.is_dir():
                with z.open(info) as src, open(dest / name, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
    if not (dest / "ffmpeg.exe").is_file() or not (dest / "ffprobe.exe").is_file():
        raise BuildError("ffmpeg.exe ou ffprobe.exe absent de l'archive de ffmpeg.")


def compile_all(python: Path, out: Path) -> None:
    """Précompile le code (démarrage plus rapide). checked-hash : un .pyc reste valable quelle que
    soit la date des fichiers posés par l'installateur, et un fichier modifié à la main est relu."""
    subprocess.run([str(python), "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "checked-hash",
                    str(out / "code"), str(out / "python" / "Lib" / "site-packages")], check=True)


SMOKE_TEST = r"""
import json, subprocess, sys
import iretro.config as config, iretro.lot.main, iretro.server, iretro.version as version
import comtypes, cv2, irsdk, numpy, pycaw, soundcard, yaml
assert config.INSTALLED, "build.json non reconnu"
assert config.bundled_ffmpeg(), "ffmpeg livré non trouvé"
out = subprocess.run([sys.executable, "-c", "print('é')"], capture_output=True,
                     env={"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "SYSTEMROOT": __import__("os").environ["SYSTEMROOT"]}).stdout
assert out.strip() == "é".encode("utf-8"), out
print(json.dumps({"version": version.app_version(), "code": version.code_version(), "ffmpeg": config.bundled_ffmpeg()}))
"""


def smoke_test(out: Path) -> None:
    """Lance le runtime construit : imports (dont les dépendances Windows), version, ffmpeg avec NVENC."""
    python = out / "python" / "python.exe"
    # Réglages dans un dossier jetable : le code installé créerait sinon %APPDATA%\iRacingRetro\config.toml
    # sur la machine qui construit, sans reprendre l'ancien config.toml du dépôt.
    with tempfile.TemporaryDirectory(prefix="iretro-reglages-") as settings:
        r = subprocess.run([str(python), "-c", SMOKE_TEST], capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "IRETRO_CONFIG_DIR": settings})
    if r.returncode != 0:
        raise BuildError(f"Le Python embarqué ne démarre pas correctement :\n{r.stdout}{r.stderr}")
    print(f"Runtime vérifié : {r.stdout.strip()}")
    encoders = subprocess.run([str(out / "ffmpeg" / "ffmpeg.exe"), "-hide_banner", "-encoders"],
                              capture_output=True, text=True, check=True).stdout
    if "hevc_nvenc" not in encoders:
        raise BuildError("Le ffmpeg livré n'a pas l'encodeur hevc_nvenc (compression sur la carte NVIDIA).")


def git_commit() -> str | None:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        r = subprocess.run(["git", "-C", str(REPO_DIR), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def build(out: Path, cache: Path, version: str, commit: str | None) -> None:
    check_builder()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    python = build_python(out, cache)
    build_code(out, version, commit)
    build_ffmpeg(out, cache)
    compile_all(python, out)
    smoke_test(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Construit le runtime de l'appli installée (Python, iretro, ffmpeg).")
    p.add_argument("--out", type=Path, default=REPO_DIR / "app" / "build" / "runtime", help="dossier produit (remplacé)")
    p.add_argument("--cache", type=Path, default=REPO_DIR / "app" / "build" / "cache", help="téléchargements gardés")
    p.add_argument("--version", default=None, help="version de l'appli (défaut : celle de app/package.json)")
    a = p.parse_args(argv)
    try:
        build(a.out, a.cache, a.version or app_version(), git_commit())
    except (BuildError, subprocess.CalledProcessError, OSError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
