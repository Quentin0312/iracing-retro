"""Course synthétique pour l'analyse de performance, sans iRacing.

Écrit un dossier de course au format de l'extraction (course.json,
positions.json.gz, circuit.json) : un circuit de 4 km à 7 virages, 8 voitures
de la même classe, 8 tours. Chaque voiture a son rythme et ses virages forts
ou faibles, et chaque passage un peu de hasard (graine fixe : le résultat est
toujours le même). Ma voiture (n° 3) perd beaucoup au V3 et gagne au V5 ; elle
sort de piste au V4 du tour 4 ; une autre passe au stand.

Le générateur connaît l'instant exact où chaque voiture atteint chaque point
du circuit (`Synthese.instant`) : les tests s'en servent pour vérifier les
temps mesurés par l'analyse.

  python -m iretro.perf.synthetique [DOSSIER]
      défaut : iRacingRetro/demo/courses/perf_synthetique ; puis python -m iretro.perf DOSSIER
"""
from __future__ import annotations

import bisect
import gzip
import json
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

LONGUEUR_M = 4000.0
VMAX = 75.0                 # m/s
# (apex en avancement sur le tour, vitesse à l'apex en part de VMAX, demi-largeur)
VIRAGES = [(0.08, 0.40, 0.020), (0.21, 0.60, 0.018), (0.34, 0.35, 0.022), (0.50, 0.70, 0.015),
           (0.63, 0.50, 0.020), (0.78, 0.45, 0.020), (0.91, 0.75, 0.015)]
DEPART_S = 30.0
PAS_S = 0.27
TOURS = 8
JOUEUR = 3
TOUR_THEORIQUE_S = 63.2      # le mien, écrit dans course.json : l'analyse le reprend tel quel
PAS_INTEGRATION = 1 / 4000


def vitesse(p: float) -> float:
    """Vitesse de référence (m/s) à l'avancement p sur le tour."""
    f = 1.0
    for apex, part, w in VIRAGES:
        dp = (p - apex + 0.5) % 1.0 - 0.5
        f -= (1 - part) * math.exp(-(dp / w) ** 2)
    return VMAX * max(f, 0.2)


def virage_de(p: float) -> int:
    """Virage le plus proche (indice) : sert à donner à chaque pilote ses points forts ou faibles."""
    return min(range(len(VIRAGES)), key=lambda k: abs((p - VIRAGES[k][0] + 0.5) % 1.0 - 0.5))


@dataclass
class Pilote:
    nom: str
    rythme: float                                   # facteur de temps (1.0 = référence)
    virages: dict[int, float] = field(default_factory=dict)   # facteur de temps en plus par virage
    stand_tour: int | None = None


@dataclass
class Synthese:
    t: list[float]
    distances: dict[int, list[float | None]]
    surfaces: dict[int, list[int]]
    stands: dict[int, list[int]]
    exact: dict[int, tuple[list[float], list[float]]]   # (distances, instants) continus
    manifeste: dict
    circuit: dict

    def instant(self, car: int, d: float) -> float:
        ds, ts = self.exact[car]
        i = bisect.bisect_left(ds, d)
        i = max(1, min(i, len(ds) - 1))
        w = (d - ds[i - 1]) / (ds[i] - ds[i - 1])
        return ts[i - 1] + w * (ts[i] - ts[i - 1])


PILOTES = [
    Pilote("Léo Leader", 0.985, {1: -0.02}),
    Pilote("Alice Martin", 0.99),
    Pilote("Carla Rossi", 0.995, {5: 0.03}),
    Pilote("Moi", 1.0, {2: 0.10, 4: -0.06}),        # V3 très faible, V5 fort
    Pilote("Emma Durand", 1.0, {0: 0.02}),
    Pilote("Félix Roy", 1.005, stand_tour=5),
    Pilote("Hugo Blanc", 1.01, {6: -0.02}),
    Pilote("Inès Faure", 1.02),
]


def generer(graine: int = 7, pilotes: list[Pilote] | None = None) -> Synthese:
    """pilotes : un autre plateau que PILOTES (même nombre de voitures), pour varier les courses."""
    pilotes = pilotes or PILOTES
    rng = random.Random(graine)
    exact = {}
    for c, pil in enumerate(pilotes):
        d = -0.002 * (c + 1)
        t = DEPART_S
        ds, ts = [d], [t]
        bruit: dict[tuple[int, int], float] = {}
        while d < TOURS + 0.05:
            n = math.floor(d) + 1
            p = d % 1.0
            k = virage_de(p)
            if (n, k) not in bruit:
                bruit[(n, k)] = rng.gauss(0, 0.012)
            f = pil.rythme * (1 + pil.virages.get(k, 0.0) + bruit[(n, k)])
            if n == 1:
                f *= 1.25 if d > 0 else 4.0                 # départ arrêté
            if c == JOUEUR and n == 4 and k == 3:
                f *= 1.5                                    # sortie de piste
            if pil.stand_tour == n and p > 0.85:
                f *= 2.5                                    # voie des stands
            dt = PAS_INTEGRATION * LONGUEUR_M / (vitesse(max(p, 0.0)) / f)
            d += PAS_INTEGRATION
            t += dt
            ds.append(d)
            ts.append(t)
        exact[c] = (ds, ts)
    s = Synthese(t=[], distances={}, surfaces={}, stands={}, exact=exact, manifeste={}, circuit={})
    fin = max(ts[-1] for _, ts in exact.values())
    s.t = [round(i * PAS_S, 3) for i in range(int(fin / PAS_S) + 1)]
    apex_v4 = VIRAGES[3][0]
    for c, pil in enumerate(pilotes):
        ds, ts = exact[c]
        dist, surf, std = [], [], []
        for tk in s.t:
            if tk < ts[0]:
                x = ds[0]
            elif tk >= ts[-1]:
                x = ds[-1]
            else:
                i = bisect.bisect_right(ts, tk)
                w = (tk - ts[i - 1]) / (ts[i] - ts[i - 1])
                x = ds[i - 1] + w * (ds[i] - ds[i - 1])
            dist.append(round(x, 5))
            hors = c == JOUEUR and 3 + apex_v4 - 0.01 <= x <= 3 + apex_v4 + 0.01
            pit = pil.stand_tour is not None and pil.stand_tour - 1 + 0.86 <= x <= pil.stand_tour + 0.03
            surf.append(0 if hors else (1 if pit else 3))
            std.append(1 if pit else 0)
        s.distances[c], s.surfaces[c], s.stands[c] = dist, surf, std
    s.manifeste = _manifeste(s, pilotes)
    s.circuit = _circuit()
    return s


