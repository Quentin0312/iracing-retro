"""Configuration unique (iretro/config.py) : lecture, priorités, erreurs, fichier d'exemple."""
import os
import re
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path

import pytest

from iretro import config as cf

EXEMPLE = cf.REPO_DIR / "config.exemple.toml"


def ecrire(tmp_path, texte: str) -> Path:
    p = tmp_path / "config.toml"
    p.write_text(texte, encoding="utf-8")
    return p


def test_sans_fichier_valeurs_par_defaut():
    c = cf.resoudre({}, cf.REPO_DIR)   # comme sans config.toml ni variable
    assert c.sorties == cf.REPO_DIR.parent / "iRacingRetro"
    assert c.dossiers.replays == c.dossiers.iracing / "replay"
    assert c.videos_iracing == c.dossiers.iracing / "videos"
    assert c.dossiers.iracing.name == "iRacing"
    assert c.capture.images_par_s == 60 and c.capture.camera_course == "Chase"
    assert c.lot.espace_min_go == 30
    assert set(c.origines.values()) == {"défaut"}


def test_fichier_chemins_relatifs_et_derives(tmp_path):
    p = ecrire(tmp_path, """
[dossiers]
sorties = 'sorties'
iracing = 'docs/iRacing'
[capture]
camera_course = 'Far Chase'
[lot]
espace_min_go = 50
""")
    c = cf.charger(p, env={})
    assert c.sorties == tmp_path / "sorties"
    assert c.dossiers.replays == tmp_path / "docs" / "iRacing" / "replay"   # déduit de iracing
    assert c.capture.camera_course == "Far Chase"
    assert c.lot.espace_min_go == 50.0 and isinstance(c.lot.espace_min_go, float)
    assert c.origines["dossiers.sorties"] == "fichier"
    assert c.origines["dossiers.replays"] == "défaut"


def test_tilde_et_chemin_windows_entre_apostrophes(tmp_path):
    p = ecrire(tmp_path, "[dossiers]\nsorties = '~/retro'\nreplays = 'C:\\Users\\q\\Documents\\iRacing\\replay'\n")
    c = cf.charger(p, env={})
    assert c.sorties == Path.home() / "retro"
    assert c.dossiers.replays.name.endswith("replay")   # les \ sont gardés tels quels


def test_variable_d_environnement_prime_sur_le_fichier(tmp_path):
    p = ecrire(tmp_path, "[dossiers]\nsorties = 'depuis_fichier'\n")
    c = cf.charger(p, env={"IRETRO_DIR": str(tmp_path / "depuis_env")})
    assert c.sorties == tmp_path / "depuis_env"
    assert c.origines["dossiers.sorties"] == "IRETRO_DIR"


def test_iretro_config_designe_le_fichier(tmp_path):
    p = ecrire(tmp_path, "[capture]\nimages_par_s = 30\n")
    assert cf.charger(env={"IRETRO_CONFIG": str(p)}).capture.images_par_s == 30
    with pytest.raises(cf.ErreurConfig, match="introuvable"):
        cf.charger(env={"IRETRO_CONFIG": str(tmp_path / "absent.toml")})


@pytest.mark.parametrize("texte, message", [
    ("[dossier]\nsorties = 'x'\n", "section \\[dossier\\] inconnue"),
    ("[dossiers]\nsortie = 'x'\n", "sortie inconnu"),
    ("[capture]\nimages_par_s = '60'\n", "entier"),
    ("[capture]\nimages_par_s = 50\n", "valeurs possibles"),
    ("[lot]\nespace_min_go = -1\n", "positif"),
    ("[dossiers]\nsorties = \"C:\\Users\\q\"\n", "apostrophes"),   # \U dans des guillemets
])
def test_erreurs_claires(tmp_path, texte, message):
    with pytest.raises(cf.ErreurConfig, match=message):
        cf.charger(ecrire(tmp_path, texte), env={})


def test_config_relue_quand_l_environnement_change(tmp_path, monkeypatch):
    monkeypatch.delenv("IRETRO_CONFIG", raising=False)
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path / "a"))
    assert cf.config().dossiers.replays == tmp_path / "a"
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path / "b"))
    assert cf.config().dossiers.replays == tmp_path / "b"


def test_exemple_aligne_sur_le_code():
    """config.exemple.toml : chaque réglage y est, une fois décommenté il se lit sans erreur,
    et les valeurs par défaut annoncées sont celles du code."""
    texte = EXEMPLE.read_text(encoding="utf-8")
    decommente = re.sub(r"(?m)^# ([a-z_]+ = .*)$", r"\1", texte)
    brut = tomllib.loads(decommente)
    for section, classe in cf.SECTIONS.items():
        assert set(brut[section]) == {f.name for f in fields(classe)}, section
        for f in fields(classe):
            if f.default is not None:
                assert brut[section][f.name] == f.default, f"{section}.{f.name}"


