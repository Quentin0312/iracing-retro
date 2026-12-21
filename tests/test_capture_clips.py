"""Capture des clips à part (iretro.capture_clips) : ce qu'elle écrit, sans iRacing."""
import json

import pytest

from iretro import capture_clips
from iretro.formats import CLIP_CAPTURES, FormatError, clip_captures
from .test_formats import validate

DETECTION = {"race": {"session_num": 2}, "player": {"car_number": "12"},
             "clips": [{"id": "c01", "start_s": 100.0, "end_s": 120.0, "duration_s": 20.0},
                       {"id": "c02", "start_s": 300.0, "end_s": 315.0, "duration_s": 15.0}]}


@pytest.fixture
def filme(monkeypatch):
    """Fausse capture d'un clip : ce qu'iRacing aurait produit, sans le jeu."""
    def capture_clip(ir, clip, session_num, car_number, dest, say=print, son=None):
        assert (session_num, car_number) == (2, "12")
        return {"fichier": f"{clip['id']}.mp4", "debut_s": clip["start_s"] - 1.5, "synchro": "coupe"}
    monkeypatch.setattr(capture_clips, "capture_clip", capture_clip)


def test_captures_json_ecrit_par_son_format(tmp_path, filme):
    caps = capture_clips.capture_all(None, DETECTION, tmp_path, say=lambda *_: None)
    doc = json.loads((tmp_path / "captures.json").read_text(encoding="utf-8"))
    assert doc["format"] == "iretro.clip-captures" and doc["version"] == CLIP_CAPTURES.version
    validate(CLIP_CAPTURES, doc)
    assert clip_captures(tmp_path) == caps and set(caps) == {"c01", "c02"}


def test_clips_deja_filmes_gardes_ancien_fichier_relu(tmp_path, filme):
    ancien = {"c01": {"fichier": "c01.mp4", "debut_s": 98.0, "synchro": "estimee"}}   # 1.0, à la racine
    (tmp_path / "captures.json").write_text(json.dumps(ancien), encoding="utf-8")
    capture_clips.capture_all(None, DETECTION, tmp_path, only={"c02"}, say=lambda *_: None)
    caps = clip_captures(tmp_path)
    assert caps["c01"] == ancien["c01"] and caps["c02"]["debut_s"] == 298.5


def test_fichier_illisible_jamais_ecrase(tmp_path, filme):
    (tmp_path / "captures.json").write_text(json.dumps({"format": "iretro.clip-captures", "version": "9.0",
                                                        "clips": {}}), encoding="utf-8")
    with pytest.raises(FormatError):
        capture_clips.capture_all(None, DETECTION, tmp_path, say=lambda *_: None)
    assert json.loads((tmp_path / "captures.json").read_text(encoding="utf-8"))["version"] == "9.0"
