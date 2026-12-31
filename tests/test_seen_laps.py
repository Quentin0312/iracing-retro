"""Lire le tour d'un autre pilote dans des films du replay (iretro/seen_laps), sur des voitures simulées dont on sait tout.

Ce n'est pas l'examen : la précision se mesure sur mes vrais tours (docs/connaissances-appliquees.md). Ici, chaque étape retrouve la
vérité d'une voiture simple sur un bitume inventé, et la chaîne choisit les bons tours.
"""
import json
import math
import shutil
import subprocess
from dataclasses import replace
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from jsonschema import Draft202012Validator

from iretro.driven_lap import STEP_M
from iretro.formats import DRIVEN_LAP
from iretro.other_driver.recording import RATE, from_ibt, wheel_of_others
from iretro.other_driver.track import learn as learn_track
from iretro.other_driver.track import G
from iretro.seen_laps import camera_set, car_picture, checks, ground, heading, knowledge, lights, pedals, place, reading
from iretro.seen_laps.film import Film, UnreadableFilm, images, some
from iretro.seen_laps.knowledge import CarReferences
from iretro.seen_laps.motion import motion
from iretro.seen_laps.path import Path as Line
from iretro.seen_laps.path import on_track, trace
from tests.filmed_car import AFTER, BEFORE, EAST, PX_PER_M, Filmed
from tests.simulated_circuit import CIRCUIT, ORIGIN, write_ibt
from tests.voiture_simulee import WORKSHOP

CAR = WORKSHOP[1]
WORKERS = 2
FRAMES = 110            # images filmées : la fin d'une ligne droite et l'entrée d'un virage
REFERENCES = CarReferences({}, None, 1.4, 1.2, 1.4)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Mes deux séances, ce qu'elles apprennent, et un autre pilote."""
    here = tmp_path_factory.mktemp("ibt")
    mine = [from_ibt(write_ibt(here / f"moi{k}.ibt", CAR, 5, k)) for k in (1, 2)]
    other = from_ibt(write_ibt(here / "autre.ibt", CAR, 3, 7, grip_share=0.93))
    small = pytest.MonkeyPatch()
    small.setattr(pedals, "CENTRES", 500)
    track = learn_track(mine, ORIGIN)
    link = pedals.learn(mine, track)
    small.undo()
    return {"mine": mine, "me": mine[0], "other": other, "track": track, "pedals": link}


def _at(recording, lap, x):
    """La ligne de l'enregistrement où la voiture passe à cet avancement."""
    return int(np.searchsorted(recording.seen.x, lap * CIRCUIT.n + x))


@pytest.fixture(scope="module")
def films(world, tmp_path_factory):
    """Mon tour et celui de l'autre, vus d'en haut, au même endroit du circuit."""
    here, start = tmp_path_factory.mktemp("films"), CIRCUIT.corners[1][0] - 55
    out = {}
    for name in ("me", "other"):
        first = _at(world[name], 1, start - (15 if name == "me" else 0))
        out[name] = Filmed(world[name]).above(here / f"{name}.mp4", first, first + FRAMES + (40 if name == "me" else 0))
    return out


@pytest.fixture(scope="module")
def drive(world, films):
    camera = place.Camera(PX_PER_M / 2 * 1.003, EAST + 0.002)       # à peu près
    against = reading.reference(films["me"], world["me"], world["track"], camera, WORKERS)
    return against, *reading.read(films["other"], None, against, world["track"], world["pedals"], WORKERS)


# ---------------------------------------------------------------- un film

def test_l_heure_du_film_vient_de_ses_coupes(films):
    film = films["other"]
    assert film.offset == film.cuts[0] - BEFORE
    assert film.span == range(BEFORE, film.count - AFTER)


def test_une_coupe_relevee_une_image_trop_tard_se_corrige(films):
    film = films["other"]
    for cuts in ((film.cuts[0] + 1, film.cuts[1]), (film.cuts[0], film.cuts[1] + 1)):
        assert Film(film.video, film.frames, film.car, cuts).offset == film.offset