def test_exemple_se_charge(tmp_path):
    decommente = re.sub(r"(?m)^# ([a-z_]+ = .*)$", r"\1", EXEMPLE.read_text(encoding="utf-8"))
    p = ecrire(tmp_path, decommente)
    c = cf.charger(p, env={})
    assert c.capture.images_par_s == 60


def test_affichage(capsys):
    assert cf.main([]) == 0
    sortie = capsys.readouterr().out
    assert "[dossiers]" in sortie and "sorties" in sortie


def test_aucun_chemin_utilisateur_en_dur_dans_le_code():
    """Seul config.py connaît l'emplacement par défaut des dossiers."""
    motif = re.compile(r"Path\.home\(\)|[\"']Documents[\"']|[A-Z]:\\\\Users")
    fautifs = [str(p.relative_to(cf.REPO_DIR)) for p in (cf.REPO_DIR / "iretro").rglob("*.py")
               if p.name != "config.py" and motif.search(p.read_text(encoding="utf-8"))]
    assert fautifs == []


@pytest.mark.windows
def test_dossier_documents_windows():
    d = cf.dossier_documents()
    assert d.is_absolute() and d.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Linux")
def test_dossier_documents_linux():
    assert cf.dossier_documents() == Path.home() / "Documents"


def test_marge_apres_damier_defaut():
    assert cf.charger(env={}).capture.marge_apres_damier_s == 5.0


# ---------- réglages de l'utilisateur, hors du dossier du code ----------

def comparable(c: cf.Config) -> tuple:
    return (c.dossiers, c.outils, c.capture, c.lot, c.appli)


def test_dossier_des_reglages():
    assert cf.settings_dir({"IRETRO_CONFIG_DIR": "/x/y"}) == Path("/x/y")
    if sys.platform == "win32":
        assert cf.settings_dir({"APPDATA": "C:\\AD"}) == Path("C:\\AD") / "iRacingRetro"
    else:
        assert cf.settings_dir({"XDG_CONFIG_HOME": "/cfg"}) == Path("/cfg/iRacingRetro")
        assert cf.settings_dir({}) == Path.home() / ".config" / "iRacingRetro"
    assert cf.user_file({"IRETRO_CONFIG_DIR": "/x"}) == Path("/x/config.toml")


def test_premier_lancement_reprend_l_ancien_fichier(tmp_path, monkeypatch):
    """Chemins relatifs rendus absolus, valeurs gardées : la configuration effective est la même
    qu'avec l'ancien fichier, et le nouveau garde les commentaires du modèle."""
    depot = tmp_path / "depot"
    depot.mkdir()
    ancien = depot / "config.toml"
    ancien.write_text("[dossiers]\nsorties = '../sorties'\niracing = 'docs/iRacing'\n"
                      "[outils]\nffmpeg = 'outils/ffmpeg'\n"
                      "[capture]\ncamera_course = \"Far Chase d'essai\"\nimages_par_s = 30\n"
                      "[lot]\nespace_min_go = 50\n", encoding="utf-8")
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "reglages")}
    cree = cf.ensure_user_file(env, legacy=ancien, template=EXEMPLE)
    assert cree == tmp_path / "reglages" / "config.toml"
    assert comparable(cf.charger(cree, env={})) == comparable(cf.charger(ancien, env={}))
    texte = cree.read_text(encoding="utf-8")
    assert f"sorties = '{tmp_path / 'sorties'}'" in texte
    assert "# Images par seconde de la capture native" in texte   # le modèle commenté
    assert "# max_essais = 3" in texte                            # ce qui n'était pas réglé reste commenté
    assert str(ancien) in texte.splitlines()[0]
    assert cf.file_to_read(env) == (cree, False)
    assert ancien.read_text(encoding="utf-8").startswith("[dossiers]")   # l'ancien n'est pas touché


def test_premier_lancement_fixe_le_dossier_des_sorties_existant(tmp_path, monkeypatch):
    sorties = tmp_path / "iRacingRetro"
    monkeypatch.setattr(cf, "default_outputs_dir", lambda: sorties)
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "a")}
    cree = cf.ensure_user_file(env, legacy=tmp_path / "absent.toml", template=EXEMPLE)
    assert "sorties" not in cf.lire_fichier(cree).get("dossiers", {})   # pas encore de sorties : rien à fixer
    sorties.mkdir()
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "b")}
    cree = cf.ensure_user_file(env, legacy=tmp_path / "absent.toml", template=EXEMPLE)
    assert cf.lire_fichier(cree)["dossiers"]["sorties"] == str(sorties)
    # l'appli installée lira ce fichier : elle retrouve les courses même si son défaut diffère
    monkeypatch.setattr(cf, "default_outputs_dir", lambda: tmp_path / "Documents" / "iRacingRetro")
    assert cf.charger(env=env).sorties == sorties