def _manifeste(s: Synthese, pilotes: list[Pilote]) -> dict:
    voitures = []
    for c, pil in enumerate(pilotes):
        tours = []
        debut = DEPART_S
        for n in range(1, TOURS + 1):
            fin = s.instant(c, float(n))
            hors = c == JOUEUR and n == 4
            stand = pil.stand_tour == n or pil.stand_tour == n - 1
            tours.append({"n": n, "debut_s": round(debut, 3), "fin_s": round(fin, 3), "temps_s": round(fin - debut, 3),
                          "temps_officiel_s": None, "secteurs_s": [], "position": None, "stand": stand,
                          "hors_piste": hors, "premier_tour": n == 1, "propre": not (n == 1 or hors or stand)})
            debut = fin
        voitures.append({"car_idx": c, "nom": pil.nom, "numero": str(10 + c), "classe": "GT3", "classe_id": 1,
                         "tours": tours, "resume": {"tour_theorique_s": TOUR_THEORIQUE_S} if c == JOUEUR else {}})
    me = voitures[JOUEUR]
    debut_clip = me["tours"][2]["debut_s"]
    return {
        "format": "iretro.course", "version": "1.0", "id": "perf_synthetique",
        "circuit": {"id": 9999, "nom_affiche": "Circuit synthétique", "configuration": None,
                    "longueur_m": LONGUEUR_M, "virages": len(VIRAGES)},
        "voiture": {"id": 1, "nom": "Voiture synthétique", "classe_id": 1},
        "pilote": {"car_idx": JOUEUR, "nom": "Moi"},
        "voitures": voitures,
        "clips": [{"id": "c01", "moments": [], "debut_s": debut_clip - 2, "fin_s": debut_clip + 40,
                   "fichier": "courses/perf_synthetique/clips/c01.mp4", "video_debut_s": round(debut_clip - 1.9, 3)}],
        "videos": {"retrospective": None, "course_entiere": {
            "fichier": "courses/perf_synthetique/course_entiere-hevc.mp4", "video_debut_s": 12.0,
            "video_fin_s": s.t[-1], "camera": "Chase",
            "segments": [{"fichier": "courses/perf_synthetique/course_entiere-hevc.mp4", "video_debut_s": 12.0,
                          "video_fin_s": s.t[-1]}]}},
    }


def _circuit() -> dict:
    """Tracé : on avance au cap qui tourne surtout dans les virages."""
    n = 500
    pts = []
    x = y = 0.0
    poids = [1 / (vitesse(i / n) ** 2) for i in range(n)]
    tot = sum(poids)
    cap = 0.0
    for i in range(n):
        pts.append([round(i / n, 4), round(x, 1), round(y, 1)])
        cap += 2 * math.pi * poids[i] / tot
        x += LONGUEUR_M / n * math.sin(cap)
        y += LONGUEUR_M / n * math.cos(cap)
    return {"format": "iretro.circuit", "version": 1, "source": "synthétique", "longueur_officielle_m": LONGUEUR_M,
            "points": pts}


def ecrire(dossier: Path, s: Synthese | None = None) -> Synthese:
    s = s or generer()
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pos = {"format": "iretro.positions", "version": "1.0", "t": s.t,
           "voitures": {str(c): {"distance": s.distances[c], "surface": s.surfaces[c], "stand": s.stands[c]}
                        for c in s.distances},
           "etat_session": [4] * len(s.t), "camera": {}}
    with gzip.open(dossier / "positions.json.gz", "wt", encoding="utf-8") as f:
        json.dump(pos, f, separators=(",", ":"))
    (dossier / "course.json").write_text(json.dumps(s.manifeste, ensure_ascii=False, indent=1), encoding="utf-8")
    (dossier / "circuit.json").write_text(json.dumps(s.circuit), encoding="utf-8")
    return s


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        dossier = Path(argv[0])
    else:
        from ..common import DATA_DIR
        dossier = Path(DATA_DIR) / "demo" / "courses" / "perf_synthetique"
    ecrire(dossier)
    print(f"Course synthétique écrite dans {dossier}\nPuis : python -m iretro.perf \"{dossier}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
