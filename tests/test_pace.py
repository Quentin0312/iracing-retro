"""L'approche d'un adversaire avant une bataille (`iretro.highlights.pace`)."""
import pytest

from iretro import simulate
from iretro import trace as tr
from iretro.highlights import closing_pace

S = 30.0   # le départ de `simulate.clean_scenario`


def _trace(gaps):
    """Course de 5 tours : la voiture 1 suit ou précède la mienne (2) ; `gaps` : son retard sur la voiture de
    tête, tour par tour (le mien : 12 s)."""
    sc = simulate.clean_scenario()
    lap = sc.lap_s
    # `gaps[n]` vaut au passage de la ligne n, atteint par interpolation depuis le passage d'avant
    sc.cars[1].gaps = [(S, gaps[0])] + [(S + n * lap + g, g) for n, g in enumerate(gaps[1:], 1)] + [(2000, gaps[-1])]
    return tr.from_rows(*simulate.generate(sc)), S + 5 * lap


def test_il_me_rattrape():
    trace, end = _trace([18.0, 16.0, 15.0, 14.0, 13.0])       # derrière moi : 4, 3, 2 puis 1 s
    pace = closing_pace(trace, 1, end)
    assert pace["laps"] == 3 and pace["s_per_lap"] == pytest.approx(1.0, abs=0.1)


def test_je_le_rattrape():
    trace, end = _trace([6.0, 9.0, 9.7, 10.4, 11.1])          # devant moi : 3 s, puis 0,7 s de moins par tour
    pace = closing_pace(trace, 1, end)
    assert pace["laps"] == 3 and pace["s_per_lap"] == pytest.approx(-0.7, abs=0.1)


@pytest.mark.parametrize("gaps", [
    [18.0, 16.0, 16.0, 16.0, 14.0],      # un seul tour plus rapide
    [18.0, 14.0, 13.9, 13.8, 13.7],      # l'écart ne bouge presque pas
    [18.0, 13.0, 14.0, 15.0, 16.0],      # il s'éloigne
    [28.0, 26.0, 25.0, 18.0, 13.0],      # des tours à plus de 3 s : une faute, pas un rythme
])
def test_pas_un_rythme(gaps):
    trace, end = _trace(gaps)
    assert closing_pace(trace, 1, end) is None


def test_ma_faute_arrete_le_compte():
    trace, end = _trace([18.0, 16.0, 15.0, 14.0, 13.0])
    crossed = trace.time_at_dist(trace.player, 3.0)
    assert closing_pace(trace, 1, end, breaks=[(crossed + 5, crossed + 8)]) is None   # dans le tour 4 : reste un tour
    # juste avant la ligne, au ralenti encore après : les deux tours sont touchés
    assert closing_pace(trace, 1, crossed + 3, breaks=[(trace.time_at_dist(trace.player, 2.0) - 1, crossed - 20)]) is None
    assert closing_pace(trace, 1, crossed + 3)["laps"] == 2               # seulement ce qui précède l'action