def test_fichier_existant_jamais_remplace(tmp_path):
    env = {"IRETRO_CONFIG_DIR": str(tmp_path)}
    (tmp_path / "config.toml").write_text("[capture]\nimages_par_s = 30\n", encoding="utf-8")
    ancien = tmp_path / "ancien.toml"
    ancien.write_text("[capture]\nimages_par_s = 60\n", encoding="utf-8")
    assert cf.ensure_user_file(env, legacy=ancien) is None
    assert cf.charger(env=env).capture.images_par_s == 30
    # IRETRO_CONFIG désigne un autre fichier : rien n'est créé
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "vide"), "IRETRO_CONFIG": str(ancien)}
    assert cf.ensure_user_file(env, legacy=ancien) is None
    assert not (tmp_path / "vide").exists()


def test_creation_impossible_l_ancien_reste_lu(tmp_path, capsys):
    bloque = tmp_path / "fichier"
    bloque.write_text("", encoding="utf-8")   # un fichier là où le dossier devrait être
    env = {"IRETRO_CONFIG_DIR": str(bloque / "reglages")}
    assert cf.ensure_user_file(env, legacy=tmp_path / "absent.toml", template=EXEMPLE) is None
    assert "n'a pas pu être créé" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == [bloque]   # aucun fichier temporaire laissé


def test_ancien_fichier_invalide_rien_n_est_cree(tmp_path, capsys):
    ancien = tmp_path / "config.toml"
    ancien.write_text("[capture]\nimages_par_s = 50\n", encoding="utf-8")
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "reglages")}
    assert cf.ensure_user_file(env, legacy=ancien, template=EXEMPLE) is None
    assert not (tmp_path / "reglages" / "config.toml").exists()


def test_sans_modele_ni_ancien_fichier(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "default_outputs_dir", lambda: tmp_path)
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "r")}
    cree = cf.ensure_user_file(env, legacy=tmp_path / "absent.toml", template=tmp_path / "absent.exemple.toml")
    assert cf.lire_fichier(cree) == {"dossiers": {"sorties": str(tmp_path)}}


@pytest.mark.parametrize("valeur", ["C:\\Users\\q\\iRacingRetro", "l'atelier", "a\\b'c\"d", "tab\there"])
def test_valeur_toml_relue_a_l_identique(valeur):
    assert tomllib.loads(f"x = {cf.toml_value(valeur)}")["x"] == valeur


def test_modele_rempli_section_absente_ajoutee():
    texte = cf.fill_template("[capture]\n# images_par_s = 60\n", {"capture": {"images_par_s": 30, "sortie_son": "CABLE"},
                                                                   "appli": {"port": 9000}})
    assert tomllib.loads(texte) == {"capture": {"images_par_s": 30, "sortie_son": "CABLE"}, "appli": {"port": 9000}}


