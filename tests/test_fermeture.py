from iretro import fermeture as f

TASKLIST = '''"System Idle Process","0","Services","0","8 K"
"iRacingUI.exe","4120","Console","1","210 000 K"
"iRacingUI.exe","4188","Console","1","90 000 K"
"iRacingSim64DX11.exe","7312","Console","1","2 100 000 K"
'''


def test_lecture_tasklist():
    p = f.parse_tasklist(TASKLIST)
    assert p["iracingui.exe"] == [4120, 4188]
    assert p["iracingsim64dx11.exe"] == [7312]


def test_ne_ferme_que_ce_que_l_outil_a_ouvert():
    maintenant = {"iracingui.exe", "iracingsim64dx11.exe"}
    assert f.a_fermer(set(), maintenant) == [f.SIM_EXE, f.UI_EXE]          # simulateur d'abord
    assert f.a_fermer({"iracingui.exe"}, maintenant) == [f.SIM_EXE]        # appli déjà ouverte : gardée
    assert f.a_fermer(maintenant, maintenant) == []                        # tout était déjà là
    assert f.a_fermer(set(), {"iracingui.exe"}) == [f.UI_EXE]              # échec avant le simulateur


class FakeIR(dict):
    def __getitem__(self, k):
        return self.get(k)


def test_jamais_avec_une_voiture_en_piste():
    assert f.sim_en_replay(FakeIR(IsOnTrack=False, IsOnTrackCar=False))
    assert not f.sim_en_replay(FakeIR(IsOnTrack=True, IsOnTrackCar=True))
    assert not f.sim_en_replay(FakeIR(IsOnTrack=False, IsOnTrackCar=True))


def test_voiture_en_piste_rien_n_est_ferme(monkeypatch):
    monkeypatch.setattr(f, "processus", lambda: {"iracingsim64dx11.exe": [1], "iracingui.exe": [2]})
    tues = []
    monkeypatch.setattr(f, "_fermer_exe", lambda *a, **k: tues.append(a[0]) or True)
    msgs = []
    assert f.fermer_iracing(set(), FakeIR(IsOnTrack=True), say=msgs.append) == []
    assert tues == [] and "piste" in msgs[0]


def test_fermeture_dans_l_ordre(monkeypatch):
    monkeypatch.setattr(f, "processus", lambda: {"iracingsim64dx11.exe": [1], "iracingui.exe": [2]})
    tues = []
    monkeypatch.setattr(f, "_fermer_exe", lambda exe, pids, d, s: tues.append((exe, pids)) or True)
    assert f.fermer_iracing({"iracingui.exe"}, FakeIR(), say=lambda m: None) == [f.SIM_EXE]
    assert tues == [(f.SIM_EXE, [1])]


def test_avant_appli_appele_une_fois_meme_sans_rien_a_fermer(monkeypatch):
    from iretro import fermeture
    monkeypatch.setattr(fermeture, "processus", lambda: {})
    appels = []
    assert fermeture.fermer_iracing(set(), avant_appli=lambda: appels.append(1)) == []
    assert appels == [1]
