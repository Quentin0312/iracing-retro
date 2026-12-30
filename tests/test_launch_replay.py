import os
import time

from iretro import launch_replay as lr

A, B = "course A.rpy", "course B.rpy"


def page(*files):
    nodes = [("Replays", "Hyperlink"), ("Search", "Edit")]
    for f in files:
        nodes += [(f, "DataItem"), (f, "Group"), ("Race", "DataItem"), ("\ue01eLaunch", "DataItem"),
                  ("\ue01eLaunch", "Hyperlink")]
    return nodes + [("Next Page", "Button")]


def test_launch_de_la_bonne_ligne():
    nodes = page(A, B)
    i, j = lr.find_launch_index(nodes, A), lr.find_launch_index(nodes, B)
    assert nodes[i][1] == nodes[j][1] == "Hyperlink" and i < j
    assert nodes[i - 3][0] == A and nodes[j - 3][0] == B


def test_caractere_icone_et_casse_ignores():
    assert lr.find_launch_index([(A, "DataItem"), ("\ue01eLaunch", "Hyperlink")], A.upper()) == 1


def test_ne_deborde_pas_sur_la_ligne_suivante():
    nodes = [(A, "DataItem"), ("Race", "Text"), (B, "DataItem"), ("Launch", "Hyperlink")]
    assert lr.find_launch_index(nodes, A) is None
    assert lr.find_launch_index(nodes, B) == 3


def test_replay_absent():
    assert lr.find_launch_index(page(A), "autre.rpy") is None


def test_application_dans_une_autre_langue():
    """iRacing prend la langue choisie dans le jeu : l'icône du lien et l'adresse de la page, elles, ne changent pas."""
    nodes = [("Actualités", "Hyperlink"), ("Wiederholungen", "Hyperlink"), ("Suche", "Edit"), (A, "DataItem"),
             ("\ue020Löschen", "Hyperlink"), ("\ue01eStarten", "Hyperlink")]

    class App:
        def value(self, i):
            return ["https://x.com/news/replays-of-the-week", "https://x.com/web/racing/replays"][i]
    assert lr.find_launch_index(nodes, A) == 5
    assert lr.find_replays_link(App(), nodes) == 1 and lr.find_replays_link(App(), nodes[:1]) is None
    assert lr.find_search_box(nodes) == 2 and lr.find_search_box([*nodes, ("Name", "Edit")]) is None


def test_libelles():
    nodes = page(A)
    assert nodes[lr.find_by_label(nodes, lr.NEXT_PAGE_LABELS, "Button")][0] == "Next Page"
    assert lr.find_by_label(nodes, lr.SEARCH_LABELS, "Edit") == 1


def test_replay_le_plus_recent(tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path))
    old, new = tmp_path / "vieux.rpy", tmp_path / "recent.rpy"
    old.write_bytes(b""), new.write_bytes(b"")
    t = time.time()  # noqa: TID251
    os.utime(old, (t - 100, t - 100))
    assert lr.resolve_replay(None) == "recent.rpy"
    assert lr.resolve_replay(r"C:\x\course.rpy".replace("\\", "/")) == "course.rpy"
    assert lr.resolve_replay("course") == "course.rpy"


def test_aucun_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path / "absent"))
    assert lr.resolve_replay(None) is None


def test_nom_partiel(tmp_path, monkeypatch):
    import os
    from iretro import launch_replay as lr
    for i, n in enumerate(["rf_1600_oulton_park8.rpy", "rf_1600_oulton_park1.rpy", "autre.rpy"]):
        f = tmp_path / n
        f.write_bytes(b"")
        os.utime(f, (1000 + i, 1000 + i))
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path))
    assert lr.resolve_replay("oulton_park8.rpy") == "rf_1600_oulton_park8.rpy"
    assert lr.resolve_replay("oulton_park8") == "rf_1600_oulton_park8.rpy"
    assert lr.resolve_replay("autre") == "autre.rpy"
    assert lr.resolve_replay("inconnu.rpy") == "inconnu.rpy"