def test_une_video_commencee_avant_le_releve_se_date_aussi(films):
    """Vu en vrai : iRacing, occupé, filmait depuis 55 images quand le replay est enfin parti."""
    film = films["other"]
    later = SimpleNamespace(frame=film.frames.frame[13:])
    assert later.frame[0] - film.offset == 9 and Film(film.video, later, film.car, film.cuts).offset == film.offset


def test_un_film_sans_coupe_ne_se_lit_pas(world, films):
    film = films["other"]
    elsewhere = Film(film.video, film.frames, film.car, (film.cuts[0] + 40, film.cuts[1] + 90))
    with pytest.raises(UnreadableFilm, match="changements de caméra"):
        elsewhere.offset  # noqa: B018 - l'heure se calcule en la lisant


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_une_image_oubliee_ne_decale_pas_les_autres(tmp_path):
    """iRacing oublie parfois une image : les autres gardent leur heure, donc leur numéro, d'où que la lecture parte."""
    count, forgotten, bits = 240, (2, 90), 2 ** np.arange(8)
    out = cv2.VideoWriter(str(tmp_path / "suite.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 60, (320, 160))
    for k in sorted(set(range(count)) - set(forgotten)):
        out.write(np.repeat(np.repeat((k & bits > 0)[None, :, None] * np.uint8(255), 160, 0), 40, 1).repeat(3, 2))
    out.release()
    late = "+".join(f"gte(N\\,{k - before})" for before, k in enumerate(forgotten))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", tmp_path / "suite.mp4", "-c", "copy", "-bsf:v", f"setts=ts=TS+DURATION*({late})",
                    tmp_path / "film.mp4"], check=True)

    def shown(first, last):
        return [int((image[80, 20::40, 1] > 127) @ bits) for image in images(tmp_path / "film.mp4", first, last)]

    truth = [k + (k in forgotten) for k in range(count)]
    assert Film(tmp_path / "film.mp4", None, CAR, (0, 0)).count == count
    assert shown(0, count) == truth
    assert all(shown(k, k + 3) == truth[k:k + 3] for k in range(0, count, 7))
    assert shown(count - 2, count + 5) == truth[-2:]
    apart = [0, 1, 40, 89, 90, 92, 230]
    assert [int((image[80, 20::40, 1] > 127) @ bits) for image in some(tmp_path / "film.mp4", apart)] == [truth[k] for k in apart]


def test_un_film_garde_se_relit(films, tmp_path):
    from iretro.formats import CarFramesWriter
    film = films["other"]
    told = film.frames
    writer = CarFramesWriter(0, {"version": "x", "source": "WeekendInfo", "build": "Release", "sdk": 2})
    writer.add(told.frame, told.t, told.cars)
    writer.save(tmp_path)
    Film(tmp_path / "film.mp4", told, film.car, film.cuts).keep()
    again = Film.kept(tmp_path)
    assert (again.video, again.car, again.cuts) == (tmp_path / "film.mp4", film.car, film.cuts)
    assert again.frames.cars[film.car]["lap_pct"] == pytest.approx(told.cars[film.car]["lap_pct"])


# ---------------------------------------------------------------- la place, le cap, le mouvement

def test_la_camera_se_mesure_sur_mon_tour(drive):
    against, _, _ = drive
    assert against.camera.px_per_m == pytest.approx(PX_PER_M / 2, rel=5e-4)
    assert against.camera.angle_of_east == pytest.approx(EAST, abs=5e-4)


def test_la_place_de_l_autre_au_centimetre(world, drive):
    _, his, placed = drive
    assert placed.laid > 0.9 and placed.seen.mean() > 0.95
    truth = world["track"].place(world["other"])[his.path.frame]
    inside = slice(5, -5)                                       # la trajectoire se lisse : ses bouts sont moins sûrs
    assert np.abs(his.path.y - truth)[inside].max() < 0.03
    assert np.median(np.abs(his.path.y - truth)) < 0.01


