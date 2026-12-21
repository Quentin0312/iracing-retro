from iretro.filet import commande_python, texte_lanceur


def test_lanceur_court_et_executable():
    t = texte_lanceur("son_capture", ["--remettre"])
    compile(t, "lanceur.py", "exec")
    assert "from iretro.son_capture import main" in t and "main(['--remettre'])" in t


def test_commande_python():
    cmd = commande_python("fenetres_ui", ["--gardien", "12"])
    assert cmd[1] == "-c" and "main(['--gardien', '12'])" in cmd[2]
