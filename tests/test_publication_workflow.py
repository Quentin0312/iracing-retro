"""Publication d'une version (.github/workflows/publication.yml) : ses deux scripts, lancés tels quels sur un petit
dépôt, avec un faux `gh`. Le 31/12, une erreur de GitHub a laissé l'étiquette d'une version jamais sortie : la
relancer répondait « rien à publier »."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "publication.yml"

FAUX_GH = """
gh() {
  echo "$*" >> "$GH_LOG"
  case "$1 $2" in
    "release view") [ -n "$GH_LAST" ] && echo "$GH_LAST" ;;
    "release create") [ "$(grep -c '^release create' "$GH_LOG")" -gt "$GH_FAILURES" ] ;;
  esac
}
sleep() { :; }
"""


def _bash() -> str | None:
    """Le bash dont se sert GitHub : sous Windows, celui de Git (l'autre ouvre WSL)."""
    if sys.platform != "win32":
        return shutil.which("bash")
    dossiers = Path(shutil.which("git") or "git").parents
    return next((str(d / "bin" / "bash.exe") for d in dossiers if (d / "bin" / "bash.exe").is_file()), None)


BASH = _bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="bash absent")


@pytest.fixture
def lancer(tmp_path):
    """Lance le script d'une étape comme GitHub ; rend le résultat, les sorties de l'étape et les appels à `gh`."""
    etapes = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["publish"]["steps"]

    def lance(etape: str, dossier: Path, **env: str):
        script, sorties, appels = tmp_path / "etape.sh", tmp_path / "sorties", tmp_path / "appels"
        script.write_text(FAUX_GH + next(e["run"] for e in etapes if e.get("name") == etape),
                          encoding="utf-8", newline="\n")
        sorties.write_text("", encoding="utf-8")
        appels.write_text("", encoding="utf-8")
        fini = subprocess.run(
            [BASH, "--noprofile", "--norc", "-e", "-o", "pipefail", str(script)], cwd=dossier,
            capture_output=True, encoding="utf-8", errors="replace", timeout=60,
            env={**os.environ, "GITHUB_OUTPUT": str(sorties), "GH_LOG": str(appels), "GH_LAST": "",
                 "GH_FAILURES": "0", **env})
        return (fini, dict(ligne.split("=", 1) for ligne in sorties.read_text(encoding="utf-8").splitlines()),
                appels.read_text(encoding="utf-8").splitlines())

    return lance


@pytest.fixture
def depot(tmp_path, monkeypatch):
    """Un dépôt où chaque commit change un fichier et porte l'étiquette de sa version (v0.1.1, v0.1.2…)."""
    racine = tmp_path / "depot"
    (tmp_path / "gitconfig").write_text("[user]\nname = essai\nemail = essai@example.invalid\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def git(*args: str):
        subprocess.run(["git", *args], cwd=racine, check=True, capture_output=True, timeout=60)

    def cree(fichiers: list[str], tete: int) -> Path:
        (racine / "app").mkdir(parents=True)
        (racine / "app" / "package.json").write_text('{"version": "0.1.0"}', encoding="utf-8")
        git("init", "-q")
        for numero, fichier in enumerate(fichiers, start=1):
            (racine / fichier).parent.mkdir(exist_ok=True)
            (racine / fichier).write_text(fichier, encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", fichier)
            git("tag", f"v0.1.{numero}")
        git("checkout", "-q", f"v0.1.{tete}")
        return racine

    return cree


@pytest.mark.parametrize("fichiers, sortie, tete, publie", [
    pytest.param(["a.py", "b.py"], 1, 2, True, id="publication_ratee_puis_relancee"),
    pytest.param(["a.py", "b.py", "docs/c.md"], 1, 3, True, id="documentation_apres_une_publication_ratee"),
    pytest.param(["a.py", "b.py"], 2, 2, False, id="deja_sortie"),
    pytest.param(["a.py", "b.py", "c.py"], 3, 2, False, id="plus_recente_deja_sortie"),
    pytest.param(["a.py", "docs/b.md"], 1, 2, False, id="documentation_seule"),
])
def test_quand_une_version_se_publie(depot, lancer, fichiers, sortie, tete, publie):
    fini, sorties, _ = lancer("Version", depot(fichiers, tete), GH_LAST=f"v0.1.{sortie}")
    assert fini.returncode == 0, fini.stderr
    assert (sorties["version"], sorties["last"]) == (f"0.1.{tete}", f"v0.1.{sortie}")
    assert (sorties.get("skip") != "true") == publie, fini.stdout


def test_sans_reponse_de_github_la_publication_echoue_au_lieu_de_se_dire_faite(depot, lancer):
    fini, sorties, _ = lancer("Version", depot(["a.py", "b.py"], 2))
    assert fini.returncode != 0
    assert "skip" not in sorties


@pytest.mark.parametrize("pannes, essais, reussie", [(0, 1, True), (1, 2, True), (3, 3, False)])
def test_une_erreur_de_github_se_retente(tmp_path, lancer, pannes, essais, reussie):
    fini, _, appels = lancer("Release GitHub", tmp_path, GH_FAILURES=str(pannes), VERSION="0.1.3", LAST="v0.1.1",
                             SHA="abc")
    assert (fini.returncode == 0) == reussie
    assert len(appels) == essais
    for appel in appels:
        assert appel.startswith("release create v0.1.3 --target abc") and appel.endswith("latest.yml")
        assert "--notes-start-tag v0.1.1 " in appel  # les notes reprennent aussi ce qu'une version ratée portait