def test_sa_vitesse_et_sa_glisse(world, drive):
    _, his, _ = drive
    other, at = world["other"], his.path.frame
    inside = slice(9, -9)
    assert np.median(np.abs(his.motion.speed - other.speed[at])[inside]) < 0.1
    off = np.degrees(his.slip - other.slip[at])[inside]
    assert np.quantile(np.abs(off), 0.9) < 1.0


def test_la_perpendiculaire_a_la_piste_redonne_l_avancement(world):
    track = world["track"]
    x, y = np.array([20.0, 400.0, 610.0, 1000.0]), np.array([0.5, -2.0, 3.0, -0.3])
    there = track.at(x, "centre") + track.at(x, "normal") * y[:, None]
    found = on_track(there, x + np.array([1.0, -2.0, 1.5, 0.0]), track)
    assert found[0] == pytest.approx(x, abs=0.02) and found[1] == pytest.approx(y, abs=0.02)


def test_un_film_a_qui_il_manque_des_images_se_lit_aussi_bien(world, films, drive, tmp_path):
    first, last = films["me"].cuts
    film = Filmed(world["me"]).above(tmp_path / "moi.mp4", first, last, (first + 45,))
    mine = reading.reference(film, world["me"], world["track"], drive[0].camera, WORKERS).placed
    shown = np.arange(first, last) + (np.arange(first, last) == first + 45)
    assert np.abs(mine.time - shown[place.EDGE:-place.EDGE] - place.USUAL_DELAY).max() < 0.1

    first, last = films["other"].cuts
    film = Filmed(world["other"]).above(tmp_path / "autre.mp4", first, last, (first + 30, first + 60))
    his, placed = reading.read(film, None, drive[0], world["track"], world["pedals"], WORKERS)
    assert np.abs(his.path.y - world["track"].place(world["other"])[his.path.frame])[5:-5].max() < 0.03
    assert checks.uneven(placed, film) < checks.UNEVEN


def test_un_passage_cache_se_dit(world, films):
    """Vingt mètres sans voir la voiture : la trajectoire les traverse, et les signale."""
    film, track, other = films["other"], world["track"], world["other"]
    rows = np.arange(*film.cuts)
    x = other.seen.x[rows] - CIRCUIT.n
    seen = np.abs(x - np.median(x)) > 10
    line = trace(Filmed(other).place[rows][seen], x[seen], film, track)
    assert checks.longest_hidden(line) == pytest.approx(20, abs=8)
    assert np.abs(line.y - track.place(other)[line.frame]).max() < 0.15


def test_une_ligne_droite_tres_rapide_n_est_pas_cachee(world):
    """À 430 km/h, deux images qui se suivent sont à deux mètres : les places voisines se prennent plus loin."""
    track, x = world["track"], np.arange(5.0, 300, 2)
    film = SimpleNamespace(name="rapide", progress=lambda length_m: (np.arange(len(x)), x))
    line = trace(track.at(x, "centre") + 1.5 * track.at(x, "normal"), x, film, track)
    assert not line.hidden.any() and np.abs(line.y - 1.5).max() < 0.01


def test_une_voiture_introuvable_se_dit(world, films):
    """Le film est écarté, au lieu d'arrêter la lecture des autres."""
    film, shape = films["other"], (round(car_picture.WIDE_M * car_picture.PX_PER_M), round(car_picture.LONG_M * car_picture.PX_PER_M))
    another = np.random.default_rng(1).integers(0, 255, (*shape, 3)).astype(np.float32)
    with pytest.raises(UnreadableFilm, match="reconnaît"):
        heading.read(film, np.zeros(film.count), car_picture.Picture(another, np.ones(shape, bool), car_picture.PX_PER_M), WORKERS)
    with pytest.raises(UnreadableFilm, match="nulle part"):
        trace(np.zeros((0, 2)), np.zeros(0), film, world["track"])


