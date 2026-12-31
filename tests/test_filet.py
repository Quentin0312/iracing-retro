import json
from pathlib import Path

import pytest

from iretro.filet import commande_python, texte_lanceur


def test_lanceur_court_et_executable():
    t = texte_lanceur("son_capture", ["--remettre"])
    compile(t, "lanceur.py", "exec")
    assert "from iretro.son_capture import main" in t and "main(['--remettre'])" in t


def test_commande_python():
    cmd = commande_python("fenetres_ui", ["--gardien", "12"])
    assert cmd[1] == "-c" and "main(['--gardien', '12'])" in cmd[2]


def test_reponse_wmi():
    from iretro.filet import lire_reponse_wmi
    assert lire_reponse_wmi("0 4321\r\n") == 4321
    assert lire_reponse_wmi("avertissement\n0 12") == 12
    assert lire_reponse_wmi("9 0") is None          # accès refusé, chemin introuvable…
    assert lire_reponse_wmi("") is None


def test_demarrage_detache_wmi_puis_hors_du_job(monkeypatch):
    # Windows : WMI d'abord (le processus n'est ni dans le job ni dans l'arbre de l'appelant) ;
    # s'il échoue, détaché et hors du job ; si le job l'interdit, détaché quand même.
    import subprocess
    import types

    from iretro import filet
    monkeypatch.setattr(filet.sys, "platform", "win32")
    monkeypatch.setenv("IRETRO_ESSAI", "1")
    reponses, essais = iter(["0 4321", "9 0", "9 0"]), []

    def run(args, **k):
        assert k["timeout"] and "Win32_Process" in args[-1]
        assert k["env"]["IRETRO_DETACHE_CMD"] == subprocess.list2cmdline(["py", "-m", "iretro.lot"])
        env = json.loads(k["env"]["IRETRO_DETACHE_ENV"])        # l'environnement est redonné (IRETRO_*)
        assert "IRETRO_ESSAI=1" in env and not any(v.startswith("IRETRO_DETACHE") for v in env)
        return types.SimpleNamespace(stdout=next(reponses), stderr="")

    def popen(cmd, **k):
        essais.append(k["creationflags"])
        if k["creationflags"] & filet.BREAKAWAY and len(essais) > 1:
            raise PermissionError(5, "accès refusé")
        return types.SimpleNamespace(pid=99)

    lance = dict(cwd="C:/code", console=True, say=lambda m: None, run=run, popen=popen)
    assert filet.demarrer_detache(["py", "-m", "iretro.lot"], **lance) == 4321 and essais == []
    assert filet.demarrer_detache(["py", "-m", "iretro.lot"], **lance) == 99
    assert essais == [filet.NEW_GROUP | filet.NO_WINDOW | filet.BREAKAWAY]   # console cachée, jamais de fenêtre
    assert filet.demarrer_detache(["py", "-m", "iretro.lot"], **lance) == 99
    assert essais[1:] == [filet.NEW_GROUP | filet.NO_WINDOW | filet.BREAKAWAY, filet.NEW_GROUP | filet.NO_WINDOW]


def test_un_processus_detache_survit_a_celui_qui_l_a_lance(tmp_path):
    # Le lanceur s'arrête aussitôt (comme une session de Claude qui se termine) : le processus
    # détaché continue et finit son travail. Sous Windows, c'est le vrai chemin WMI.
    import subprocess
    import sys
    import time
    racine = Path(__file__).resolve().parent.parent
    fini = tmp_path / "fini.txt"
    enfant = (f"import os, time, pathlib; time.sleep(2); "
              f"pathlib.Path({str(fini)!r}).write_text(os.environ.get('IRETRO_ESSAI_DETACHE', 'absent'))")
    lanceur = (f"import sys; sys.path.insert(0, {str(racine)!r}); from iretro.filet import demarrer_detache; "
               f"print(demarrer_detache([sys.executable, '-c', {enfant!r}]))")
    import os
    r = subprocess.run([sys.executable, "-c", lanceur], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "IRETRO_ESSAI_DETACHE": "ok"})   # réglage d'essai transmis
    assert r.returncode == 0 and r.stdout.strip().isdigit(), r.stdout + r.stderr
    fin = time.monotonic() + 60
    while not (fini.exists() and fini.read_text()) and time.monotonic() < fin:      # créé, puis écrit : vide un instant
        time.sleep(0.2)
    assert fini.read_text() == "ok"


def test_entree_runonce_dont_le_script_a_disparu(tmp_path):
    # Une chaîne tuée net a laissé son entrée RunOnce ; son script lanceur a disparu depuis
    # (données remises à zéro) : Windows lancerait un script absent à l'ouverture de session.
    from iretro.filet import reparer_runonce, script_runonce
    present = tmp_path / "lanceur-iRetroRemettreSon.py"
    present.write_text("")
    absent = tmp_path / "parti" / "lanceur-iRetroRemettreSon.py"
    assert script_runonce(f'"C:\\Program Files\\Python\\pythonw.exe" "{present}"') == present
    assert script_runonce(f"pythonw.exe {present}") == present
    assert script_runonce("autre.exe /x") is None
    poses = []

    def poser(nom, module, args, actif):
        poses.append(actif)

    def lire(valeur):
        return lambda nom: valeur

    cas = [(f'pythonw "{absent}"', False, "retirée", [False]),     # plus rien à remettre : retirée
           (f'pythonw "{absent}"', True, "réparée", [True]),       # réglage encore posé : reposée
           (f'pythonw "{present}"', False, None, []),              # en ordre : rien
           (None, True, "posée", [True]),                          # manquante alors qu'il faut remettre
           (None, False, None, [])]
    for valeur, besoin, attendu, actions in cas:
        poses.clear()
        assert reparer_runonce("iRetroRemettreSon", "son_capture", ["--remettre"], besoin,
                               lire=lire(valeur), poser=poser) == attendu
        assert poses == actions


@pytest.mark.windows
def test_lecture_runonce_sans_entree():
    from iretro.filet import lire_runonce
    assert lire_runonce("iRetroEntreeQuiNExistePas") is None
