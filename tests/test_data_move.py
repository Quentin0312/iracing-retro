"""Déplacement du dossier des données (iretro.data_move), sur des dossiers temporaires : même disque,
autre disque (simulé), refus, annulation, et coupure nette à chaque opération sur les fichiers."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from iretro import batch_state, data_move
from iretro import config as cf
from iretro.data_move import MARKER, Mover, MoveError, recover

FILES = {"courses/a/course.json": b"{}", "courses/a/video.mp4": bytes(range(256)) * 400, "courses/a/clips/c01.mp4": b"clip",
         "lot/etat.json": b"{\"x\": 1}", "etat/vide.txt": b"", "logs/serveur.log": b"journal\n"}


def content(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and p.name not in (MARKER, batch_state.LOCK_NAME)}


def make_place(tmp_path, monkeypatch):
    """(ancien dossier rempli, dossier choisi), avec un config.toml à lui qui désigne l'ancien."""
    for var in cf.VARIABLES:
        monkeypatch.delenv(var, raising=False)
    source, chosen = tmp_path / "disque1" / "iRacingRetro", tmp_path / "disque2"
    for rel, data in FILES.items():
        (source / rel).parent.mkdir(parents=True, exist_ok=True)
        (source / rel).write_bytes(data)
        os.utime(source / rel, (1_700_000_000, 1_700_000_000))
    chosen.mkdir(parents=True)
    settings = tmp_path / "reglages" / "config.toml"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"# commentaire gardé\n[dossiers]\nsorties = '{source}'\n", encoding="utf-8")
    monkeypatch.setenv("IRETRO_CONFIG", str(settings))
    return source, chosen


@pytest.fixture()
def place(tmp_path, monkeypatch):
    return make_place(tmp_path, monkeypatch)


def other_disk(monkeypatch):
    monkeypatch.setattr(data_move, "_same_disk", lambda a, b: False)
    monkeypatch.setattr(data_move, "MARGIN_BYTES", 0)


def moved(source: Path, chosen: Path) -> None:
    target = chosen / "iRacingRetro"
    assert cf.config().sorties == target
    assert content(target) == FILES and not source.exists()
    assert not (target / MARKER).exists() and not (target / "lot" / batch_state.LOCK_NAME).exists()
    assert not data_move.note_path().exists()


def untouched(source: Path, chosen: Path) -> None:
    assert cf.config().sorties == source and content(source) == FILES
    assert not (chosen / "iRacingRetro").exists() and not data_move.note_path().exists()
    assert batch_state.read_lock(source / "lot") is None


@pytest.mark.parametrize("same_disk", [True, False])
def test_tout_est_deplace_et_l_ancien_dossier_disparait(place, monkeypatch, same_disk):
    source, chosen = place
    calls = []
    if not same_disk:
        other_disk(monkeypatch)
    mover = Mover(lambda: calls.append("release"), lambda root: calls.append(root))
    plan = mover.start(source, str(chosen))
    assert plan.same_disk is same_disk and plan.size_bytes == sum(map(len, FILES.values()))
    mover.wait(30)
    assert mover.error is None and mover.state() is None
    moved(source, chosen)
    assert calls == ["release", chosen / "iRacingRetro"]
    assert (chosen / "iRacingRetro/courses/a/course.json").stat().st_mtime == 1_700_000_000
    assert "commentaire gardé" in cf.config().fichier.read_text(encoding="utf-8")


def test_dossier_refuse(place, monkeypatch, tmp_path):
    source, chosen = place
    mover = Mover()
    with pytest.raises(MoveError, match="déjà dans"):
        mover.plan(source, str(source.parent))
    with pytest.raises(MoveError, match="en dehors"):
        mover.plan(source, str(source / "courses"))
    with pytest.raises(MoveError, match="n'existe pas"):
        mover.plan(source, str(tmp_path / "absent"))
    with pytest.raises(MoveError, match="chemin complet"):
        mover.plan(source, "relatif")
    (chosen / "iRacingRetro").mkdir()
    mover.plan(source, str(chosen))                       # vide : accepté
    (chosen / "iRacingRetro" / "autre.txt").write_text("à moi")
    with pytest.raises(MoveError, match="déjà des fichiers"):
        mover.plan(source, str(chosen))


def test_pas_assez_de_place(place, monkeypatch):
    source, chosen = place
    monkeypatch.setattr(data_move, "_same_disk", lambda a, b: False)
    monkeypatch.setattr(data_move.shutil, "disk_usage", lambda p: type("U", (), {"free": 10})())
    with pytest.raises(MoveError, match="Pas assez de place"):
        Mover().start(source, str(chosen))
    untouched(source, chosen)


