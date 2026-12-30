"""Rattacher un .ibt à sa course et en garder les voies utiles.

Un .ibt couvre tout le temps passé dans la voiture : il peut contenir les
essais, la qualification et la course, et une course peut se répartir sur
plusieurs fichiers (sortie de la voiture puis retour). On garde, pour la
session de course seulement, les voies utiles au pilotage, renommées et
arrondies, dans `courses/<course>/telemetrie.json.gz` : ce fichier est la
donnée durable (le .ibt d'origine peut être effacé ou déplacé), avec la même
horloge que les vidéos (secondes de session).

Rattachement d'un .ibt à une course (course.json) :
  1. même numéro de sous-session iRacing (`SubSessionID`) et le fichier
     contient la session de course (`SessionNum`) ;
  2. sinon (sous-session inconnue d'un côté : course hors ligne, contre l'IA) : même
     circuit, fichier commencé moins de 12 h avant ou après la course, et mes passages
     de la ligne aux mêmes instants que dans la course.
"""
from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from ..compat import iracing_info
from ..formats import TELEMETRY
from .ibt import FormatIbtInvalide, Ibt
from .pilotage import passages_ligne

FORMAT, VERSION, FICHIER = TELEMETRY.name, TELEMETRY.version, TELEMETRY.filename
ECART_DATE_MAX_H = 12
ECART_LIGNE_S = 0.2     # mes passages de la ligne, télémétrie contre replay : 0,02 s au plus sur 7 vraies courses

# nom dans le .ibt -> (voie gardée, conversion, décimales) ; clés en anglais (règle des nouveaux formats)
VOIES = {
    "SessionTime": ("t", 1.0, 3),
    "LapDistPct": ("lap_pct", 1.0, 5),
    "Lap": ("lap", None, None),
    "Speed": ("speed_kmh", 3.6, 2),
    "ThrottleRaw": ("throttle", 1.0, 3),    # (1.5) ma pédale : Throttle y ajoute le coup de gaz que la voiture donne seule quand je rétrograde
    "Brake": ("brake", 1.0, 3),
    "Clutch": ("clutch", 1.0, 3),
    "SteeringWheelAngle": ("steering_deg", 57.29577951308232, 1),
    "Gear": ("gear", None, None),
    "RPM": ("rpm", 1.0, 0),
    "PlayerTrackSurface": ("track_surface", None, None),
    "OnPitRoad": ("on_pit_road", None, None),
    "BrakeABSactive": ("abs_active", None, None),
    "LatAccel": ("lat_accel_g", 1 / 9.80665, 3),
    "LongAccel": ("long_accel_g", 1 / 9.80665, 3),
    "Lat": ("lat", 1.0, 7),
    "Lon": ("lon", 1.0, 7),
    "Alt": ("alt_m", 1.0, 2),
    "FuelLevel": ("fuel_l", 1.0, 2),
    "PlayerCarMyIncidentCount": ("incident_count", None, None),   # (1.2) mes contacts : events/impacts.py
    # mouvements de la voiture et roues (1.1) : équilibre et blocages (techniques.py)
    "YawRate": ("yaw_rate_deg_s", 57.29577951308232, 2),
    "VelocityX": ("velocity_x_ms", 1.0, 3),
    "VelocityY": ("velocity_y_ms", 1.0, 3),
    # charge portée, relief et sol (1.3) : repères de la voiture (car.py)
    "VertAccel": ("vert_accel_g", 1 / 9.80665, 3),
    "Pitch": ("pitch_deg", 57.29577951308232, 2),
    "Roll": ("roll_deg", 57.29577951308232, 2),
    "PlayerTrackSurfaceMaterial": ("surface_material", None, None),
    # hauteur de caisse à chaque roue (1.4) : l'appui qui l'écrase (car.py)
    "LFrideHeight": ("lf_height_mm", 1000.0, 1),
    "RFrideHeight": ("rf_height_mm", 1000.0, 1),
    "LRrideHeight": ("lr_height_mm", 1000.0, 1),
    "RRrideHeight": ("rr_height_mm", 1000.0, 1),
    "LFspeed": ("lf_speed_kmh", 3.6, 1),
    "RFspeed": ("rf_speed_kmh", 3.6, 1),
    "LRspeed": ("lr_speed_kmh", 3.6, 1),
    "RRspeed": ("rr_speed_kmh", 3.6, 1),
    "LFbrakeLinePress": ("lf_brake_bar", 1.0, 2),
    "RFbrakeLinePress": ("rf_brake_bar", 1.0, 2),
    "LRbrakeLinePress": ("lr_brake_bar", 1.0, 2),
    "RRbrakeLinePress": ("rr_brake_bar", 1.0, 2),
}