# ---------------------------------------------------------------- les pédales

def test_ses_pedales_se_lisent_dans_son_mouvement(world):
    other, track = world["other"], world["track"]
    rows = np.arange(_at(other, 1, 5), _at(other, 1, CIRCUIT.n - 5))
    noise = np.random.default_rng(3).normal(0, 0.002, len(rows))
    y = np.convolve(np.pad(track.place(other)[rows] + noise, 4, mode="edge"), np.ones(9) / 9, "valid")
    moving = motion(Line(rows, other.seen.x[rows], y, np.zeros(len(rows), bool)), track)
    gear = other.seen.gear[rows].astype(int)
    throttle, brake = world["pedals"].read(world["pedals"].raw(moving, gear, wheel_of_others(other.seen.steering_deg[rows])), moving, gear)
    inside = slice(10, -10)
    assert np.mean(np.abs(throttle - other.throttle[rows])[inside]) < 0.08
    braking, truly = brake[inside] > 0, other.brake[rows][inside] > 0.05
    assert (braking & truly).sum() > 0.85 * truly.sum() and (braking & ~truly).mean() < 0.03


def test_un_film_qui_s_arrete_pied_au_plancher_ne_finit_pas_sur_un_lever_de_pied(world):
    """À ses deux bouts, il manque des images pour dire le geste : la pédale y garde sa position."""
    other, track = world["other"], world["track"]
    flat_out = np.flatnonzero(np.convolve(other.throttle > 0.99, np.ones(81), "same") == 81)      # au milieu de 81 images à fond
    first = flat_out[0]
    last = flat_out[flat_out > first + 400][0]
    rows = np.arange(first, last + 1)
    y = track.place(other)[rows]
    y[:9] += np.linspace(0.05, 0, 9)                # une place se connaît mal quand elle n'a pas de voisines des deux côtés
    y[-9:] += np.linspace(0, 0.05, 9)
    moving = motion(Line(rows, other.seen.x[rows], y, np.zeros(len(rows), bool)), track)
    gear = other.seen.gear[rows].astype(int)
    link = world["pedals"]
    throttle, brake = link.read(link.raw(moving, gear, wheel_of_others(other.seen.steering_deg[rows])), moving, gear)
    assert throttle.min() < 0.5                     # entre les deux, il a freiné
    assert (throttle[:30] == 1).all() and (throttle[-30:] == 1).all() and not brake[:30].any() and not brake[-30:].any()


def test_ce_que_vaut_le_lien_se_sait_avant_de_filmer(world, monkeypatch, tmp_path):
    """Il se mesure sur une de mes séances, relue par un lien qui ne l'a pas apprise. Quand mon pied ne suit pas le mouvement, rien ne se lit."""
    monkeypatch.setattr(pedals, "CENTRES", 300)
    long, short = world["mine"][0], from_ibt(write_ibt(tmp_path / "court.ibt", CAR, 1, 4, qualifying_s=12.0), session=1)
    for mine in ([long], [long, short]):        # douze secondes n'apprennent pas de quoi relire la longue : la moitié de celle-ci les aide
        assert 0 < pedals.learn(mine, world["track"]).wrong < knowledge.WRONG_PEDALS
    assert 0 < world["pedals"].wrong < knowledge.WRONG_PEDALS
    elsewhere = [replace(r, throttle=np.roll(r.throttle, shift), brake=np.roll(r.brake, shift)) for r, shift in zip(world["mine"], (300, 900))]
    with pytest.raises(knowledge.NotEnoughKnown, match="pédales"):
        knowledge.learn(elsewhere, ORIGIN)


