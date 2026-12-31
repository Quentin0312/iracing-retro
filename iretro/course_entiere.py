"""Filme la course entière : la prise unique, d'où sont découpés les moments.

Décision du 20/12 (prise unique) : la course est filmée une seule fois, en x1 avec le son, en
suivant le plan de caméras de toute la course calculé par la détection (`race_camera_plan` de
moments.json : Chase, Chase reculée quand une voiture est collée, plan de chaque clip repris tel
quel) ; les moments sont des passages de cette vidéo. Sans plan
(ancien moments.json), une seule caméra du début à la fin, comme avant. Vidéo brute, sans
overlay, jamais supprimée si elle est lisible.

Sorties, dans le dossier de la course (iRacingRetro/courses/<replay>/) :
  course_entiere.mp4    la vidéo (course_entiere-02.mp4… si iRacing coupe la capture)
  course_entiere.json   de quoi la synchroniser avec les données (format iretro.full-race,
                        docs/format-course-entiere.md) : temps de session de la 1re image de chaque
                        morceau, caméras réellement filmées, contrôle de la synchro en cours de vidéo.
  car_frames.jsonl.gz   toutes les voitures à chaque image du replay, relevées pendant la capture
                        (iracing.car_recorder, docs/format-car-frames.md) ; s'il rate, la vidéo n'en dépend pas.
  Les chemins sont relatifs à la racine iRacingRetro/.

La capture s'arrête `marge_apres_damier_s` (config, 5 s) après mon passage sous le damier
(`fin_de_course`), pas à la fin du replay, et plus tôt si ma voiture quitte la piste entre-temps :
iRacing ne montre alors qu'un écran noir (à partir de 11 s après l'arrivée sur les courses du 21/12).
Abandon : elle s'arrête quand ma voiture disparaît ou s'arrête à son stand pour de bon
(`Trace.retired_s`), au lieu de filmer une vue fixe jusqu'au damier ; une absence suivie d'un retour
(remorquage, déconnexion) ou une réparation suivie d'un départ ne l'arrête pas.

Synchro : la 1re image est datée par des coupes de repère (iretro.synchro), des allers-retours entre
Chase et Chase reculée faits quand ma voiture attend sur la grille (`ReperesDeGrille`). Pas avant :
tant qu'elle n'y est pas, iRacing montre la même vue fixe quelle que soit la caméra demandée, et la
coupe ne se voit pas (cause du repère introuvable sur les 10 courses du 21/12). Chaque changement de
caméra du plan est une autre coupe, à un instant de session connu : on les retrouve dans la vidéo pour
contrôler la synchro sur toute la course, et pour la dater quand les repères de la grille manquent.

Son : enregistré à l'horloge du PC, pas à celle du replay. iRacing se fige parfois un instant au
lancement de la capture : le replay prend alors du retard sur l'horloge du PC, et le son était remis
en retard d'autant (1,1 s sur la course 10 du 21/12). L'écart entre les deux horloges est donc relevé
tout au long de la capture (`synchro.EcartHorloges`). S'y ajoute le retard propre au son (`RETARD_SON_S`).

Trous du replay : le jeu s'est figé pendant la course, l'heure de session saute de quelques secondes d'une image à la
suivante (`Trace.time_jumps`) et la vidéo continue. Tout est donc calé à l'horloge de la vidéo (`formats.tape_time`) ; le
manifeste garde les trous avec ses dates, et tout ce qui cherche un instant dans la vidéo passe par la même conversion.

Prérequis : iRacing ouvert sur le replay, capture vidéo activée.

Usage : python -m iretro.course_entiere DOSSIER_DE_LA_COURSE [--camera Chase]
"""
from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from .common import DATA_DIR, IRACING_VIDEOS, camera_group_nums, connect
from .config import config
from .formats import FULL_RACE, MOMENTS, TRACE, session_time, tape_time
from .synchro import CONTRASTE_CHANGEMENT, EcartHorloges
from .trace import load

