"""Télémétrie synthétique (.ibt) pour essayer sans iRacing.

Reprend la course synthétique de l'analyse de performance
(`iretro.perf.synthetique` : circuit de 4 km à 7 virages, 8 tours, ma voiture
n° 3) et écrit, pour ma voiture, le .ibt qu'iRacing aurait enregistré :
60 enregistrements par seconde, avec l'horloge de la session, l'avancement sur
le tour, la vitesse, et des pédales, un volant et des rapports tirés du profil
de vitesse. Dans mon pire passage au V3, je freine 25 m trop tôt
(`FREIN_TOT_M`) : c'est ce que les tests doivent retrouver.

  python -m iretro.telemetrie.synthetique [DOSSIER]
      défaut : iRacingRetro/demo/ ; écrit DOSSIER/courses/telemetrie_synthetique/
      (données de la course) et DOSSIER/telemetry/ (le .ibt), puis affiche la
      commande d'extraction.

`ecrire_ibt` écrit un .ibt quelconque à partir de voies : les tests s'en
servent pour vérifier la lecture.
"""
from __future__ import annotations

import bisect
import math
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..formats import COURSE
from ..perf import synthetique as course_synth
from .ibt import POSITION_SOUS_ENTETE, SOUS_ENTETE, TAILLE_ENTETE, TYPES, VOIE

FREQUENCE_HZ = 60
SUBSESSION = 424242
SESSION_COURSE = 2
FREIN_TOT_M = 25.0
VIRAGE_FREIN_TOT = 2            # indice dans course_synth.VIRAGES (le V3)
NOM_IBT = "voituresynthetique_circuitsynthetique 2026-12-19 21-00-00.ibt"
DATE = datetime(2026, 12, 19, 20, 0, 0, tzinfo=timezone.utc)

YAML = """---
WeekendInfo:
 TrackName: circuit synthetique
 TrackID: {track}
 TrackLength: {longueur:.2f} km
 TrackDisplayName: Circuit synthétique
 TrackConfigName:
 SeriesID: 0
 SeasonID: 0
 SessionID: 1
 SubSessionID: {sub}
SessionInfo:
 Sessions:
 - SessionNum: 0
   SessionType: Practice
 - SessionNum: 1
   SessionType: Qualify
 - SessionNum: 2
   SessionType: Race
DriverInfo:
 DriverCarIdx: {car}
 Drivers:
 - CarIdx: {car}
   UserName: @Moi le pilote
   CarScreenName: Voiture synthétique
...
"""


# ---------------------------------------------------------------- écriture d'un .ibt

def ecrire_ibt(chemin: Path, voies: list[tuple[str, int, str, list]], yaml: str,
               frequence_hz: int = FREQUENCE_HZ, date: datetime = DATE, nb_tours: int = 0) -> Path:
    """Écrit un .ibt. voies : (nom, type irsdk, unité, valeurs) ; un tableau
    a pour valeurs des listes de même longueur."""
    n = len(voies[0][3])
    descs, pos = [], 0
    for nom, typ, unite, val in voies:
        nb = len(val[0]) if isinstance(val[0], (list, tuple)) else 1
        descs.append((nom, typ, unite, val, nb, pos))
        pos += nb * struct.calcsize(TYPES[typ])
    taille = pos + (-pos % 4)
    yaml_b = yaml.encode("utf-8") + b"\0"
    pos_voies = TAILLE_ENTETE + SOUS_ENTETE.size
    pos_yaml = pos_voies + len(descs) * VOIE.size
    pos_donnees = pos_yaml + len(yaml_b)
    out = bytearray(pos_donnees + n * taille)
    struct.pack_into("<10i", out, 0, 2, 1, frequence_hz, 1, len(yaml_b), pos_yaml, len(descs), pos_voies, 1, taille)
    struct.pack_into("<2i", out, 48, n, pos_donnees)
    t = [v for nom, _, _, v in voies if nom == "SessionTime"]
    debut, fin = (t[0][0], t[0][-1]) if t else (0.0, 0.0)
    SOUS_ENTETE.pack_into(out, POSITION_SOUS_ENTETE, int(date.timestamp()), debut, fin, nb_tours, n)
    for k, (nom, typ, unite, _, nb, p) in enumerate(descs):
        VOIE.pack_into(out, pos_voies + k * VOIE.size, typ, p, nb, False, nom.encode(), b"", unite.encode())
    out[pos_yaml:pos_donnees] = yaml_b
    for _nom, typ, _unite, val, nb, p in descs:
        code = TYPES[typ]
        s = struct.Struct(f"<{nb}{code}")
        for i, x in enumerate(val):
            s.pack_into(out, pos_donnees + i * taille + p, *(x if nb > 1 else (x,)))
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(bytes(out))
    return chemin