def test_config_cree_le_fichier_au_premier_appel(tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("IRETRO_CONFIG", raising=False)
    monkeypatch.setattr(cf, "LEGACY_FILE", tmp_path / "absent.toml")
    cf.config()
    assert (tmp_path / "config.toml").is_file()
    assert cf.config().fichier == (tmp_path / "config.toml").resolve()


def test_chemin_relatif_d_une_variable_part_du_dossier_courant(tmp_path, monkeypatch):
    reglages = tmp_path / "reglages"
    reglages.mkdir()
    p = ecrire(reglages, "")   # le fichier est ailleurs : son dossier ne compte pas pour les variables
    monkeypatch.chdir(tmp_path)
    c = cf.charger(p, env={"IRETRO_DIR": "sorties", "IRETRO_FFMPEG": "outils/ffmpeg", "IRETRO_SORTIE_SON": "CABLE"})
    assert c.sorties == tmp_path / "sorties"
    assert c.outils.ffmpeg == str(tmp_path / "outils" / "ffmpeg")
    assert c.capture.sortie_son == "CABLE"


def test_rien_cree_quand_l_ecriture_est_redirigee(tmp_path, monkeypatch):
    """Lancé depuis une appli MSIX (l'appli Claude), le nouveau fichier atterrit dans une copie
    privée : on le retire, l'ancien fichier reste lu."""
    roaming, prive = tmp_path / "Roaming", tmp_path / "Packages" / "LocalCache" / "Roaming"
    roaming.mkdir()
    vrai_realpath = os.path.realpath

    def realpath(chemin, *a, **k):   # ce que Windows montre pour un fichier redirigé
        r = vrai_realpath(chemin, *a, **k)
        return r.replace(str(roaming / "iRacingRetro"), str(prive / "iRacingRetro"))

    monkeypatch.setattr(cf.os.path, "realpath", realpath)
    env = {"IRETRO_CONFIG_DIR": str(roaming / "iRacingRetro")}
    ancien = tmp_path / "config.toml"
    ancien.write_text("[capture]\nimages_par_s = 30\n", encoding="utf-8")
    assert cf.ensure_user_file(env, legacy=ancien, template=EXEMPLE) is None
    assert list(roaming.iterdir()) == []             # ni fichier ni dossier laissé
    assert cf.is_redirected(roaming, tmp_path) is False


def test_ecriture_normale_pas_redirigee(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "f").write_text("", encoding="utf-8")
    assert cf.is_redirected(tmp_path / "a" / "f", tmp_path) is False


def test_worktree_reprend_le_config_du_depot_principal(tmp_path):
    principal = tmp_path / "depot"
    (principal / ".git" / "worktrees" / "essai").mkdir(parents=True)
    arbre = tmp_path / "essai"
    arbre.mkdir()
    (arbre / ".git").write_text(f"gitdir: {principal / '.git' / 'worktrees' / 'essai'}\n", encoding="utf-8")
    assert cf.main_checkout(arbre) == principal
    assert cf.main_checkout(principal) == principal   # .git est un dossier : dépôt principal
    assert cf.main_checkout(tmp_path) == tmp_path      # pas de dépôt


def test_creation_qui_echoue_autrement_ne_casse_rien(tmp_path, capsys):
    modele = tmp_path / "modele.toml"
    modele.write_bytes("# réglages\n".encode("cp1252"))   # pas de l'UTF-8 : UnicodeDecodeError
    env = {"IRETRO_CONFIG_DIR": str(tmp_path / "r")}
    assert cf.ensure_user_file(env, legacy=tmp_path / "absent.toml", template=modele) is None
    assert "n'a pas pu être créé" in capsys.readouterr().err


def test_reglages_en_cours_de_remplacement_pas_pris_pour_absents(tmp_path, monkeypatch):
    """Sous Windows, le fichier remplacé peut paraître absent un instant : les valeurs par défaut
    désigneraient un autre dossier de données, et un fichier neuf écraserait les réglages."""
    from iretro.formats import core
    cible, provisoire = tmp_path / "config.toml", tmp_path / "config.toml.0123456789ab.part"
    env = {"IRETRO_CONFIG_DIR": str(tmp_path)}
    for lire in (lambda: cf.charger(env=env).capture.images_par_s, lambda: cf.ensure_user_file(env, template=EXEMPLE)):
        cible.unlink(missing_ok=True)
        provisoire.write_text("[capture]\nimages_par_s = 30\n", encoding="utf-8")
        monkeypatch.setattr(core.time, "sleep", lambda s: provisoire.exists() and provisoire.replace(cible))
        assert lire() in (30, None)
        assert cible.read_text(encoding="utf-8") == "[capture]\nimages_par_s = 30\n"


def test_reglages_lus_pendant_leur_enregistrement(tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("IRETRO_CONFIG", raising=False)
    monkeypatch.delenv("IRETRO_DIR", raising=False)
    (tmp_path / "config.toml").write_text(f"[dossiers]\nsorties = '{tmp_path / 'donnees'}'\n", encoding="utf-8")
    with ThreadPoolExecutor(2) as pool:
        ecritures = [pool.submit(cf.write_setting, "lot", "max_essais", 1 + i % 5) for i in range(200)]
        while not all(e.done() for e in ecritures):
            assert cf.charger().sorties == tmp_path / "donnees"
            time.sleep(0.001)
    assert [e.result().lot.max_essais for e in ecritures] == [1 + i % 5 for i in range(200)]
    assert [f.name for f in tmp_path.iterdir()] == ["config.toml"]


def test_fins_de_ligne_de_windows_gardees_une_seule_fois(tmp_path, monkeypatch):
    fichier = tmp_path / "config.toml"
    fichier.write_bytes(b"# note\r\n[capture]\r\nimages_par_s = 30\r\n")
    monkeypatch.setenv("IRETRO_CONFIG", str(fichier))
    fin = os.linesep.encode()
    cf.write_setting("lot", "max_essais", None)       # section absente : texte rendu tel quel
    assert fichier.read_bytes() == b"# note" + fin + b"[capture]" + fin + b"images_par_s = 30" + fin
    cf.write_setting("capture", "images_par_s", 60)
    assert fichier.read_bytes() == b"# note" + fin + b"[capture]" + fin + b"images_par_s = 60" + fin