FICHIER_JSON = "course_entiere.json"
NOM_VIDEO = "course_entiere"
CAMERA_PAR_DEFAUT = config().capture.camera_course   # réglable : [capture] camera_course
ARRET_SI_FIGE_S = 5.0        # le temps n'avance plus : fin du replay
VERIF_CAMERA_S = 2.0         # remet la caméra sur ma voiture si elle a bougé
# Entre l'ordre de capture et la 1re image, au lancement de la course : 0,5 à 1,15 s sur les 10 courses du 21/12.
RETARD_CAPTURE_COURSE_S = 0.85
# iRacing fait entendre le moteur un peu après l'avoir montré (tampon audio, VB-CABLE). Régime entendu comparé à
# la télémétrie, constant du début à la fin : 0,15 s le 21/12 (course 9), 0,16 s le 22/12 (course 10 refilmée).
RETARD_SON_S = 0.15
MARGE_ESTIMEE_S = 0.6        # erreur possible du début quand aucune coupe n'est retrouvée
REPERE_ATTENTE_S = 2.0       # ma voiture vient d'apparaître sur la grille : la vue se pose
REPERE_ECART_S = 3.5         # entre deux coupes de repère : une seule par fenêtre de recherche
REPERE_COUPES = 4            # nombre pair : on finit sur la caméra prévue
SEUIL_REPERE = 0.02          # sur la grille rien ne bouge : bruit sous 0,005 (21/12), le contraste fait foi
CONTRASTE_REPERE = 3.0
ETAT_COURSE_LANCEE = 4       # SessionState : 4 = départ donné
ABSENTE = -1                 # CarIdxTrackSurface d'une voiture hors du décor (garage, pas encore arrivée)
RESERVE_FIN_S = 1.5       # filmées après la fin du dernier moment
PAS_BOUCLE_S = 0.02          # changements de caméra à 20 ms près, comme les clips
CONTROLES_SYNCHRO = 8        # changements de caméra cherchés dans la vidéo pour contrôler la synchro
ECART_SYNCHRO_S = 0.1        # au-delà, la synchro est signalée (décalage entre image et données)
MARGE_LARGE_S = 1.0          # recherche des changements de caméra quand le début n'est qu'estimé
MARGE_ETROITE_S = 0.25       # contrôle autour des instants recalés (coupes vues à ± 0,06 s, 20/12)


# ---------- fonctions pures (testées sans iRacing) ----------
def nom_segment(i: int, suffixe: str) -> str:
    """1 -> course_entiere.mp4, 2 -> course_entiere-02.mp4"""
    return f"{NOM_VIDEO}{suffixe}" if i == 1 else f"{NOM_VIDEO}-{i:02d}{suffixe}"


def relatif(p: Path, racine: Path = None) -> str:
    """Chemin relatif à la racine iRacingRetro/, avec des « / » (absolu s'il est ailleurs)."""
    racine = racine or DATA_DIR
    try:
        return p.resolve().relative_to(racine.resolve()).as_posix()
    except ValueError:
        return p.resolve().as_posix()


def manifeste(segments: list[dict], camera: str, car_number: str, session_num: int, complete: bool = True,
              camera_changes: list[dict] | None = None, sync_check: dict | None = None,
              time_jumps: list[dict] = ()) -> dict:
    """complete : False pour un essai coupé avant la fin de la course. camera_changes : caméras
    réellement filmées (None : une seule, `camera`). time_jumps : trous du replay. Écrit par FULL_RACE.write
    (format et version)."""
    return {"fichier": segments[0]["fichier"], "debut_s": segments[0]["debut_s"],
            "fin_s": segments[-1]["fin_s"], "camera": camera, "car_number": car_number,
            "session_num": session_num, "complete": complete, "segments": segments,
            "camera_changes": camera_changes, "sync_check": sync_check, "time_jumps": list(time_jumps)}


def plan_de_moments(dossier: Path) -> list[dict] | None:
    """Plan de caméras de toute la course (moments.json 1.2), None s'il n'y en a pas."""
    m = MOMENTS.read(dossier)
    return (m or {}).get("race_camera_plan") or None


def plan_resolu(plan: list[dict] | None, groupes: dict[str, int], defaut: str) -> list[tuple[float, float, str]]:
    """Le plan avec, pour chaque plan, le groupe iRacing à filmer (en minuscules, clé de `groupes`) :
    celui prévu s'il existe dans ce replay et est autorisé, sinon `defaut`. Plans voisins de même
    groupe fusionnés."""
    from .cameras import is_forbidden
    out: list[tuple[float, float, str]] = []
    for p in plan or []:
        g = str(p.get("group") or "").lower()
        g = g if g in groupes and not is_forbidden(g, p.get("role")) else defaut
        a, b = float(p["from_s"]), float(p["to_s"])
        if out and out[-1][2] == g and abs(out[-1][1] - a) < 1e-6:
            out[-1] = (out[-1][0], b, g)
        elif b > a:
            out.append((a, b, g))
    return out