# ---------------------------------------------------------------- course synthétique

def _haut(a: float, b: float) -> float:
    """Point le plus rapide du profil entre deux apex : la borne du tronçon, comme le fait le découpage."""
    pts = [a + (b - a) * i / 400 for i in range(401)]
    return max(pts, key=course_synth.vitesse)


def _pire_tour(s: course_synth.Synthese, k: int) -> int:
    """Mon tour le plus lent (propre) dans le tronçon du virage k."""
    apex = [a for a, _, _ in course_synth.VIRAGES]
    a, b = _haut(apex[k - 1], apex[k]), _haut(apex[k], apex[k + 1])
    temps = {n: s.instant(course_synth.JOUEUR, n - 1 + b) - s.instant(course_synth.JOUEUR, n - 1 + a)
             for n in range(2, course_synth.TOURS + 1)}
    return max(temps, key=temps.get)


def generer_voies(s: course_synth.Synthese) -> tuple[list[tuple[str, int, str, list]], int]:
    """Voies du .ibt de ma voiture, et le tour où je freine trop tôt au V3."""
    L = course_synth.LONGUEUR_M
    ds, ts = s.exact[course_synth.JOUEUR]
    fin = ts[-1]
    pas = 1 / FREQUENCE_HZ
    t = [i * pas for i in range(int(fin / pas))]

    def dist(x):
        if x <= ts[0]:
            return ds[0]
        i = min(bisect.bisect_right(ts, x), len(ts) - 1)
        w = (x - ts[i - 1]) / (ts[i] - ts[i - 1])
        return ds[i - 1] + w * (ds[i] - ds[i - 1])

    d = [dist(x) for x in t]
    v = [0.0] + [(d[i + 1] - d[i - 1]) / (2 * pas) * L for i in range(1, len(t) - 1)] + [0.0]
    v[-1] = v[-2]
    # vitesse lissée sur 0,25 s (le générateur change de rythme d'un coup entre deux virages)
    m = 7
    v = [sum(v[max(0, i - m):i + m + 1]) / len(v[max(0, i - m):i + m + 1]) for i in range(len(v))]
    # pédales tirées de l'accélération du profil de référence, à l'échelle de ma vitesse
    h = 1e-4
    acc = []
    for x, vi in zip(d, v):
        p = x % 1.0
        vr = course_synth.vitesse(p)
        dvdx = (course_synth.vitesse((p + h) % 1.0) - course_synth.vitesse((p - h) % 1.0)) / (2 * h * L)
        acc.append(vr * dvdx * (vi / vr) ** 2 if x >= 0 and vi > 1 else 0.0)
    frein = [min(1.0, -a / 15) if a < -2 else 0.0 for a in acc]
    gaz = [1.0 if a > 0.5 else (0.0 if f > 0 else 0.35) for a, f in zip(acc, frein)]
    # mon pire passage au V3 : le freinage commence FREIN_TOT_M plus tôt
    tour = _pire_tour(s, VIRAGE_FREIN_TOT)
    apex = course_synth.VIRAGES[VIRAGE_FREIN_TOT][0]
    zone = [i for i, x in enumerate(d) if tour - 1 + apex - 0.08 <= x <= tour - 1 + apex]
    dec = FREIN_TOT_M / L
    xs = [d[i] for i in zone]
    base = [frein[i] for i in zone]
    for i in zone:
        j = min(bisect.bisect_left(xs, d[i] + dec), len(xs) - 1)
        frein[i] = base[j]
        if frein[i] > 0:
            gaz[i] = 0.0
    surf = []
    apex_v4 = course_synth.VIRAGES[3][0]
    for x in d:
        hors = 3 + apex_v4 - 0.01 <= x <= 3 + apex_v4 + 0.01
        surf.append(0 if hors else 3)
    signe = [1 if k % 2 else -1 for k in range(len(course_synth.VIRAGES))]
    volant = []
    for x in d:
        p = x % 1.0
        a = 0.0
        for k, (ap, part, w) in enumerate(course_synth.VIRAGES):
            dp = (p - ap + 0.5) % 1.0 - 0.5
            a += signe[k] * (1 - part) * 3.0 * math.exp(-(dp / (1.5 * w)) ** 2)
        volant.append(a)
    rapport = [0 if x < 1 else min(6, 1 + int(x / 13)) for x in v]
    n = len(t)
    # ce que reçoit le moteur : ma pédale, et le coup de gaz que la voiture donne seule à chaque rapport descendu
    moteur = list(gaz)
    for i in range(1, n):
        if rapport[i] < rapport[i - 1]:
            moteur[i:i + 4] = [0.75] * len(moteur[i:i + 4])
    voies = [
        ("SessionTime", 5, "s", t),
        ("SessionNum", 2, "", [SESSION_COURSE] * n),
        ("Lap", 2, "", [max(0, math.floor(x) + 1) for x in d]),
        ("LapDistPct", 4, "%", [x % 1.0 for x in d]),
        ("LapDist", 4, "m", [(x % 1.0) * L for x in d]),
        ("Speed", 4, "m/s", v),
        ("Throttle", 4, "%", moteur),
        ("ThrottleRaw", 4, "%", gaz),
        ("Brake", 4, "%", frein),
        ("Clutch", 4, "%", [1.0] * n),
        ("SteeringWheelAngle", 4, "rad", volant),
        ("Gear", 2, "", rapport),
        ("RPM", 4, "revs/min", [3000 + 400 * (x % 13) for x in v]),
        ("PlayerTrackSurface", 2, "irsdk_TrkLoc", surf),
        ("OnPitRoad", 1, "", [False] * n),
        ("PlayerCarMyIncidentCount", 2, "", [0] * n),
        ("BrakeABSactive", 1, "", [f > 0.9 for f in frein]),
        ("LongAccel", 4, "m/s^2", acc),
        ("CarIdxLapDistPct", 4, "%", [[0.0] * 8 for _ in range(n)]),    # un tableau, pour la lecture
        ("FuelLevel", 4, "l", [60 - x * 2.5 for x in d]),
    ]
    return voies, tour


