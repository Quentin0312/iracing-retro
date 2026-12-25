"""Envoyer une belle action (iretro/share.py) : extrait léger, lisible partout, dans le presse-papiers."""
import json
import shutil
import subprocess
import sys

import pytest

from iretro import share
from iretro.ffmpeg import trouver_outils

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent")

MOMENT = {"id": "c/e01", "track": "Oulton Park", "date": "2026-12-19T20:41:00",
          "video": {"path": "courses/c/course_entiere.mp4", "start_s": 2.0, "end_s": 5.0}}


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "courses" / "c"
    folder.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=8", "-f", "lavfi",
                    "-i", "sine=d=8", "-c:v", "libx265", "-x265-params", "log-level=none", "-preset", "ultrafast", "-c:a", "aac",
                    str(folder / "course_entiere.mp4")], check=True)
    return tmp_path


def codecs(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,height", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    return [(s["codec_name"], s.get("height")) for s in json.loads(r.stdout)["streams"]]


@needs_ffmpeg
def test_l_extrait_de_la_page_lisible_partout_et_seul_dans_son_dossier(root, monkeypatch):
    monkeypatch.setattr(share.moments_view, "find", lambda _, moment_id: {**MOMENT, "id": moment_id})
    copied = []
    first = share.share(root, {"id": "c/e01"}, copy=copied.append)
    assert first["file"] == "Oulton Park 2026-12-19 20h41.mp4" and first["size_bytes"] <= share.MAX_BYTES
    assert codecs(copied[0]) == [("h264", 360), ("aac", None)], "jamais agrandi"
    assert trouver_outils(None, "x264", False).sonder(copied[0])["duree"] == pytest.approx(3.0, abs=0.1)
    share.share(root, {"id": "c/e02"}, copy=copied.append)
    assert list((root / share.FOLDER).iterdir()) == [copied[1]]


@needs_ffmpeg
def test_trop_lourd_l_extrait_est_refait_plus_leger(root, monkeypatch):
    monkeypatch.setattr(share, "MAX_BYTES", 400_000)          # l'encodeur part d'un débit bien trop haut
    clip = share.make_clip(root, MOMENT, trouver_outils(None, "x264", False))
    assert clip.stat().st_size <= 400_000


@needs_ffmpeg
def test_une_video_illisible_ne_laisse_rien(root):
    (root / MOMENT["video"]["path"]).write_bytes(b"fichier abim\xc3\xa9")
    with pytest.raises(share.ShareError, match="ne se lit pas"):
        share.make_clip(root, MOMENT, trouver_outils(None, "x264", False))
    assert not list((root / share.FOLDER).iterdir())


def test_le_debit_fait_tenir_l_extrait_dans_la_taille():
    for seconds in (5, 12, 25, 60):
        assert (share.video_bps(seconds) + share.AUDIO_BPS) * seconds / 8 <= share.MAX_BYTES
    assert share.video_bps(5) == share.MAX_VIDEO_BPS


def test_le_nom_du_fichier_convient_a_windows():
    assert share.file_name({"track": 'Spa: "Francorchamps"/GP', "date": None}) == "Spa FrancorchampsGP.mp4"


@pytest.mark.windows
def test_le_fichier_se_colle_comme_depuis_l_explorateur(tmp_path):
    clip = tmp_path / "Été à l'est 2026-12-19 20h41.mp4"
    clip.write_bytes(b"video")
    share.copy_file(clip)
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command",
                        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; (Get-Clipboard -Format FileDropList).FullName"],
                       capture_output=True, text=True, encoding="utf-8", check=True)
    assert r.stdout.strip().lstrip("\ufeff").endswith(clip.name)


@pytest.mark.skipif(sys.platform == "win32", reason="hors de Windows seulement")
def test_hors_de_windows_la_copie_le_dit(tmp_path):
    with pytest.raises(share.ShareError, match="Windows"):
        share.copy_file(tmp_path / "clip.mp4")