def camera_a(plan: list[tuple[float, float, str]], t: float | None, defaut: str) -> str:
    """Groupe à filmer à l'instant t : le plan qui le contient ; avant le plan, le premier ; après,
    le dernier (la capture continue jusqu'à la marge après le damier)."""
    if not plan:
        return defaut
    if t is None or t < plan[0][0]:
        return plan[0][2]
    for a, b, g in plan:
        if a <= t < b:
            return g
    return plan[-1][2]


class ReperesDeGrille:
    """Coupes de repère de la synchro, faites pendant que ma voiture attend le départ sur la grille :
    `REPERE_COUPES` passages d'une caméra à l'autre entre Chase et Chase reculée, les deux
    caméras de tout le film. L'image y est immobile, la coupe ressort nettement. Abandonnées si le départ est donné."""

    def __init__(self, groupes: dict[str, int]):
        self.possible = {"chase", "far chase"} <= set(groupes)
        self.depuis: float | None = None

    def camera(self, t: float | None, presente: bool, etat: int | None, prevue: str) -> str:
        """La caméra à filmer à l'instant t, `prevue` en dehors des repères."""
        if not self.possible or t is None or etat is None or etat >= ETAT_COURSE_LANCEE or not presente:
            self.depuis = None
            return prevue
        if self.depuis is None:
            self.depuis = t
        rang = (t - self.depuis - REPERE_ATTENTE_S) // REPERE_ECART_S      # 0, 2 : l'autre caméra
        if 0 <= rang < REPERE_COUPES and rang % 2 == 0:
            return "chase" if prevue == "far chase" else "far chase"
        return prevue


def dater_segments(segments: list[dict], durees: list[float | None], time_jumps: list[dict] = ()) -> None:
    """Début et fin de chaque morceau, d'après sa vraie durée (la fin du dernier reste l'instant de
    l'arrêt de la capture si sa durée est inconnue) : ils se suivent sans trou (iRacing coupe la capture d'une
    traite), chacun commence où le précédent finit. Le premier est daté par la synchro ; un
    morceau après une durée inconnue reste sans date (None)."""
    def apres(debut_s: float, duree_s: float) -> float:
        return round(session_time(tape_time(debut_s, time_jumps) + duree_s, time_jumps), 3)

    for i, seg in enumerate(segments):
        d = durees[i] if i < len(durees) else None
        if i > 0 and seg.get("debut_s") is None and segments[i - 1].get("debut_s") is not None \
                and durees[i - 1] is not None:
            seg["debut_s"] = apres(segments[i - 1]["debut_s"], durees[i - 1])
        if seg.get("debut_s") is not None and d is not None:
            seg["fin_s"] = apres(seg["debut_s"], d)


def decalages(changements: list[dict], debut_s: float, trouver, max_n: int = CONTROLES_SYNCHRO,
              fin_video_s: float | None = None) -> list[float]:
    """Décalage mesuré à chaque changement de caméra retrouvé dans la vidéo : instant où la coupe
    est vue moins instant où on l'attendait d'après `debut_s` (temps de session de la 1re image).
    Positif : l'image est en retard sur les données (la vidéo commence en vrai plus tôt que debut_s).
    trouver(attendu_s) -> instant de la coupe dans la vidéo, ou None (iretro.synchro)."""
    from .synchro import LATENCE_CAMERA_S
    out = []
    candidats = [c for c in changements if c.get("t") is not None and c["t"] + LATENCE_CAMERA_S - debut_s > 1.0
                 and (fin_video_s is None or c["t"] - debut_s < fin_video_s - 1.0)]
    if len(candidats) > max_n:          # répartis sur toute la course
        pas = len(candidats) / max_n
        candidats = [candidats[int(i * pas)] for i in range(max_n)]
    for c in candidats:
        attendu = c["t"] + LATENCE_CAMERA_S - debut_s
        vu = trouver(attendu)
        if vu is not None:
            out.append(round(vu - attendu, 3))
    return out