def test_les_feux_disent_quand_il_freine_et_le_mouvement_combien(world):
    count = 300
    speed = np.full(count, 30.0)
    calm = np.zeros(count)
    from iretro.seen_laps.motion import Motion
    moving = Motion(np.zeros((count, 2)), speed, calm, calm, calm, calm, calm, calm)
    raw = np.stack([np.where(np.arange(count) < 150, 1.0, 0.0), np.where((np.arange(count) > 160) & (np.arange(count) < 220), 0.5, 0.0)], 1)
    lit = (np.arange(count) > 158) & (np.arange(count) < 240)
    _, brake = world["pedals"].read(raw, moving, np.full(count, 3), lit)
    assert ((brake > 0) == lit).all()
    assert brake[190] == pytest.approx(0.5) and brake[235] == pytest.approx(pedals.LIGHT_BRAKE)


def test_un_pied_leve_d_un_coup_redevient_franc():
    slow = np.concatenate([np.ones(40), np.linspace(1, 0, 13), np.zeros(40)])       # étalé sur treize images par le lissage
    smooth = np.convolve(np.pad(slow, 4, mode="edge"), np.ones(9) / 9, "valid")
    sharp = pedals._sharp(smooth)
    moving = (sharp > 0.02) & (sharp < 0.98)
    assert moving.sum() < ((smooth > 0.02) & (smooth < 0.98)).sum()
    assert sharp[20] == pytest.approx(1) and sharp[-20] == pytest.approx(0) and np.all(np.diff(sharp) <= 1e-9)


def test_pendant_un_changement_de_rapport_la_pedale_ne_tombe_pas():
    gear = np.array([3] * 40 + [0] * 4 + [4] * 40)
    throttle = np.where(np.abs(np.arange(84) - 42) < 8, 0.1, 1.0)
    assert pedals._over_shifts(throttle, gear).min() == 1.0


# ---------------------------------------------------------------- les feux stop

@pytest.fixture(scope="module")
def rear(world, tmp_path_factory):
    recording = world["other"]
    first, count = _at(recording, 1, 100), 170
    lit = np.zeros(len(recording.speed), bool)
    lit[first + 60:first + 125] = True
    return Filmed(recording).behind(tmp_path_factory.mktemp("feux") / "derriere.mp4", first, first + count, lit), first, lit


def test_les_feux_stop_se_trouvent_tout_seuls(rear):
    film, first, lit = rear
    inside = np.arange(film.span.start, film.span.stop)
    braking, flat_out = inside[65:120], np.concatenate([inside[6:55], inside[130:160]])
    share = lights.read(film, braking, flat_out, flat_out, WORKERS)
    at = np.round(inside + film.offset + place.USUAL_DELAY).astype(int)
    assert np.isfinite(share).mean() > 0.95
    assert ((share > 0.5) == lit[at]).mean() > 0.98


def test_en_virage_un_seul_feu_dans_l_image_suffit(world, tmp_path):
    """Une voiture large se décale et se tourne dans le virage : un feu sort de l'image, l'autre s'écarte de sa place."""
    recording = world["other"]
    first, lit = _at(recording, 1, 100), np.zeros(len(recording.speed), bool)
    lit[first + 60:first + 125] = True
    film = Filmed(recording).behind(tmp_path / "large.mp4", first, first + 170, lit, 860, lambda at: 170 * np.clip((at - first - 90) / 15, 0, 1))
    inside = np.arange(film.span.start, film.span.stop)
    straight = inside[6:55]
    share = lights.read(film, inside[65:120], np.concatenate([straight, inside[130:160]]), straight, WORKERS)
    at = np.round(inside + film.offset + place.USUAL_DELAY).astype(int)
    assert ((share > 0.5) == lit[at]).mean() > 0.98