def ecrire(racine: Path) -> dict:
    """Écrit la course synthétique (racine/courses/telemetrie_synthetique/) et
    son .ibt (racine/telemetry/). Renvoie les chemins et le tour truqué."""
    racine = Path(racine)
    dossier = racine / "courses" / "telemetrie_synthetique"
    s = course_synth.ecrire(dossier)
    m = COURSE.load(dossier)
    m["id"] = dossier.name
    m["date"] = "2026-12-19T21:00:00"
    m["session"] = {"session_id": 1, "subsession_id": SUBSESSION, "num_session_course": SESSION_COURSE}
    for c in m.get("clips") or []:
        c["fichier"] = c["fichier"].replace("perf_synthetique", dossier.name)
    for seg in [m["videos"]["course_entiere"]] + m["videos"]["course_entiere"]["segments"]:
        seg["fichier"] = seg["fichier"].replace("perf_synthetique", dossier.name)
    COURSE.write(dossier, m)
    voies, tour = generer_voies(s)
    yaml = YAML.format(track=m["circuit"]["id"], longueur=course_synth.LONGUEUR_M / 1000, sub=SUBSESSION,
                       car=course_synth.JOUEUR)
    ibt = ecrire_ibt(racine / "telemetry" / NOM_IBT, voies, yaml, nb_tours=course_synth.TOURS)
    return {"dossier": dossier, "ibt": ibt, "tour_frein_tot": tour, "synthese": s}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        racine = Path(argv[0])
    else:
        from ..common import DATA_DIR
        racine = Path(DATA_DIR) / "demo"
    r = ecrire(racine)
    print(f"Course synthétique : {r['dossier']}\nTélémétrie : {r['ibt']}\n"
          f"Puis : python -m iretro.telemetrie \"{r['dossier']}\" --dossier-ibt \"{r['ibt'].parent}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