def consensus(mesures: list[float], tol: float = ECART_SYNCHRO_S, min_n: int = 2) -> float | None:
    """Le décalage sur lequel s'accordent le plus de mesures (à `tol` près) : médiane du plus
    grand groupe, s'il compte au moins `min_n` mesures et qu'aucun autre groupe disjoint n'est aussi
    grand (une fausse coupe isolée ne pèse pas). None sinon."""
    import statistics
    if not mesures:
        return None
    groupes = [[n for n in mesures if abs(n - m) <= tol] for m in mesures]
    meilleur = max(groupes, key=len)
    if len(meilleur) < min_n:
        return None
    centre = statistics.median(meilleur)
    rivaux = [g for g in groupes if len(g) == len(meilleur) and abs(statistics.median(g) - centre) > 2 * tol]
    if rivaux:
        return None
    return round(centre, 3)


def dater_par_changements(debut_s: float, mesurer) -> tuple[float | None, list[float]]:
    """Date la vidéo par les changements de caméra quand la coupe de repère manque.
    mesurer(debut_s, marge_s, contraste) -> décalages mesurés (voir `decalages`). Un passage large
    (le début estimé peut être faux de plus d'une demi-seconde) trouve le décalage commun ; un
    passage étroit autour des instants recalés l'affine et donne les mesures du contrôle.
    Renvoie (décalage à retirer de debut_s, mesures recalées), ou (None, mesures du passage large)."""
    larges = mesurer(debut_s, MARGE_LARGE_S, 1.5)
    ecart = consensus(larges)
    if ecart is None:
        return None, larges
    fines = mesurer(debut_s - ecart, MARGE_ETROITE_S, CONTRASTE_CHANGEMENT)
    fin = consensus(fines)
    if fin is None:
        return None, larges
    return round(ecart + fin, 3), [round(m - fin, 3) for m in fines]


def bilan_synchro(mesures: list[float], cherches: int) -> dict:
    """Résumé du contrôle de la synchro pour le manifeste (`sync_check`)."""
    import statistics
    return {"checked": cherches, "found": len(mesures),
            "median_offset_s": round(statistics.median(mesures), 3) if mesures else None,
            "max_offset_s": round(max(mesures, key=abs), 3) if mesures else None}


def caler(video: Path, duree_s: float | None, debut: float | None, reperes: list[dict], du_plan: list[dict],
          say=print) -> tuple[float | None, str, dict | None]:
    """Date la 1re image de la vidéo : (instant, `synchro`, `sync_check`). `debut` : cet instant, estimé ; `reperes` et
    `du_plan` : les changements de caméra de la grille, puis du plan. Tous à l'horloge de la vidéo (`tape_time`).

    La capture native ne dit pas où elle commence : elle est datée par les coupes de repère de la grille, sinon par les
    changements de caméra du plan. Un premier passage large trouve le décalage sur lequel les coupes s'accordent, un
    passage étroit l'affine. Les changements du plan contrôlent ensuite la synchro sur toute la course."""
    from .synchro import trouver_coupe_vers

    def mesureur(coupes: list[dict], **reglage):
        def mesurer(d: float, marge: float, contraste: float = CONTRASTE_CHANGEMENT) -> list[float]:
            r = {"contraste": contraste, **reglage}
            return decalages(coupes, d, lambda v: trouver_coupe_vers(video, v, marge, **r), fin_video_s=duree_s)
        return mesurer

    synchro, mesurer_plan = "estimee", mesureur(du_plan)
    for origine, mesurer, coupes in (
            ("coupe", mesureur(reperes, seuil=SEUIL_REPERE, contraste=CONTRASTE_REPERE), reperes),
            ("changements", mesurer_plan, du_plan)):
        if debut is None or not coupes:
            continue
        ecart, mesures = dater_par_changements(debut, mesurer)
        if ecart is not None:
            debut, synchro = debut - ecart, origine
            quoi = "coupes de repère sur la grille" if origine == "coupe" else "changements de caméra du plan"
            say(f"Course entière : début daté par {len(mesures)} {quoi} (correction de {-ecart:+.2f} s).")
            break
    cherches = min(len(du_plan), CONTROLES_SYNCHRO) if debut is not None else 0
    mesures = mesurer_plan(debut, MARGE_ETROITE_S) if cherches and synchro != "estimee" else []
    if synchro == "estimee":
        say(f"Course entière : aucune coupe retrouvée, début estimé (± {MARGE_ESTIMEE_S} s).")
    if mesures and max(abs(m) for m in mesures) > ECART_SYNCHRO_S:
        say(f"Course entière : synchro à contrôler, jusqu'à {max(mesures, key=abs):+.2f} s d'écart "
            f"entre l'image et les données ({len(mesures)} changements de caméra retrouvés).")
    return debut, synchro, bilan_synchro(mesures, cherches) if cherches else None