def dossier_ibt_defaut() -> Path:
    """Dossier où iRacing écrit les .ibt : réglage `dossiers.telemetrie` de config.toml
    (variable IRETRO_TELEMETRIE), par défaut <Documents réel>/iRacing/telemetry."""
    from ..config import config
    return Path(config().dossiers.telemetrie)


def longueur_m(session: dict) -> float | None:
    m = re.match(r"\s*([\d.]+)\s*(km|mi)?", str((session.get("WeekendInfo") or {}).get("TrackLength") or ""))
    if not m:
        return None
    x = float(m.group(1)) * (1609.344 if m.group(2) == "mi" else 1000.0)
    return x or None


def _moi(session: dict) -> dict:
    """Ma ligne parmi les pilotes d'une séance."""
    drv = session.get("DriverInfo") or {}
    return next((d for d in drv.get("Drivers") or [] if d.get("CarIdx") == drv.get("DriverCarIdx")), {})


def infos(chemin: Path, sessions: bool = True) -> dict | None:
    """Ce qu'il faut pour rattacher un .ibt : sous-session, circuit, date, plage
    de SessionTime et (si sessions) les numéros de session présents dans les
    données. Sans sessions, seuls l'en-tête et le YAML sont lus : c'est rapide,
    même sur un dossier de centaines de .ibt. None si le fichier est illisible."""
    try:
        with Ibt(chemin) as f:
            wk = f.session.get("WeekendInfo") or {}
            nums = sorted(set(f.voies(["SessionNum"]).get("SessionNum", []))) if sessions else None
            return {"chemin": Path(chemin), "subsession_id": wk.get("SubSessionID"), "circuit_id": wk.get("TrackID"),
                    "car_idx": (f.session.get("DriverInfo") or {}).get("DriverCarIdx"), "car_id": _moi(f.session).get("CarID"),
                    "date": f.date, "debut_s": f.debut_s, "fin_s": f.fin_s, "sessions": nums,
                    "enregistrements": f.nb_enregistrements}
    except (OSError, FormatIbtInvalide, ValueError):
        return None


def _date_course(manifeste: dict) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(manifeste.get("date")))
    except ValueError:
        return None
    return d if d.tzinfo else d.astimezone()     # heure locale du PC qui a fait la course


def _sub(x) -> int | None:
    try:
        return int(x) or None          # 0 : course hors ligne, sous-session inconnue
    except (TypeError, ValueError):
        return None


def correspond(info: dict, manifeste: dict) -> str | None:
    """Comment le .ibt correspond à la course : "sous-session", "circuit et date",
    ou None. La session de course n'est vérifiée que si `info` liste les sessions
    (un .ibt sans voie SessionNum n'est pas écarté pour autant)."""
    session = manifeste.get("session") or {}
    num = session.get("num_session_course")
    if num is not None and info.get("sessions") and num not in info["sessions"]:
        return None
    car = (manifeste.get("pilote") or {}).get("car_idx")
    if None not in (car, info.get("car_idx")) and car != info["car_idx"]:
        return None                    # la même course racontée de la place d'un autre pilote (`iretro.spectator`)
    sub_c, sub_i = _sub(session.get("subsession_id")), _sub(info["subsession_id"])
    if sub_c and sub_i:
        return "sous-session" if sub_c == sub_i else None
    circuit = (manifeste.get("circuit") or {}).get("id")
    if circuit is None or info["circuit_id"] is None or int(circuit) != int(info["circuit_id"]):
        return None
    dc, di = _date_course(manifeste), info["date"]
    if dc and di and abs((dc - di).total_seconds()) <= ECART_DATE_MAX_H * 3600:
        return "circuit et date"
    return None