def test_jamais_pendant_une_analyse_ni_un_reglage_a_remettre(place):
    source, chosen = place
    with batch_state.Lock(source / "lot"):
        with pytest.raises(MoveError, match="analyse est en cours"):
            Mover().start(source, str(chosen))
    (source / "etat" / "lanceur-son.py").write_text("")
    with pytest.raises(MoveError, match="remis en place"):
        Mover().start(source, str(chosen))
    (source / "etat" / "lanceur-son.py").unlink()
    untouched(source, chosen)


def test_aucune_analyse_ne_demarre_pendant_la_copie(place, monkeypatch):
    source, chosen = place
    other_disk(monkeypatch)
    seen, copy = [], data_move._copy

    def spy(a, b, tick):
        seen.append(batch_state.read_lock(source / "lot") is not None)
        return copy(a, b, tick)
    monkeypatch.setattr(data_move, "_copy", spy)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert seen and all(seen)
    moved(source, chosen)


def test_annuler_efface_la_copie(place, monkeypatch):
    source, chosen = place
    other_disk(monkeypatch)
    mover, copy = Mover(), data_move._copy

    def slow(a, b, tick):
        mover.cancel()
        return copy(a, b, tick)
    monkeypatch.setattr(data_move, "_copy", slow)
    mover.start(source, str(chosen))
    mover.wait(30)
    assert mover.error is None
    untouched(source, chosen)


@pytest.mark.parametrize("broken, message", [("copy", "abîmée"), ("full", "plein"), ("settings", "refusé")])
def test_un_echec_ne_change_rien(place, monkeypatch, broken, message):
    source, chosen = place
    other_disk(monkeypatch)
    copy = data_move._copy
    if broken == "copy":
        def bad(a, b, tick):
            digest = copy(a, b, tick)
            if b.name == "video.mp4":
                b.write_bytes(b"\0" * b.stat().st_size)
            return digest
        monkeypatch.setattr(data_move, "_copy", bad)
    elif broken == "full":
        def full(a, b, tick):
            raise OSError(28, "No space left on device")
        monkeypatch.setattr(data_move, "_copy", full)
    else:
        def refuse(*a):
            raise cf.ErreurConfig("refusé")
        monkeypatch.setattr(data_move, "write_setting", refuse)
    calls = []
    mover = Mover(lambda: calls.append("release"), lambda root: calls.append(root))
    mover.start(source, str(chosen))
    mover.wait(30)
    assert message in mover.error
    assert calls in ([], ["release", source])
    untouched(source, chosen)


def test_reglage_pas_ecrit_sur_le_meme_disque_le_dossier_revient(place, monkeypatch):
    source, chosen = place

    def refuse(*a):
        raise cf.ErreurConfig("refusé")
    monkeypatch.setattr(data_move, "write_setting", refuse)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert "refusé" in mover.error
    untouched(source, chosen)


@pytest.mark.parametrize("same_disk", [True, False])
def test_fichiers_occupes_un_instant(place, monkeypatch, same_disk):
    """Sous Windows, un antivirus ou une lecture en cours refuse un accès pendant quelques millisecondes :
    ici, chaque opération est refusée la première fois, et le déplacement va quand même au bout."""
    source, chosen = place
    if not same_disk:
        other_disk(monkeypatch)
    refused = set()

    def busy_once(name, real):
        def call(path, *a, **k):
            # Le verrou d'un déplacement refusé : rien ne commence. Un fichier absent n'est jamais occupé.
            if (name, str(path)) not in refused and Path(path).name != data_move.BUSY_NAME and os.path.exists(path):
                refused.add((name, str(path)))
                raise PermissionError(13, "fichier occupé", str(path))
            return real(path, *a, **k)
        return call
    for name in ("rename", "unlink"):
        monkeypatch.setattr(os, name, busy_once(name, getattr(os, name)))
    replace = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: busy_once("replace", lambda _: replace(a, b))(b))
    monkeypatch.setattr(data_move, "open", busy_once("open", open), raising=False)
    monkeypatch.setattr(data_move.shutil, "copystat", busy_once("copystat", data_move.shutil.copystat))
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(60)
    assert mover.error is None
    assert {name for name, _ in refused} == ({"rename", "unlink", "replace"} if same_disk else
                                             {"unlink", "replace", "open", "copystat"})
    moved(source, chosen)


@pytest.mark.parametrize("same_disk", [True, False])
def test_reglages_toujours_occupes_rien_ne_change(place, monkeypatch, same_disk):
    source, chosen = place
    if not same_disk:
        other_disk(monkeypatch)
    replace = os.replace

    def refuse(a, b):
        if Path(b).name == "config.toml":
            raise PermissionError(13, "fichier occupé", str(b))
        return replace(a, b)
    monkeypatch.setattr(os, "replace", refuse)
    monkeypatch.setattr("iretro.formats.core.REPLACE_FOR_S", 0.1)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert "Réglage pas enregistré" in mover.error
    untouched(source, chosen)


