"""Le son de la course filmée est-il calé sur l'image ? Le moteur qu'on entend, comparé au régime de ma télémétrie.

Le son est enregistré à part puis remis dans la vidéo (enregistreur_son, course_entiere) : son retard ne se voit
nulle part. Mais la hauteur du bruit du moteur suit exactement le régime. Sur plusieurs passages de la course, on
cherche le décalage pour lequel les raies du spectre (multiples du régime) tombent sur la courbe de la télémétrie.

Lit la vidéo et ses temps (`course_entiere.json`) et le régime (`telemetrie.json.gz`) ; n'écrit rien.
Une course sans .ibt ne peut pas être contrôlée.

Usage : python -m iretro.controle_son DOSSIER_DE_LA_COURSE
  code de retour : 0 calé, 1 décalé de plus de 0,1 s, 2 pas mesurable.
"""
from __future__ import annotations

import argparse
import statistics
import subprocess
from pathlib import Path

from .ffmpeg import chemin_ffmpeg
from .formats import FULL_RACE, TELEMETRY, tape_time

TAUX = 12000
FENETRE, PAS = 2048, 240                    # 0,17 s d'écoute, toutes les 0,02 s
ORDRES = [k / 2 for k in range(1, 17)]      # raies du moteur : multiples du demi-tour de vilebrequin
PASSAGES, PASSAGE_S = 24, 20.0               # 8 ne suffisaient pas : 1 seul net sur 8, 7 sur 24 (Red Bull Ring, 25/12)
MAX_S, PAS_DECALAGE_S = 1.5, 0.01
NETTETE_MIN = 5.0                           # le bon décalage ressort d'autant d'écarts types
ACCORD_S = 0.1                              # passages d'accord entre eux, et retard jugé audible
DELAI_FFMPEG_S = 120


def _raies(son):
    """Spectre du son dans le temps, chaque fréquence ramenée à son niveau habituel (vent, roulement effacés)."""
    import numpy as np
    n = 1 + (len(son) - FENETRE) // PAS
    blocs = np.lib.stride_tricks.sliding_window_view(son, FENETRE)[::PAS][:n] * np.hanning(FENETRE)
    spectre = np.log(np.abs(np.fft.rfft(blocs, axis=1)) + 1e-6)
    return spectre - np.median(spectre, axis=0)


def retard(son, debut_s: float, t, rpm) -> tuple[float, float] | None:
    """(retard en secondes du son sur les données, netteté) ; positif : le son arrive après l'image.
    son : une voie à TAUX Hz dont le premier échantillon est vu à l'instant debut_s, à la même horloge que t.
    None si le passage est trop court, sans régime connu, ou à régime constant (tout décalage conviendrait)."""
    import numpy as np
    if len(son) < FENETRE + 100 * PAS:
        return None
    spectre = _raies(np.asarray(son, dtype="float64"))
    instants = debut_s + (np.arange(len(spectre)) * PAS + FENETRE / 2) / TAUX
    if instants[0] - MAX_S < t[0] or instants[-1] + MAX_S > t[-1]:
        return None
    if np.std(np.interp(instants, t, rpm)) < 200:
        return None
    decalages = np.arange(-MAX_S, MAX_S + PAS_DECALAGE_S / 2, PAS_DECALAGE_S)
    lignes = np.arange(len(spectre))
    notes = np.zeros((len(ORDRES), len(decalages)))
    for j, d in enumerate(decalages):
        tours_s = np.interp(instants - d, t, rpm) / 60
        for i, ordre in enumerate(ORDRES):
            col = np.rint(tours_s * ordre * FENETRE / TAUX).astype(int)
            notes[i, j] = spectre[lignes, np.minimum(col, spectre.shape[1] - 1)].mean()
    total = (notes - notes.mean(axis=1, keepdims=True)).sum(axis=0)
    j = int(total.argmax())
    loin = total[np.abs(decalages - decalages[j]) > 0.3]
    if j in (0, len(decalages) - 1):
        return None
    return float(decalages[j]), float((total[j] - loin.mean()) / (loin.std() or 1.0))


def lire_son(video: Path, depuis_s: float, duree_s: float):
    """Une voie à TAUX Hz de ce passage de la vidéo ; vide si ffmpeg ne la donne pas."""
    import numpy as np
    try:
        r = subprocess.run([chemin_ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{depuis_s:.3f}",
                            "-t", f"{duree_s:.3f}", "-i", str(video), "-vn", "-ac", "1", "-ar", str(TAUX),
                            "-f", "s16le", "-"], capture_output=True, stdin=subprocess.DEVNULL, timeout=DELAI_FFMPEG_S)
    except subprocess.TimeoutExpired:
        return np.zeros(0)
    return np.frombuffer(r.stdout[:len(r.stdout) // 2 * 2], dtype="<i2") / 32768


def controler(dossier: Path) -> dict | None:
    """{"offset_s", "spread_s", "found", "checked"} ; None si la course n'est pas mesurable (pas de vidéo datée,
    pas de télémétrie, moteur jamais assez net, passages en désaccord)."""
    video, telemetrie = FULL_RACE.read(dossier), TELEMETRY.read(dossier)
    voies = (telemetrie or {}).get("channels") or {}
    trous = (video or {}).get("time_jumps") or []       # tout se compare à l'horloge de la vidéo
    points = [(tape_time(a, trous), b) for a, b in zip(voies.get("t") or [], voies.get("rpm") or [])
              if a is not None and b is not None]
    segment = next(iter((video or {}).get("segments") or []), None)
    if len(points) < 2 or not segment or segment.get("debut_s") is None or segment.get("fin_s") is None:
        return None
    t, rpm = zip(*points)
    debut, fin = tape_time(segment["debut_s"], trous), tape_time(segment["fin_s"], trous)
    a, b = max(debut, t[0]) + MAX_S + 1, min(fin, t[-1]) - MAX_S - 1 - PASSAGE_S
    if b <= a:
        return None
    fichier = dossier / Path(segment["fichier"]).name
    mesures = []
    for i in range(PASSAGES):
        s = a + (b - a) * (i + 0.5) / PASSAGES
        m = retard(lire_son(fichier, s - debut, PASSAGE_S), s, t, rpm)
        if m and m[1] >= NETTETE_MIN:
            mesures.append(m[0])
    if len(mesures) < 2:
        return None
    milieu = statistics.median(mesures)
    accord = [m for m in mesures if abs(m - milieu) <= ACCORD_S]
    if len(accord) < 2 or len(accord) * 2 <= len(mesures):
        return None
    return {"offset_s": round(milieu, 3), "spread_s": round(max(accord) - min(accord), 3),
            "found": len(accord), "checked": PASSAGES}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path)
    r = controler(p.parse_args(argv).dossier)
    if r is None:
        print("Son : calage pas mesurable sur cette course.")
        return 2
    cale = abs(r["offset_s"]) <= ACCORD_S
    print(f"Son : {'calé sur l’image' if cale else 'DÉCALÉ'}, {r['offset_s']:+.2f} s "
          f"({r['found']} passages sur {r['checked']}, écart entre eux {r['spread_s']:.2f} s).")
    return 0 if cale else 1


if __name__ == "__main__":
    raise SystemExit(main())
