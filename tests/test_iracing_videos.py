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


def test_capture_tuee_retrouvee_apres_coup(tmp_path):
    # Lot arrêté net en pleine capture : personne n'a pris de photo du dossier avant. Celle qu'on
    # aurait prise au début de l'étape (`snapshot_at`) retrouve la vidéo commencée depuis.
    vieille, partielle = tmp_path / "vieille.mp4", tmp_path / "partielle.mp4"
    vieille.write_bytes(b"x")
    partielle.write_bytes(b"")             # iRacing écrit encore : 0 octet vu de l'Explorateur
    os.utime(vieille, (1_000, 1_000))
    os.utime(partielle, (3_000, 3_000))
    if os.name == "nt":                    # l'heure de création ne se règle pas : on s'en passe
        return
    avant = videos.snapshot_at(tmp_path, 2_000)
    assert list(avant) == [vieille]
    assert videos.new_files(tmp_path, avant) == [partielle]
    son = tmp_path / "course_entiere.wav"
    son.write_bytes(b"w")
    dit = []
    videos.discard_interrupted_capture(tmp_path, avant, [son], say=dit.append, reason="Capture d'un lot arrêté net")
    assert vieille.exists() and not partielle.exists() and not son.exists()
    assert dit == ["  Capture d'un lot arrêté net : vidéo et son partiels supprimés."]