def mes_tours(manifeste: dict) -> list[dict]:
    """Mes tours de course.json, ceux dont le début et la fin sont datés."""
    moi = (manifeste.get("pilote") or {}).get("car_idx")
    for v in manifeste.get("voitures") or []:
        if v.get("car_idx") == moi:
            return [t for t in v.get("tours") or [] if t.get("debut_s") is not None and t.get("fin_s") is not None]
    return []


def _meme_course(chemin: Path, manifeste: dict) -> bool:
    """Rattachement par circuit et date : plusieurs courses le même soir sur le même circuit (hors ligne, contre
    l'IA) peuvent correspondre. Mes passages de la ligne tranchent : ceux de course.json qui tombent pendant ce
    fichier s'y retrouvent, sauf un tour que le replay me compte pendant un remorquage. Un fichier où je ne boucle
    aucun tour n'est pas gardé : rien ne dit de quelle course il vient."""
    num = (manifeste.get("session") or {}).get("num_session_course")
    with Ibt(chemin) as f:
        voies = f.voies(["SessionNum", "SessionTime", "LapDistPct"])
    temps, nums, pct = (voies.get(nom) or [] for nom in ("SessionTime", "SessionNum", "LapDistPct"))
    course = [i for i in range(len(pct)) if num is None or not nums or nums[i] == num]
    if not course:
        return False
    vus = [t for _, t in passages_ligne([temps[i] for i in course], [pct[i] if 0.0 <= pct[i] <= 1.0 else None for i in course])]
    attendus = [tour["fin_s"] for tour in mes_tours(manifeste) if temps[course[0]] <= tour["fin_s"] <= temps[course[-1]]]
    trouves = sum(any(abs(t - x) <= ECART_LIGNE_S for x in vus) for t in attendus)
    return trouves > 0 and 2 * trouves >= len(attendus)


def trouver(manifeste: dict, dossier_ibt: Path | None = None) -> list[Path]:
    """Les .ibt de la course, du plus ancien au plus récent. Un premier tri sur
    l'en-tête seul écarte vite les autres courses ; les sessions ne sont lues
    que dans les fichiers qui restent."""
    dossier_ibt = Path(dossier_ibt or dossier_ibt_defaut())
    if not dossier_ibt.is_dir():
        return []
    par_mode: dict[str, list[dict]] = {"sous-session": [], "circuit et date": []}
    for p in sorted(dossier_ibt.glob("*.ibt")):
        i = infos(p, sessions=False)
        if not i or not correspond(i, manifeste):
            continue
        i = infos(p)
        mode = correspond(i, manifeste) if i else None
        if mode:
            par_mode[mode].append(i)
    trouves = par_mode["sous-session"] or [i for i in par_mode["circuit et date"] if _meme_course(i["chemin"], manifeste)]
    trouves.sort(key=lambda i: (i["date"] or datetime.min.replace(tzinfo=timezone.utc), i["chemin"].name))
    return [i["chemin"] for i in trouves]


def _empreinte(chemin: Path) -> str:
    h = hashlib.sha1()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def _poids(reglages, roue: str | None = None):
    """(roue, poids) de chaque roue dans la feuille de réglages, quel que soit l'endroit où la voiture les range."""
    for cle, val in (reglages.items() if isinstance(reglages, dict) else ()):
        if isinstance(val, dict):
            yield from _poids(val, cle if cle in ("LeftFront", "RightFront", "LeftRear", "RightRear") else roue)
        elif cle == "CornerWeight" and roue and (m := re.match(r"\s*(\d+(?:\.\d+)?)", str(val))):
            yield roue, float(m.group(1))