@pytest.mark.parametrize("sunny, whole", [(1.0, True), (0.2, True), (0.12, False)])
def test_une_carrosserie_rouge_au_soleil_n_est_pas_un_feu(world, tmp_path, sunny, whole):
    """Au soleil, elle est aussi rouge que ses feux : tout entière, ou seulement un reflet sous eux, grand comme eux (ma GR86, le
    30/12/2026). `sunny` : part du temps qu'elle y passe, le reste à l'ombre."""
    recording = world["other"]
    first, lit = _at(recording, 1, 100), np.zeros(len(recording.speed), bool)
    lit[first + 60:first + 125] = True

    def colour(at):
        return (40, 50, 235) if round(at) % 50 < 50 * sunny else (30, 30, 150)
    film = Filmed(recording).behind(tmp_path / "rouge.mp4", first, first + 170, lit, body=colour if whole else lambda at: (30, 30, 150),
                                    under=colour)
    inside = np.arange(film.span.start, film.span.stop)
    calm = np.concatenate([inside[6:55], inside[130:160]])
    share = lights.read(film, inside[65:120], calm, calm, WORKERS)
    at = np.round(inside + film.offset + place.USUAL_DELAY).astype(int)
    assert ((share > 0.5) == lit[at]).mean() > 0.98


def test_une_voiture_sans_feux_stop_n_en_a_pas(world, tmp_path):
    recording = world["other"]
    first = _at(recording, 1, 100)
    film = Filmed(recording).behind(tmp_path / "sans.mp4", first, first + 170, np.zeros(len(recording.speed), bool))
    inside = np.arange(film.span.start, film.span.stop)
    calm = np.concatenate([inside[6:55], inside[130:160]])
    assert lights.read(film, inside[65:120], calm, calm, WORKERS) is None


def test_des_feux_en_retard_sont_remis_a_l_heure():
    brake = np.zeros(400)
    lit = np.zeros(400, bool)
    for start in (50, 150, 250):
        brake[start:start + 40] = 0.6
        lit[start + 5:start + 34] = True
    fixed = lights.on_time(lit, brake)
    assert (fixed == (brake > 0)).all()


# ---------------------------------------------------------------- le sol

def test_l_accord_des_carres_ignore_les_faux():
    right = np.array([[x, y, 12.2 + 0.001 * x, -3.1, 0.8] for x in range(-200, 201, 100) for y in (-150, 0, 150)], float)
    wrong = np.array([[0, 0, -30, 14, 0.9], [100, 50, 5, 5, 0.9]], float)
    found, trust = ground._at_centre(np.concatenate([right, wrong]))
    assert found == pytest.approx([12.2, -3.1], abs=0.02) and trust > 0.8
    assert ground._together(np.concatenate([right, wrong]))[0] == pytest.approx([12.2, -3.1], abs=0.3)


def test_une_image_posee_un_motif_a_cote_est_ecartee():
    """Le grain du bitume se répète tous les cinq mètres : une suite d'images posées à cinq mètres du vrai se suit elle aussi."""
    step = np.tile([0.5, 0.0], (120, 1))
    known = np.cumsum(step, 0)
    known[40:60, 1] += 5.1
    kept = place._chained(known, np.ones(120, bool), step, np.full(120, place.STEP_M))
    assert not kept[40:60].any() and kept[:40].all() and kept[60:].all()


# ---------------------------------------------------------------- les caméras

def test_le_jeu_de_cameras_a_la_forme_de_ceux_du_simulateur():
    import struct
    data = camera_set.encoded()
    magic, version, size = struct.unpack_from("<4sII", data)
    count, = struct.unpack_from("<I", data, 12)
    assert (magic, version, size, count) == (b"MACT", 18, len(data) - 12, 3)
    names = [data[16 + k * camera_set.RECORD:][:32].rstrip(b"\0") for k in range(count)]
    assert names == [b"Chase", b"H60", b"E01"]
    assert len(data) == 12 + 4 + count * camera_set.RECORD + 4 + count * camera_set.GROUP
    lens, = struct.unpack_from("<f", data, 16 + camera_set.RECORD + 76)
    assert camera_set.LENS / math.tan(lens / 2) == pytest.approx(camera_set.ABOVE_M * camera_set.ABOVE_PX_PER_M)