def fin_de_course(race: dict | None, retired_s: float | None = None) -> float | None:
    """SessionTime où ma course est finie : mon passage sous le damier (ou le damier s'il n'est pas
    connu pour moi). retired_s : ma voiture a disparu, ou s'est arrêtée à son stand, pour de bon à cet
    instant (`Trace.retired_s`) ; sans arrivée et avant le damier, c'est un abandon, ma course finit là. None si les données ne disent
    rien : on filme alors jusqu'à la fin du replay."""
    race = race or {}
    if race.get("finish_s") is None and retired_s is not None:
        return min(retired_s, race["checkered_s"]) if race.get("checkered_s") is not None else retired_s
    return max((x for x in (race.get("finish_s"), race.get("checkered_s")) if x is not None), default=None)


def marge_de_fin(fin_course_s: float | None, moments: list[dict]) -> float:
    """Secondes filmées après la fin de ma course : la marge réglée, allongée pour qu'un moment commencé avant
    cette fin soit dans la vidéo jusqu'au bout. La dernière image sort jusqu'à 0,9 s avant l'arrêt demandé
    (Red Bull Ring, 23 et 25/12), d'où `RESERVE_FIN_S`."""
    marge = config().capture.marge_apres_damier_s
    if fin_course_s is None:
        return marge
    return max([marge, *(m["end_s"] - fin_course_s + RESERVE_FIN_S for m in moments if m["start_s"] <= fin_course_s)])


def rien_a_filmer(t: float, fin_course_s: float | None, marge_s: float, presente: bool) -> bool:
    """La capture peut s'arrêter : course finie depuis `marge_s`, ou finie et ma voiture n'est plus
    en piste (iRacing montre alors un écran noir)."""
    return fin_course_s is not None and t >= fin_course_s and (t >= fin_course_s + marge_s or not presente)


def choisir_camera(voulue: str, groupes: dict[str, int]) -> str | None:
    """Groupe à utiliser : celui demandé s'il existe et est autorisé, sinon Chase,
    sinon la première caméra autorisée (jamais TV ni vue lointaine)."""
    from .cameras import is_forbidden
    for cand in (voulue, CAMERA_PAR_DEFAUT, "Far Chase", "Rear Chase"):
        if cand and not is_forbidden(cand) and cand.lower() in groupes:
            return cand.lower()
    return next((g for g in groupes if not is_forbidden(g)), None)


# ---------- iRacing ----------
def capture_ratee(m: dict | None, essai: bool = False) -> bool:
    """La course entière est à refilmer : rien de filmé, ou capture coupée (simulateur perdu,
    vidéo illisible). Un essai volontairement court (--course-max-min) n'est pas un échec."""
    return m is None or (not m.get("complete", True) and not essai)


def voiture_presente(ir, car_idx: int | None) -> bool:
    """Ma voiture est dans le décor. Avant son arrivée sur la grille (7 à 52 s après l'ouverture de la
    session de course) et après son retour au garage, iRacing n'a rien à suivre. Inconnu : présente."""
    surfaces = ir["CarIdxTrackSurface"]
    return car_idx is None or not surfaces or surfaces[car_idx] != ABSENTE