@pytest.mark.parametrize("same_disk", [True, False])
def test_reglage_ecrit_mais_illisible_la_reprise_finit(place, monkeypatch, same_disk):
    """On ne sait plus quel dossier est le bon : rien n'est renommé ni effacé, et le démarrage suivant finit."""
    source, chosen = place
    if not same_disk:
        other_disk(monkeypatch)
    write, in_use, served = data_move.write_setting, data_move._in_use, []

    def unreadable(*a):
        raise PermissionError(13, "fichier occupé")

    def write_then_lock(*a):
        write(*a)
        monkeypatch.setattr(data_move, "_in_use", unreadable)
        unreadable()
    monkeypatch.setattr(data_move, "write_setting", write_then_lock)
    mover = Mover(attach=served.append)
    mover.start(source, str(chosen))
    mover.wait(30)
    target = chosen / "iRacingRetro"
    assert mover.error and content(served[-1]) == FILES and content(target) == FILES
    assert batch_state.read_lock(served[-1] / "lot") is None     # une analyse peut repartir
    monkeypatch.setattr(data_move, "_in_use", in_use)
    recover(lambda m: None)
    moved(source, chosen)


def test_ancien_dossier_recree_pendant_le_renommage(place, monkeypatch):
    """Une analyse lancée à cet instant recrée l'ancien dossier, vide : l'appli sert quand même le nouveau."""
    source, chosen = place
    switch, served = data_move._switch, []

    def recreate(target):
        (source / "lot").mkdir(parents=True)
        switch(target)
    monkeypatch.setattr(data_move, "_switch", recreate)
    mover = Mover(attach=served.append)
    mover.start(source, str(chosen))
    mover.wait(30)
    assert mover.error is None and served == [chosen / "iRacingRetro"]
    moved(source, chosen)


def test_pas_de_nouveau_deplacement_avant_la_fin_du_precedent(place, tmp_path):
    """Sa note dit où sont les données : un autre déplacement l'écraserait."""
    source, chosen = place
    data_move._write_note(data_move.Plan(source, tmp_path / "ailleurs", 0, True), "rename")
    note = data_move.note_path().read_bytes()
    mover = Mover()
    with pytest.raises(MoveError, match="redémarre"):
        mover.start(source, str(chosen))
    assert not mover.active and data_move.note_path().read_bytes() == note
    recover(lambda m: None)
    untouched(source, chosen)
    mover.start(source, str(chosen))
    mover.wait(30)
    moved(source, chosen)


def test_un_fichier_change_pendant_la_copie_est_recopie(place, monkeypatch):
    source, chosen = place
    other_disk(monkeypatch)
    copy, done = data_move._copy, []

    def spy(a, b, tick):
        digest = copy(a, b, tick)
        if not done and a.name == "serveur.log":
            done.append(1)
            a.write_bytes(b"journal\nune ligne de plus\n")
        return digest
    monkeypatch.setattr(data_move, "_copy", spy)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert mover.error is None and not source.exists()
    assert (chosen / "iRacingRetro/logs/serveur.log").read_bytes() == b"journal\nune ligne de plus\n"


def _crash_after(events: int, source: Path, chosen: Path) -> int:
    """Déplace dans un processus à part, tué net à la `events`-ième opération sur les fichiers.
    Rend son code : 9 s'il a été tué, 0 s'il a fini avant."""
    pid = os.fork()
    if pid:
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    try:
        left = [events]

        def hook(event, args):
            if event in ("open", "os.rename", "os.remove", "os.rmdir", "os.mkdir", "os.utime"):
                left[0] -= 1
                if left[0] < 0:
                    os._exit(9)
        mover = Mover()
        sys.addaudithook(hook)
        mover.start(source, str(chosen))
        mover.wait(30)
        os._exit(0 if mover.error is None else 1)
    except BaseException:  # noqa: BLE001
        os._exit(2)