def test_camera_ini_ne_change_que_pour_ce_circuit():
    chosen = "tracks\\oulton\\international\\iretro-mesure.cam"
    before = (b"[tracks\\spielberg\\gp]\r\nLastCameraGroup=TV1\r\nLastTrackSet=a.cam\r\n\r\n"
              b"[tracks\\oulton\\international]\r\nLastCameraGroup=TV2\r\nLastTrackSet=b.cam\r\n\r\n[tracks\\spa]\r\nLastTrackSet=c.cam\r\n")
    after = camera_set.with_chosen(before, "tracks\\oulton\\international", chosen)
    assert after == before.replace(b"b.cam", chosen.encode())
    without = before.replace(b"LastTrackSet=b.cam\r\n", b"")
    assert b"LastCameraGroup=TV2\r\nLastTrackSet=" + chosen.encode() in camera_set.with_chosen(without, "tracks\\oulton\\international", chosen)
    new = camera_set.with_chosen(before, "tracks\\monza", "x.cam")
    assert new.startswith(before) and new.endswith(b"\r\n[tracks\\monza]\r\nLastTrackSet=x.cam\r\n")
    assert camera_set.with_chosen(b"", "tracks\\monza", "x.cam") == b"[tracks\\monza]\r\nLastTrackSet=x.cam\r\n"


# ---------------------------------------------------------------- le cap

def test_le_portrait_de_la_voiture_a_sa_taille(world, films):
    film, track = films["other"], world["track"]
    guess = EAST - track.direction(np.interp(np.arange(film.count) + film.offset, *film.progress(track.length_m)))
    long, wide = car_picture.take(film, guess).size_m
    assert long == pytest.approx(4.2 * PX_PER_M / car_picture.PX_PER_M, abs=0.25) and wide == pytest.approx(1.8 * PX_PER_M / car_picture.PX_PER_M, abs=0.25)


def test_une_voiture_qui_penche_ne_glisse_pas():
    count = 400
    aside = 8 * np.sin(np.arange(count) / 30)
    from iretro.seen_laps.motion import Motion
    flat = np.zeros(count)
    moving = Motion(np.zeros((count, 2)), np.full(count, 30.0), flat, aside, flat, flat, 0.02 * np.cos(np.arange(count) / 50), flat)
    truth = np.radians(1.5) * np.sin(np.arange(count) / 30)
    lean = heading.leaning(truth - 0.09 * moving.camber - 0.001 * heading._push(moving) - 0.004, truth, moving)
    assert lean == pytest.approx((0.09, 0.001), rel=0.02)


# ---------------------------------------------------------------- les contrôles

def test_un_bon_tour_passe_ses_controles(world, films, drive):
    _, his, placed = drive
    limits = {c.name: c for c in checks.check(placed, films["other"], replace_laps(his, world["track"]), world["track"], REFERENCES, None)}
    assert all(c.passed for c in limits.values()), limits


def replace_laps(his, track):
    """Le même morceau de tour, avec la ligne d'arrivée passée avant et après : les contrôles demandent un tour entier."""
    path = his.path
    x = np.concatenate([[-1.0, 0.5], path.x, [track.length_m - 0.5, track.length_m + 1]])
    frame = np.concatenate([[0, 1], path.frame, path.frame[-1] + np.array([1, 2])])
    return replace(his, path=Line(frame, x, np.zeros(len(x)), np.zeros(len(x), bool)))


def test_un_tour_pose_a_cote_rate_ses_controles(world, films, drive):
    """La même lecture, cinq mètres à côté : dans un virage, l'image et le SDK ne donnent plus la même heure."""
    _, his, placed = drive
    track = world["track"]
    x = placed.under.x
    beside = placed.place + track.at(x, "normal") * 5.1
    along, _ = on_track(beside, x, track)
    frame, given = films["other"].progress(track.length_m)
    drifting = replace(placed, time=np.interp(along + np.linspace(0, 5, len(x)), given, frame))
    assert checks.uneven(placed, films["other"]) < checks.UNEVEN < checks.uneven(drifting, films["other"])