def filmer(ir, dossier: Path, camera: str = CAMERA_PAR_DEFAUT, car_number: str = None,
           session_num: int = None, say=print, max_s: float = None, son: str | None = None,
           fin_course_s: float | None = None, marge_s: float | None = None, plan: list[dict] | None = None,
           taille: tuple[int, int] | None = None, time_jumps: list[dict] = ()) -> dict | None:
    """Capture la session de course du début à la fin (ou max_s secondes, pour un essai).
    fin_course_s : fin de ma course (voir fin_de_course), la capture s'arrête `marge_s` après
    (défaut : [capture] marge_apres_damier_s) ; sans, fin du replay.
    plan : plan de caméras de toute la course (`race_camera_plan` de moments.json) ; sans, la
    caméra `camera` du début à la fin.
    son : id de la sortie audio virtuelle où joue iRacing (iretro.son_capture), enregistrée et
    remise dans la vidéo.
    taille : (largeur, hauteur) attendue de l'image ; une autre est dite au journal.
    time_jumps : trous du replay (`Trace.time_jumps`). Renvoie le manifeste, ou None."""
    import irsdk
    from contextlib import nullcontext
    from .enregistreur_son import DureeInconnue, Enregistreur, duree_video, remettre_son, taille_video
    from .iracing.car_recorder import CarRecorder
    from .iracing.videos import discard_interrupted_capture, new_files, snapshot, wait_new_file
    from .scan_replay import attendre_temps_frais, race_session_num, seek
    from .common import player_car

    marge_s = config().capture.marge_apres_damier_s if marge_s is None else marge_s
    dossier.mkdir(parents=True, exist_ok=True)
    sn = race_session_num(ir) if session_num is None else session_num
    car_number = str(car_number or player_car(ir).get("car_number") or "")
    groupes = camera_group_nums(ir)
    nom_cam = choisir_camera(camera, groupes)
    if not car_number or nom_cam is None:
        say("Course entière : voiture ou caméra introuvable.")
        return None
    prevu = plan_resolu(plan, groupes, nom_cam)
    noms = {str(g.get("GroupName", "")).lower(): g.get("GroupName") for g in (ir["CameraInfo"] or {}).get("Groups", [])}
    premiere = camera_a(prevu, 0.0, nom_cam)
    if prevu:
        say(f"Course entière : plan de caméras de la course ({len(prevu)} plans, "
            f"{', '.join(sorted({noms.get(g, g) for _, _, g in prevu}))}), voiture n°{car_number}.")
    else:
        say(f"Course entière : caméra {nom_cam}, voiture n°{car_number}.")
    if time_jumps:
        say(f"Course entière : le jeu s'est figé pendant la course, le replay n'a pas "
            f"{sum(j['to_s'] - j['from_s'] for j in time_jumps):.1f} s ({len(time_jumps)} trou(s)).")

    if not seek(ir, sn, 0):
        say("Course entière : impossible de se placer au début de la course.")
        return None
    ir.cam_switch_num(car_number, groupes[premiere], 0)
    ir.cam_set_state((ir["CamCameraState"] or 0) | irsdk.CameraState.ui_hidden)
    time.sleep(1.0)
    car_idx = ir["CamCarIdx"]
    moi = player_car(ir).get("car_idx")
    reperes_grille = ReperesDeGrille(groupes)

    vdir = IRACING_VIDEOS
    avant = snapshot(vdir)
    ir.replay_set_play_speed(1)
    # Juste après un saut, SessionTime garde un moment l'ancienne valeur (essai du
    # 19/12 : 491 s lu alors que la vidéo partait de 0 s). On attend qu'il avance
    # vraiment à vitesse normale avant de lancer la capture et de noter le début.
    attendre_temps_frais(lambda: ir["SessionTime"])
    releve = CarRecorder(sn)
    releve.start()
    enreg = Enregistreur(son, dossier / f"{NOM_VIDEO}.wav") if son else nullcontext()
    enreg.__enter__()
    capture_lancee = False
    t_ordre = time.perf_counter()
    fin = None
    horloges = EcartHorloges()            # horloge du PC moins celle de la vidéo, pour le son
    coupe = interrompu = False
    changements: list[dict] = []          # caméras réellement filmées : {"t" (temps de session), "group"}
    reperes: list[dict] = []              # ceux d'entre eux qui sont des coupes de repère sur la grille
    t0 = time.time()
    try:
        t_ordre = time.perf_counter()
        ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
        capture_lancee = True
        t_depart = ir["SessionTime"]
        courante = premiere
        changements.append({"t": t_depart, "group": noms.get(courante, courante)})
        t_prec, fige_depuis, verif = t_depart, time.time(), time.time()
        prochain_point = t0 + 300
        while True:
            t, num = ir["SessionTime"], ir["SessionNum"]
            if num is not None and num != sn:
                say("Course entière : session suivante atteinte, la course est finie.")
                break                                  # session suivante : la course est finie
            if t is not None and t != t_prec:
                t_prec, fige_depuis = t, time.time()
                horloges.noter(time.perf_counter(), tape_time(t, time_jumps))   # valeur toute fraîche : elle vient de changer
            elif time.time() - fige_depuis > ARRET_SI_FIGE_S:
                if not getattr(ir, "is_connected", True):
                    say("Course entière : simulateur perdu en cours de capture, course à refilmer.")
                    coupe = True
                elif t is not None:
                    say(f"Course entière : le temps du replay n'avance plus depuis {ARRET_SI_FIGE_S:.0f} s "
                        f"(fin du replay ?), arrêt à {int(t // 60)} min {int(t % 60):02d} s de session.")
                break                                  # fin du replay (ou simulateur perdu)
            if t is not None and rien_a_filmer(t, fin_course_s, marge_s, voiture_presente(ir, moi)):
                say(f"Course entière : ma course est finie, arrêt à {int(t // 60)} min {int(t % 60):02d} s de session.")
                break                                  # course finie : le reste du replay n'est pas filmé
            if max_s and time.time() - t0 > max_s:
                say(f"Course entière : arrêt au bout de {max_s / 60:.0f} min (essai).")
                coupe = True
                break
            prevue = camera_a(prevu, t, nom_cam)
            voulue = reperes_grille.camera(t, voiture_presente(ir, moi), ir["SessionState"], prevue)
            if voulue != courante:
                ir.cam_switch_num(car_number, groupes[voulue], 0)
                changements.append({"t": ir["SessionTime"], "group": noms.get(voulue, voulue)})
                if reperes_grille.depuis is not None:
                    reperes.append(changements[-1])
                courante, verif = voulue, time.time()
            elif time.time() - verif > VERIF_CAMERA_S:
                verif = time.time()
                if ir["CamGroupNumber"] != groupes[courante] or (car_idx is not None and ir["CamCarIdx"] != car_idx):
                    ir.cam_switch_num(car_number, groupes[courante], 0)
            if time.time() > prochain_point and t is not None:
                prochain_point += 300
                say(f"  course entière : {int(t // 60)} min de course filmées")
            time.sleep(PAS_BOUCLE_S)
    except KeyboardInterrupt:
        interrompu = True
        raise
    finally:
        # Toujours arrêter la capture et l'enregistreur, même sur une erreur ou un Ctrl+C.
        try:
            fin = ir["SessionTime"]
            if capture_lancee:
                ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)
                time.sleep(0.5)
            ir.replay_set_play_speed(0)
        finally:
            enreg.__exit__(None, None, None)
            releve.stop()
        if interrompu:          # bouton Arrêter : ni vidéo ni son partiels qui traînent
            discard_interrupted_capture(vdir, avant, [dossier / f"{NOM_VIDEO}.wav"] if son else [], say)

    releve.save(dossier, say)
    # Chaque étape après la capture le dit au journal : si l'une ne répond plus, on sait laquelle.
    say("Course entière : capture arrêtée, attente de la fin d'écriture de la vidéo par iRacing…")
    dernier = wait_new_file(vdir, avant, timeout=180)
    fichiers = new_files(vdir, avant) or ([dernier] if dernier else [])
    if not fichiers:
        say("Course entière : aucun fichier vidéo produit (capture vidéo activée dans iRacing ?)")
        return None
    segments = []
    for i, f in enumerate(fichiers, 1):
        cible = dossier / nom_segment(i, f.suffix.lower())
        if cible.exists():                             # jamais écraser une vidéo
            cible = dossier / f"{cible.stem}-{time.strftime('%Y%m%d-%H%M%S')}{cible.suffix}"
        shutil.move(str(f), cible)
        segments.append({"fichier": relatif(cible), "debut_s": None, "fin_s": None})
    chemins = [dossier / Path(sg["fichier"]).name for sg in segments]
    say(f"Course entière : vidéo rangée ({len(chemins)} fichier(s)), synchronisation avec les données…")
    inconnues = set()

    def duree(f: Path) -> float | None:
        try:
            return duree_video(f)
        except DureeInconnue as err:     # pas illisible pour autant : la vidéo est gardée
            say(f"Course entière : {err}, vidéo gardée.")
            inconnues.add(f)
            return None

    durees = [duree(f) for f in chemins]
    for f in chemins if taille else []:
        if (vue := taille_video(f)) not in (None, taille):
            say(f"Attention : {f.name} est en {vue[0]}x{vue[1]} au lieu de {taille[0]}x{taille[1]}.")
    # Le premier morceau est daté par les changements de caméra ; les suivants le suivent sans trou (dater_segments).
    ecart_horloges = horloges.ecart()
    estime = t_ordre + RETARD_CAPTURE_COURSE_S - ecart_horloges if ecart_horloges is not None else None

    def a_la_video(coupes: list[dict]) -> list[dict]:
        return [{**c, "t": tape_time(c["t"], time_jumps)} for c in coupes if c.get("t") is not None]

    debut, synchro, controle = caler(chemins[0], durees[0], estime, a_la_video(reperes),
                                     a_la_video([c for c in changements[1:] if c not in reperes]), say)
    if horloges.derive() > ECART_SYNCHRO_S:
        say(f"Course entière : le replay s'est figé en cours de capture, son décalé par endroits "
            f"(jusqu'à {horloges.derive():.2f} s).")
    # La 1re image, à l'horloge du PC : là où le son enregistré doit commencer.
    t_image0 = debut + ecart_horloges if debut is not None else t_ordre + RETARD_CAPTURE_COURSE_S
    segments[0]["debut_s"] = round(float(session_time(debut, time_jumps)), 3) if debut is not None else None
    segments[0]["synchro"] = synchro
    segments[-1]["fin_s"] = round(float(fin), 3) if fin is not None else None
    dater_segments(segments, durees, time_jumps)
    if son and enreg.prise is None:
        say(f"Course entière : son non enregistré ({enreg.erreur}).")
    elif son and enreg.prise.muette:
        # iRacing jouait ailleurs que sur la sortie virtuelle. Sa propre capture enregistre la sortie par défaut :
        # elle a peut-être le son, un silence posé par-dessus l'effacerait.
        say("Attention : aucun son d'iRacing sur la sortie virtuelle, la vidéo garde celui de sa propre capture.")
        enreg.prise.wav.unlink(missing_ok=True)
    elif son:
        say("Course entière : remise du son enregistré dans la vidéo…")
        # Les morceaux se suivent sans trou : chacun commence où le précédent finit.
        t = t_image0
        for f, d in zip(chemins, durees):
            try:
                remettre_son(f, enreg.prise, t, retard_s=RETARD_SON_S, garder_wav=True)
            except RuntimeError as e:
                say(f"Course entière : {e}")
            if d is None:
                break
            t += d
        enreg.prise.wav.unlink(missing_ok=True)
    illisibles = [sg["fichier"] for sg, d, f in zip(segments, durees, chemins) if d is None and f not in inconnues]
    if inconnues:
        coupe = True                      # durée inconnue : pas datée, la course est à refaire
    if illisibles:
        # Capture interrompue (simulateur fermé ou planté) : vidéo sans index, illisible.
        # Un fichier corrompu ne se garde pas (décision de Quentin du 20/12 : la règle « ne
        # jamais supprimer de vidéo » vaut pour les vidéos lisibles). La course reste à refilmer.
        for f in illisibles:
            (dossier / Path(f).name).unlink(missing_ok=True)
        say(f"Course entière : vidéo illisible supprimée ({', '.join(Path(f).name for f in illisibles)}), "
            "course à refilmer.")
        coupe = True
    cams = [{"t": round(float(c["t"]), 3), "group": c["group"]} for c in changements if c.get("t") is not None]
    m = manifeste(segments, noms.get(premiere, premiere), car_number, sn, complete=not coupe,
                  camera_changes=cams if len(cams) > 1 else None, sync_check=controle, time_jumps=time_jumps)
    FULL_RACE.write(dossier, m)
    say(f"Course entière : {len(segments)} fichier(s), {(time.time() - t0) / 60:.0f} min de capture"
        + (f", {len(cams)} plans de caméra." if prevu else "."))
    return m


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path)
    p.add_argument("--camera", default=CAMERA_PAR_DEFAUT)
    a = p.parse_args()
    ir = connect(timeout_s=10)
    if ir is None:
        raise SystemExit("iRacing ne répond pas : ouvrir le replay d'abord.")
    trace = a.dossier / TRACE.filename
    if filmer(ir, a.dossier, a.camera, plan=plan_de_moments(a.dossier),
              time_jumps=load(trace).time_jumps if trace.exists() else ()) is None:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
