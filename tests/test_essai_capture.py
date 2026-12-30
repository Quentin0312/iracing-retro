"""Le programme de l'essai réel (`tests/essai_capture.py`) : ce qui s'en vérifie sans iRacing."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

import iretro
from tests import essai_capture as essai


def test_ce_qui_a_change_dit_en_toutes_lettres():
    before = {"écrans": ["1280x1024 en 0,0"], "app.ini": ["[Video]", "fullScreen=1", "width=800"]}
    after = {"écrans": ["1280x1024 en 0,0", "1920x1080 en 1280,0"], "app.ini": ["[Video]", "fullScreen=0", "width=800"]}
    assert essai.differences(before, before) == []
    assert essai.differences(before, after) == ["écrans : rien avant, 1920x1080 en 1280,0 après",
                                                "app.ini : fullScreen=1 avant, fullScreen=0 après"]


def test_journal_d_un_filmage():
    good = "\n".join(f"[21:00:0{i}] Avant{words}après" for i, (wanted, words, _what) in enumerate(essai.JOURNAL) if wanted)
    assert all(ok for ok, _ in essai.journal_checks(good))
    assert [ok for ok, _ in essai.journal_checks("")] == [not wanted for wanted, _, _ in essai.JOURNAL]
    bad = essai.journal_checks(good + "\n[21:10:00] Attention : la course entière n'a pas été filmée en entier.")
    assert bad[-1] == (False, "rien d'anormal au journal ; Attention : la course entière n'a pas été filmée en entier.")


def test_mots_cherches_ecrits_par_la_chaine():
    """Un message reformulé ferait échouer l'essai sur le PC, ou pire, ne plus rien vérifier."""
    code = "\n".join(p.read_text(encoding="utf-8") for p in Path(iretro.__file__).parent.rglob("*.py"))
    assert [words for _wanted, words, _what in essai.JOURNAL if words not in code] == []


@pytest.mark.windows
def test_etat_du_pc_relu_a_l_identique(monkeypatch):
    monkeypatch.setattr(essai.fermeture, "sim_ouvert", lambda: False)      # d'autres tests ouvrent un faux jeu au même moment
    first = essai.snapshot()
    assert essai.differences(first, essai.snapshot()) == [] and first["écrans"] and "simulateur" in first


@pytest.mark.windows
def test_chaine_tuee_seule(tmp_path, monkeypatch):
    monkeypatch.setattr(essai, "OUT", tmp_path)
    monkeypatch.setattr(essai, "RETRO", [sys.executable, "-u", "-c", "import time; print('filme', flush=True); time.sleep(120)"])
    chain = essai.Chain("a.rpy", "journal")
    assert essai.wait(lambda: "filme" in chain.journal, 20) and chain.running
    chain.kill()
    assert essai.wait(lambda: not chain.running, 10)