def test_l_appui_fait_tenir_davantage_a_haute_vitesse(world, films, drive):
    """Deux fois l'adhérence que je connais à la voiture : une erreur de lecture, sauf si l'air la plaque au sol."""
    _, his, placed = drive
    count = len(his.motion.speed)
    hard = replace(his, motion=replace(his.motion, speed=np.full(count, 60.0), aside=np.full(count, 2 * REFERENCES.grip * G)))

    def grip(measured):
        done = checks.check(placed, films["other"], replace_laps(hard, world["track"]), world["track"], replace(REFERENCES, measured=measured), None)
        return next(c for c in done if "adhérence" in c.name)
    assert not grip({"aero_per_ms2": 0.0}).passed and grip({"aero_per_ms2": 0.0003}).passed


def test_un_tour_lu_a_le_format_du_mien(world):
    """La vérité d'un tour, passée par le chemin d'une lecture : ses freinages sont là où il a vraiment freiné."""
    other, track = world["other"], world["track"]
    rows = np.arange(_at(other, 1, -8), _at(other, 2, 8))
    path = Line(rows, other.seen.x[rows] - CIRCUIT.n, track.place(other)[rows], np.zeros(len(rows), bool))
    moving = motion(path, track)
    yaw = np.gradient(Filmed(other).heading[rows]) * RATE
    his = reading.Drive(path, moving, other.seen.steering_deg[rows], other.seen.gear[rows].astype(int), other.throttle[rows], other.brake[rows],
                        other.slip[rows], yaw)
    turns = [(a / CIRCUIT.n, b / CIRCUIT.n) for a, b in CIRCUIT.corners]
    edges = [0.0, *((b + c) / 2 for (_, b), (c, _) in zip(turns, turns[1:])), 1.0]
    corners = [{"id": f"V{i + 1}", "debut_pct": edges[i], "fin_pct": edges[i + 1], "apex_pct": (a + b) / 2} for i, (a, b) in enumerate(turns)]
    lap = reading.lap(his, track, 0.0, 2, None, corners, replace(REFERENCES, measured=None))
    doc = {"format": DRIVEN_LAP.name, "version": DRIVEN_LAP.version, "race": "une", "computed": {"at": "2026-12-30T12:00:00+0100", "tool": "x"},
           "track": {"id": 1, "name": "Essai", "config": None, "length_m": track.length_m, "origin": list(ORIGIN)}, "step_m": STEP_M,
           "laps": [{"car_idx": 5, "me": False, "data": "any_car", **lap}]}
    assert not [e.message for e in Draft202012Validator(json.loads(DRIVEN_LAP.schema.read_text(encoding="utf-8"))).iter_errors(doc)]
    lines = np.interp([CIRCUIT.n, 2 * CIRCUIT.n], other.seen.x, other.seen.t)
    assert lap["time_s"] == pytest.approx(np.diff(lines)[0], abs=0.005)
    braking = other.brake[rows] > 0.05
    begins = path.x[1:][braking[1:] & ~braking[:-1]]
    said = [p["from_m"] for p in lap["phases"] if p["kind"] == "braking"]
    assert len(said) == len(CIRCUIT.corners) and all(np.abs(begins - s).min() < 2 for s in said), (said, begins)


def test_les_voies_d_un_tour_lu_sont_celles_de_la_telemetrie(world, drive):
    from iretro.telemetrie.extraction import VOIES
    _, his, _ = drive
    shown = reading.channels(his, world["track"], 12.0)
    count = len(his.path.frame)
    assert set(shown) - {"x_m", "y_m"} <= {name for name, _, _ in VOIES.values()}
    assert all(len(v) == count for v in shown.values())
    assert shown["t"][0] == pytest.approx(his.path.frame[0] / RATE + 12)
    assert shown["speed_kmh"][50] == pytest.approx(3.6 * his.motion.speed[50])