def part_avant(session: dict) -> float | None:
    """Part du poids portée par les roues avant, d'après la feuille de réglages d'iRacing ; None si elle ne la donne pas."""
    poids = dict(_poids(session.get("CarSetup")))
    if len(poids) != 4 or not all(poids.values()):
        return None
    part = (poids["LeftFront"] + poids["RightFront"]) / sum(poids.values())
    return round(part, 4) if 0.3 <= part <= 0.75 else None


def extraire(fichiers: list[Path], num_session: int | None, course_id: str) -> dict:
    """Document telemetrie.json.gz à partir des .ibt de la course (session de course seulement)."""
    voies: dict[str, list] = {nom: [] for nom, _, _ in VOIES.values()}
    sources, session, freq = [], {}, None
    for chemin in fichiers:
        with Ibt(chemin) as f:
            session = session or f.session
            freq = freq or f.frequence_hz
            brut = f.voies([*VOIES, "SessionNum", "Throttle"])
            nums = brut.pop("SessionNum", None)
            brut.setdefault("ThrottleRaw", brut.get("Throttle"))
            garder = [i for i in range(len(brut.get("SessionTime", [])))
                      if num_session is None or nums is None or nums[i] == num_session]
            for nom_ibt, (nom, conv, nd) in VOIES.items():
                col = brut.get(nom_ibt)
                if col is None:
                    voies[nom].extend([None] * len(garder))
                elif conv is None:
                    voies[nom].extend(int(col[i]) for i in garder)
                elif nom == "lap_pct":
                    # -1 quand la voiture n'est pas en piste (remorquage, retour au stand) : inconnu,
                    # sinon il passerait pour un passage de la ligne
                    voies[nom].extend(round(col[i], nd) if 0.0 <= col[i] <= 1.0 else None for i in garder)
                else:
                    voies[nom].extend(round(col[i] * conv, nd) for i in garder)
            sources.append({"file": chemin.name, "path": str(chemin), "size": chemin.stat().st_size,
                            "sha1": _empreinte(chemin), "date": f.date.isoformat() if f.date else None,
                            "records": f.nb_enregistrements, "kept": len(garder), "ibt_version": f.version})
    # plusieurs fichiers : remis dans l'ordre du temps
    ordre = sorted(range(len(voies["t"])), key=voies["t"].__getitem__)
    if ordre != list(range(len(ordre))):
        voies = {k: [v[i] for i in ordre] for k, v in voies.items()}
    voies = {k: v for k, v in voies.items() if any(x is not None for x in v)}
    wk = session.get("WeekendInfo") or {}
    drv, moi = session.get("DriverInfo") or {}, _moi(session)
    return {
        "format": TELEMETRY.name, "version": TELEMETRY.version, "race": course_id,
        "extracted": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
        "iracing": iracing_info(session),
        "sources": sources, "rate_hz": freq, "session_num": num_session,
        "track": {"id": wk.get("TrackID"), "name": wk.get("TrackDisplayName"),
                  "config": wk.get("TrackConfigName"), "length_m": longueur_m(session)},
        "subsession_id": wk.get("SubSessionID"), "car": moi.get("CarScreenName"),
        # ce qui dit de quelle voiture il s'agit, à quelle version de sa physique (1.3) : banque de références
        "vehicle": {"id": moi.get("CarID"), "path": moi.get("CarPath"), "version": drv.get("DriverCarVersion"),
                    "category": wk.get("Category"), "front_weight": part_avant(session)},
        "channels": voies,
    }


def ecrire(dossier: Path, doc: dict) -> Path:
    return TELEMETRY.write(dossier, doc)


def complete(telem: dict) -> bool:
    """Extraite par cette version de l'outil : aucune voie ajoutée depuis ne peut manquer."""
    return telem.get("version") == VERSION


def charger(dossier: Path) -> dict | None:
    """telemetrie.json.gz relu ; None s'il est absent, abîmé ou d'une version incompatible."""
    return TELEMETRY.read(dossier)