@pytest.mark.skipif(not hasattr(os, "fork"), reason="os.fork absent : la logique testée est la même sous Windows")
@pytest.mark.parametrize("same_disk", [True, False])
def test_coupure_a_n_importe_quel_moment(tmp_path, monkeypatch, same_disk):
    """Tué avant chaque opération, l'une après l'autre : un dossier complet existe toujours, le serveur
    suivant le retrouve, et il ne reste ni copie partielle ni note."""
    if not same_disk:
        other_disk(monkeypatch)
    outcomes = set()
    for n in range(1000):
        source, chosen = make_place(tmp_path / str(n), monkeypatch)
        code = _crash_after(n, source, chosen)
        assert code in (0, 9), n
        cf._cache.clear()
        target = chosen / "iRacingRetro"
        if not same_disk:       # même avant la reprise, le réglage désigne un dossier complet
            assert content(cf.config().sorties) == FILES, n
        said = []
        recover(said.append)
        cf._cache.clear()
        assert not any("impossible" in m for m in said), (n, said)
        assert not data_move.note_path().exists(), n
        used = cf.config().sorties
        assert used in (source, target) and content(used) == FILES, n
        other = target if used == source else source
        assert not content(other) if other.exists() else True, n
        assert not (used / MARKER).exists(), n
        assert batch_state.read_lock(used / "lot") is None, n
        outcomes.add(used == target)
        if code == 0:
            break
    else:
        pytest.fail("jamais fini")
    assert outcomes == {True, False} and n > 10


def test_reprise_garde_ce_qui_a_ete_ecrit_apres_dans_l_ancien_dossier(place):
    source, chosen = place
    target = chosen / "iRacingRetro"
    data_move.shutil.copytree(source, target)
    cf.write_setting("dossiers", "sorties", str(target))
    data_move.note_path().write_text(json.dumps({"phase": "copy", "source": str(source), "target": str(target),
                                                 "at_ns": time.time_ns(), "pid": 1}))
    time.sleep(0.02)
    (source / "nouveau.txt").write_text("écrit après", encoding="utf-8")
    recover(lambda m: None)
    assert content(source) == {"nouveau.txt": "écrit après".encode()} and content(target) == FILES


def test_un_second_serveur_ne_touche_pas_a_un_deplacement_en_cours(place, monkeypatch):
    source, chosen = place
    other_disk(monkeypatch)
    said, real = [], data_move._hash

    def spy(path, tick):
        if not said:
            recover(said.append)             # un autre serveur démarre pendant le contrôle de la copie
        return real(path, tick)
    monkeypatch.setattr(data_move, "_hash", spy)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert mover.error is None and "en cours" in said[0]
    moved(source, chosen)
    assert not data_move.note_path().with_name(data_move.BUSY_NAME).exists()


def test_un_dossier_rempli_par_un_autre_n_est_pas_pris_pour_le_renommage(place):
    source, chosen = place
    target = chosen / "iRacingRetro"
    data_move._write_note(data_move.Plan(source, target, 0, True), "rename")
    target.mkdir()
    (target / "autre.txt").write_text("pas à nous", encoding="utf-8")
    recover(lambda m: None)
    assert cf.config().sorties == source and content(source) == FILES
    assert content(target) == {"autre.txt": "pas à nous".encode()} and not data_move.note_path().exists()


def test_dossier_choisi_pris_au_dernier_moment(place, monkeypatch):
    """Le dossier vide ne se retire pas : refusé, sans laisser de note."""
    source, chosen = place
    target = chosen / "iRacingRetro"
    target.mkdir()
    real = data_move._write_note

    def filled(plan, phase):
        real(plan, phase)
        (target / "autre.txt").write_text("x")
    monkeypatch.setattr(data_move, "_write_note", filled)
    mover = Mover()
    mover.start(source, str(chosen))
    mover.wait(30)
    assert mover.error and cf.config().sorties == source and content(source) == FILES
    assert not data_move.note_path().exists()


def test_un_fichier_absent_du_nouveau_dossier_n_est_jamais_supprime(tmp_path):
    source, target = tmp_path / "a", tmp_path / "b"
    source.mkdir()
    target.mkdir()
    (source / "video.mp4").write_bytes(b"x")
    assert data_move._empty_old(source, target, lambda rel, stat: True) == ["video.mp4"]
    assert (source / "video.mp4").exists()


def test_le_lot_finit_un_deplacement_coupe_avant_de_lire_les_donnees(place):
    """Coupure entre le renommage et l'écriture du réglage : sans reprise, le lot lancé la nuit
    repartirait dans l'ancien dossier, vide."""
    source, chosen = place
    target = chosen / "iRacingRetro"
    data_move._write_note(data_move.Plan(source, target, 0, True), "rename")
    (source / "lot" / "etat.json").write_text(json.dumps({"replays": {"course-connue.rpy": {"statut": "fait"}}}))
    os.rename(source, target)
    r = subprocess.run([sys.executable, "-m", "iretro.lot", "--etat"], capture_output=True, text=True, encoding="utf-8",
                       cwd=Path(__file__).resolve().parents[1], env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "course-connue" in r.stdout and not source.exists()
    cf._cache.clear()
    assert cf.config().sorties == target and not data_move.note_path().exists()
