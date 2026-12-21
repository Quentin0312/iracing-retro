"""Fichiers vidéo de la capture d'iRacing (iretro.iracing.videos), sans iRacing."""
import os

from iretro.iracing import videos


def test_liste_et_nouveaux_fichiers(tmp_path):
    assert videos.snapshot(tmp_path / "absent") == {}
    ancienne = tmp_path / "ancienne.mp4"
    ancienne.write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("pas une vidéo")
    avant = videos.snapshot(tmp_path)
    assert list(avant) == [ancienne]
    b = tmp_path / "b.MKV"
    a = tmp_path / "a.mp4"
    b.write_bytes(b"y")
    a.write_bytes(b"z")
    os.utime(b, (1_000, 1_000))          # b plus ancienne que a, malgré l'ordre d'écriture
    os.utime(a, (2_000, 2_000))
    os.utime(ancienne, (500, 500))       # inchangée depuis la photo : pas « nouvelle »
    avant[ancienne] = 500
    assert videos.new_files(tmp_path, avant) == [b, a]


def test_rien_de_nouveau_avant_le_delai(tmp_path):
    (tmp_path / "ancienne.mp4").write_bytes(b"x")
    assert videos.wait_new_file(tmp_path, videos.snapshot(tmp_path), timeout=0.6) is None
