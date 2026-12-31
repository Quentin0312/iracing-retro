"""Vue « Une course » de l'appli : ce que la page montre, tiré des fichiers de la course.

Le serveur local (`iretro.server`) répond à l'appli avec ce document. Il ne lit que des fichiers
durables, par `iretro.formats` (course.json, positions.json.gz, circuit.json, events.json) : rien ne
dépend du replay ni de la chaîne de capture. Il ne détecte rien : la pression et l'attaque ou la
défense probable de mes tours viennent de `events.json` (brique `iretro.events`). Il ne met rien en forme (pas de texte, pas de couleur) : l'appli
écrit les libellés en français ; ici on calcule seulement les valeurs.

Contrat : docs/api.md et docs/schemas/race-view.schema.json (types de l'appli générés depuis le
schéma). Tous les temps sont en secondes de session, comme dans course.json : la vidéo, la carte,
la frise et le graphique des positions se calent tous sur cette horloge.

Bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

import bisect
from itertools import groupby
from pathlib import Path

from . import weather
from .events import Settings
from .events.gaps import NeighbourGaps, Reach, lap_context, standing_gap_s
from .corner_names import corner_name
from .actions import MOMENT_LONG_S, PASS_LEAD_S, START_LEAD_S, actions, clip_window
from .formats import (ANALYSE, CIRCUIT, COURSE, DRIVEN_LAP, DRIVING, EVENTS, POSITIONS, REFERENCE_GAP, SEEN_LAPS, TELEMETRY, TRACK_EDGES, TRACK_PHOTO,
                      circuit_folder, time_jumps)
from .formats.events import shown_events
from .formats.telemetrie import TECHNIQUES
from .trace import IN_PIT_STALL, Standing, waiting_in_pits
from .values import rounded

VERSION = "3.10"
HIGHLIGHT_JOIN_S = 2.0  # deux moments forts plus proches que cela s'enchaînent sans coupe
TIMELINE_STEP_S = 1.0   # un échantillon par seconde ; l'appli interpole entre deux
CLOCK_SLACK_S = 2.0     # la télémétrie et le replay ne s'arrêtent pas au même dixième
STEADY_S = 3.0          # une place tenue moins longtemps que cela ne se montre pas
VIDEO_SUFFIXES = (".mp4", ".mkv", ".webm", ".mov")


def timeline(positions: dict, me: int, start_s: float, end_s: float, laps: int | None, ref_lap_s: float,
             finish_s: dict[int, float], green_s: float | None = None, grid: dict[int, int] | None = None,
             step_s: float = TIMELINE_STEP_S) -> dict:
    """Ma position, mon tour et mes écarts avec les voitures devant et derrière, et l'avancement de
    chaque voiture sur le tour (pour la carte), une fois par `step_s` entre start_s et end_s.
    `finish_s` : l'arrivée de chaque voiture (`damier_s`), après laquelle sa place ne bouge plus.
    Jusqu'au feu vert (`green_s`), l'ordre est celui de la grille (`grid`) : en départ lancé sur deux
    files, ma voisine de file peut être quelques mètres devant sans m'avoir pris de place."""
    t = positions.get("t") or []
    cars = {int(k): v.get("distance") or [] for k, v in (positions.get("voitures") or {}).items()}
    out = {"start_s": rounded(start_s, 2), "step_s": step_s, "position": [], "lap": [],
           "ahead": [], "ahead_position": [], "gap_ahead_s": [], "behind": [], "behind_position": [], "gap_behind_s": [],
           "cars": {str(c): [] for c in cars}}
    if not t or me not in cars:
        return out
    reach = {c: Reach(t, d) for c, d in cars.items()}
    pits = {int(k): v.get("stand") or [] for k, v in (positions.get("voitures") or {}).items()}
    standing = Standing(t, cars, finish_s, waiting_in_pits(t, cars, pits, start_s if green_s is None else green_s))
    on_grid = {place: c for c, place in (grid or {}).items() if c in cars}
    slot = (grid or {}).get(me)
    n = int((end_s - start_s) / step_s) + 1
    for i in range(max(0, n)):
        ts = start_s + i * step_s
        k = min(max(bisect.bisect_left(t, ts), 0), len(t) - 1)
        if k > 0 and abs(t[k - 1] - ts) < abs(t[k] - ts):
            k -= 1
        here = {c: d[k] for c, d in cars.items() if k < len(d) and d[k] is not None}
        for c in cars:
            v = here.get(c)
            out["cars"][str(c)].append(None if v is None else round(v % 1.0, 4))
        position = standing.position(me, k)
        if position is None:
            for key in ("position", "lap", "ahead", "ahead_position", "gap_ahead_s", "behind", "behind_position", "gap_behind_s"):
                out[key].append(None)
            continue
        lap = standing.lap(me, k)
        out["lap"].append(min(lap, laps) if laps else lap)
        ahead, behind = on_road = standing.neighbours(me, k)
        # pas toujours ma place ± 1 : une voiture qui a quitté la course garde la sienne sans être ma voisine
        places = [None if c is None else standing.position(c, k) for c in on_road]
        if slot is not None and green_s is not None and ts <= green_s:
            position, ahead, behind = slot, on_grid.get(slot - 1), on_grid.get(slot + 1)
            places = [None if ahead is None else slot - 1, None if behind is None else slot + 1]
        out["position"].append(position)
        out["ahead"].append(ahead)
        out["behind"].append(behind)
        out["ahead_position"].append(places[0])
        out["behind_position"].append(places[1])
        # Un écart n'a de sens qu'avec la voiture qui me précède ou me suit vraiment sur la piste.
        out["gap_ahead_s"].append(rounded(standing_gap_s(standing, reach[ahead], ahead, me, k, ref_lap_s), 2)
                                  if ahead is not None and ahead == on_road[0] else None)
        out["gap_behind_s"].append(rounded(standing_gap_s(standing, reach[me], me, behind, k, ref_lap_s), 2)
                                   if behind is not None and behind == on_road[1] else None)
    return steady(out)


def steady(timeline: dict) -> dict:
    """Sans les places tenues moins de `STEADY_S`, que deux voitures collées s'échangent d'une image à
    l'autre : mes voisins et leurs écarts attendent avec ma place, pour que tout ce qui montre le
    classement (la courbe, le tableau autour de moi, la carte) dise la même chose au même instant."""
    kept = ("position", "ahead", "ahead_position", "gap_ahead_s", "behind", "behind_position", "gap_behind_s")
    raw, out = timeline["position"], {**timeline, **{k: list(timeline[k]) for k in kept}}
    shown = None   # le dernier instant dont la place se montre
    start = 0
    for position, run in groupby(raw):
        end = start + len(list(run))
        if position is not None:
            if shown is None or position == raw[shown] or (end - start) * timeline["step_s"] >= STEADY_S or end == len(raw):
                shown = end - 1
            else:
                for k in kept:
                    out[k][start:end] = [timeline[k][shown]] * (end - start)
        start = end
    return out


def lap_places(laps: list[dict], grid: int | None) -> list[dict]:
    """Pour chaque tour d'une voiture (course.json) : sa place à la fin du tour, et les places gagnées
    (positif) ou perdues pendant ce tour ; le premier tour se compte depuis la grille."""
    out, previous = [], grid
    for lap in laps:
        pos = lap.get("position")
        out.append({"position": pos, "places": (previous - pos) if previous is not None and pos is not None else None})
        previous = pos if pos is not None else previous
    return out


def my_laps(car: dict, grid: int | None) -> list[dict]:
    """Mes tours, avec les places gagnées (positif) ou perdues sur le tour, le meilleur tour et
    les meilleurs secteurs (calculés sur les tours propres, comme le tour théorique)."""
    laps = car.get("tours") or []
    summary = car.get("resume") or {}
    best_n = summary.get("meilleur_tour_n")
    best_sectors = summary.get("meilleurs_secteurs_s") or []
    out = []
    for lap, places in zip(laps, lap_places(laps, grid)):
        sectors = lap.get("secteurs_s") or []
        out.append({
            "n": lap["n"],
            "time_s": rounded(lap.get("temps_officiel_s") or lap.get("temps_s")),
            "sectors_s": [rounded(s) for s in sectors],
            **places,
            "start_s": rounded(lap.get("debut_s"), 2),
            "end_s": rounded(lap.get("fin_s"), 2),
            "clean": bool(lap.get("propre")),
            "pit": bool(lap.get("stand")),
            # sortie de piste notée par iRacing (course.json 1.3), sinon le relevé du replay
            "off_track": "off_track" in lap["incident_events"] if lap.get("incident_events") is not None
            else bool(lap.get("hors_piste")),
            "best": lap["n"] == best_n,
            "best_sectors": [bool(lap.get("propre")) and j < len(best_sectors) and s is not None
                             and best_sectors[j] is not None and abs(s - best_sectors[j]) < 5e-4
                             for j, s in enumerate(sectors)],
        })
    return out


def clip_of(e: dict, course: dict) -> str | None:
    """Le clip du résumé qui montre l'instant fort d'un événement, d'après le temps (les numéros des
    moments du résumé, fixés à la capture, ne suivent pas forcément ceux d'events.json)."""
    t = e.get("peak_s") if e.get("peak_s") is not None else e.get("start_s")
    if t is None:
        return None
    return next((c.get("id") for c in course.get("clips") or []
                 if c.get("debut_s") is not None and c.get("fin_s") is not None and c["debut_s"] <= t <= c["fin_s"]), None)


def moments(events: dict | None, course: dict) -> list[dict]:
    """Les moments de la frise : tous les événements de ma course (`events.json`), pas seulement ceux
    du résumé (règle 6 de la conception), tels que `formats.events.shown_events` les donne (`part_of`,
    places d'une cause avec ses conséquences). `clip` : le clip du résumé qui montre son instant
    fort, sinon null. `play_from_s` : où lancer la vidéo pour le voir arriver (`clips`)."""
    out, windows = [], clips(events, course)
    for e in shown_events(events):
        opponent = e.get("opponent") or {}
        out.append({
            "id": e["id"], "kind": e.get("kind"), "tags": list(e.get("tags") or []),
            "start_s": rounded(e.get("start_s"), 2), "end_s": rounded(e.get("end_s"), 2),
            "peak_s": rounded(e.get("peak_s"), 2), "play_from_s": rounded(windows.get(e["id"], (None,))[0], 2), "lap": e.get("lap"),
            "opponent": opponent.get("name"), "opponent_car_idx": opponent.get("car_idx"),
            "position_before": e.get("position_before"), "position_after": e.get("position_after"),
            "part_of": e["part_of"], "counted": e.get("counted"), "my_reaction": e.get("my_reaction"),
            "time_lost_s": rounded(e.get("time_lost_s"), 2),
            "clip": clip_of(e, course),
        })
    return out


def _media(rel: str | None, root: Path) -> str | None:
    """Chemin d'une vidéo relatif à iRacingRetro/, s'il existe sur le disque."""
    if not rel or not str(rel).lower().endswith(VIDEO_SUFFIXES):
        return None
    return rel if (root / rel).is_file() else None


def videos(course: dict, root: Path) -> dict:
    """Les deux vidéos de la page. Résumé : les clips bruts (sans overlay) mis bout à bout, chacun
    avec le temps de session de sa première image ; l'appli dessine l'overlay par-dessus.
    Course entière : ses segments (iRacing coupe parfois la capture en plusieurs fichiers), et les trous du replay."""
    summary = []
    for clip in course.get("clips") or []:
        path = _media(clip.get("fichier"), root)
        if path is None or clip.get("debut_s") is None or clip.get("fin_s") is None:
            continue
        summary.append({"id": clip.get("id"), "path": path, "moments": list(clip.get("moments") or []),
                        "start_s": rounded(clip["debut_s"], 2), "end_s": rounded(clip["fin_s"], 2),
                        "video_start_s": rounded(clip.get("video_debut_s") if clip.get("video_debut_s") is not None
                                                else clip["debut_s"], 3)})
    full = []
    whole = (course.get("videos") or {}).get("course_entiere") or {}
    segments, jumps = whole.get("segments") or ([whole] if whole.get("fichier") else []), time_jumps(course)
    for seg in segments:
        path = _media(seg.get("fichier"), root)
        if path is None or seg.get("video_debut_s") is None:
            continue
        full.append({"path": path, "video_start_s": rounded(seg["video_debut_s"], 3),
                     "video_end_s": rounded(seg.get("video_fin_s"), 3)})
    return {"summary": summary, "full": full, **({"time_jumps": jumps} if jumps else {})}


def clips(events: dict | None, course: dict | None = None) -> dict[str, tuple[float, float]]:
    """L'extrait qui montre chaque moment, l'action arrivant vite : mes belles actions comme dans « Mes
    moments » (`clip_window`) ; mes autres moments (fautes, dépassements subis) avec la même avance ; un
    départ, des feux à la fin de l'extrait le plus long ; une bataille où il ne se passe rien se montre en entier.
    Un contact se montre depuis le début du moment filmé (`course`, à défaut celui de l'événement) : son
    instant fort est celui où je perds ma vitesse, plusieurs secondes après le choc."""
    filmed = {m["event_id"]: m for m in (course or {}).get("moments") or []
              if m.get("event_id") and m.get("start_s") is not None and m.get("end_s") is not None}
    out = {a["id"]: clip_window(a) for a in actions(events)}
    for e in shown_events(events):
        if e["id"] in out or e.get("start_s") is None or e.get("end_s") is None:
            continue
        start, end, kind = e["start_s"], e["end_s"], e.get("kind")
        peak = e["peak_s"] if e.get("peak_s") is not None else start
        if kind == "start":
            start, end = max(start, peak - START_LEAD_S), min(end, peak + MOMENT_LONG_S)
        elif kind == "incident" and (e.get("my_reaction") == "contact" or "probable_contact" in (e.get("tags") or [])):
            # events.json peut avoir été refait depuis (nouvelles règles) avec d'autres id : le même instant, sinon rien
            clip = filmed.get(e["id"])
            if clip and clip["start_s"] <= end and clip["end_s"] >= start:
                start = min(start, clip["start_s"])
        elif kind != "battle":
            start = max(start, peak - PASS_LEAD_S)
        out[e["id"]] = (start, end)
    shown = shown_events(events)
    dodges = {e["id"] for e in shown if e.get("kind") in ("avoidance", "overtake")}
    for e in shown:   # ma sortie de piste en évitant un incident se voit avec lui
        whole = out.get(e["part_of"])
        if e["id"] in out and whole and e["part_of"] in dodges and e.get("kind") in ("off_track", "mistake"):
            out[e["part_of"]] = (min(whole[0], out[e["id"]][0]), max(whole[1], out[e["id"]][1]))
    return out


def highlights(events: dict | None, course: dict | None = None) -> list[dict]:
    """Ce que « uniquement les moments forts » enchaîne, dans l'ordre et sans chevauchement : l'extrait de
    chaque moment que la page montre seul (`clips`). Une bataille où il ne se passe rien reste dans la
    course entière."""
    mine = {a["id"] for a in actions(events)}
    windows = clips(events, course)
    kept = [windows[e["id"]] for e in shown_events(events)
            if e["id"] in windows and (e["id"] in mine or (e["part_of"] is None and e.get("kind") != "battle"))]
    out: list[dict] = []
    for start, end in sorted(kept):
        if out and start <= out[-1]["end_s"] + HIGHLIGHT_JOIN_S:
            out[-1]["end_s"] = max(out[-1]["end_s"], rounded(end, 2))
        else:
            out.append({"start_s": rounded(start, 2), "end_s": rounded(end, 2)})
    return out


def corners(analyse: dict | None, circuit_id: int | None = None) -> list[dict]:
    """Les virages de l'analyse, avec mon temps médian et mon écart aux pilotes de mon niveau (positif :
    plus lent). `gap_s` est l'écart à rythme égal de perf/analyse.py (`comparaison`), le même que
    La semaine : toute ma classe ramenée à mon rythme, donc jamais vide faute de pilote au même chrono."""
    if not analyse:
        return []
    cut = (analyse.get("decoupage") or {}).get("virages") or []
    mine = {v["virage"]: v for v in analyse.get("virages") or []}
    even_pace = {v["virage"]: v.get("ecart_a_rythme_egal_s") for v in (analyse.get("comparaison") or {}).get("virages") or []}
    return [{"id": c["id"], "name": corner_name(circuit_id, c),
             "start_pct": rounded(c.get("debut_pct"), 4), "end_pct": rounded(c.get("fin_pct"), 4),
             "apex_pct": rounded(c.get("apex_pct"), 4),
             "my_median_s": rounded((mine.get(c["id"]) or {}).get("median_s")),
             "gap_s": rounded(even_pace.get(c["id"]))} for c in cut]


DRIVING_KEYS = ("brake_m", "min_speed_kmh", "exit_speed_kmh")
PHASE_KEYS = ("brake_m", "turn_in_m", "release_m", "throttle_m", "first_drop_m", "full_throttle_m")

SAME_APEX_PCT = 0.0002   # deux arrondis du même point


def same_corner(a: dict, b: dict) -> bool:
    """Le même virage dans deux fichiers : un autre découpage peut donner le même identifiant à un autre endroit."""
    return a["id"] == b["id"] and None not in (a.get("apex_pct"), b.get("apex_pct")) and abs(a["apex_pct"] - b["apex_pct"]) <= SAME_APEX_PCT


def reference(gap: dict | None, circuit: dict | None = None, pilotage: dict | None = None, shown: list[dict] | None = None) -> dict | None:
    """Moi face au pilote plus rapide que `iretro.reference` a choisi dans ma course, virage par virage : ce que
    j'y perds d'habitude, à l'entrée et à la sortie, et les freinages et vitesses des deux. `None` face à
    moi-même (personne de plus rapide), ou tant que le fichier d'une ancienne version n'est pas recalculé.
    Mes gestes (`phases`) viennent de ma télémétrie (`pilotage.json`) : `None` sans elle.
    `shown` : les virages du reste de la page, qui portent le même nom ici."""
    chosen = (gap or {}).get("reference") or {}
    if chosen.get("kind") != "driver":
        return None
    cut = [c for c in gap.get("corners") or [] if None not in (c.get("start_pct"), c.get("apex_pct"), c.get("end_pct"))]
    if not any(c.get("loss_s") is not None for c in cut):
        return None
    # Mes gestes se mesurent depuis le point le plus lent : un pilotage calculé sur un autre découpage ne vaut plus rien ici.
    same = {c["id"] for c in ((pilotage or {}).get("segmentation") or {}).get("corners") or [] for d in cut if same_corner(c, d)}
    mine = {c["corner"]: c.get("usual") for c in (pilotage or {}).get("corners") or [] if c["corner"] in same}
    names = {c["id"]: c["name"] for c in shown or [] for d in cut if same_corner(c, d)}
    return {"name": chosen.get("name"), "gap_s": rounded(chosen.get("gap_s")),
            "my_lap": ((gap.get("me") or {}).get("best_lap") or {}).get("n"),
            "track_m": (circuit or {}).get("longueur_m"),
            "corners": [{"id": c["id"], "name": names.get(c["id"]) or corner_name((circuit or {}).get("id"), {**c, "nom": c.get("name")}),
                         **{k: rounded(c[k], 4) for k in ("start_pct", "apex_pct", "end_pct")},
                         **{k: rounded(c.get(k)) for k in ("loss_s", "entry_loss_s", "exit_loss_s")},
                         "me": {**driving(c, "my_"), "phases": phases(mine.get(c["id"]))}, "ref": driving(c, "ref_"),
                         "speed": c.get("speed")} for c in cut]}


def phases(usual: dict | None) -> dict | None:
    """Mes gestes habituels dans un virage, de `pilotage.json`, en mètres avant le point le plus lent."""
    return {k: rounded(usual.get(k), 1) for k in PHASE_KEYS} if usual else None


def driving(corner: dict, who: str) -> dict:
    """Freinage et vitesses d'un pilote (`my_` ou `ref_`) dans un virage de reference_gap.json. Un `brake_m` absent
    veut dire « pas de vrai freinage » seulement si les freinages ont pu être mesurés (`braking_known`)."""
    return {**{k: rounded(corner.get(who + k), 1) for k in DRIVING_KEYS}, "braking_known": corner.get(who + "brakings") is not None}


EDGE_KEYS = ("step_m", "left", "right", "left_line", "right_line")
PICTURE_KEYS = ("left_m", "top_m", "width_m", "height_m", "m_per_px")


def on_the_map(folder: Path, root: Path) -> dict | None:
    """Mon meilleur tour vu de près (`driven_lap.json`), les tours lus dans le replay (`seen_laps.json`), les bords du circuit
    (`edges.json`) et sa photo (`photo.json`), tous dans le même repère. Sans télémétrie, le mien est celui que le replay donne ;
    `None` s'il n'y est pas non plus."""
    drawn, seen = DRIVEN_LAP.read(folder), SEEN_LAPS.read(folder)
    mine, others = drawn["laps"] if drawn else [], seen["laps"] if seen else []
    if not mine:
        drawn, mine, others = seen, [lap for lap in others if lap["me"]], [lap for lap in others if not lap["me"]]
    if not mine:
        return None
    track, step_m = drawn["track"], drawn["step_m"]

    def comparable(doc: dict | None) -> bool:
        """Les mêmes endroits sous les mêmes nombres : iRacing peut déplacer le point du circuit dans une mise à jour."""
        return doc is not None and doc["track"]["origin"] == track["origin"]

    where = circuit_folder(root, track["id"])
    edges, photo = TRACK_EDGES.read(where), TRACK_PHOTO.read(where)
    laps = mine + (others if comparable(seen) and seen["step_m"] == step_m else [])
    return {"length_m": track["length_m"], "step_m": step_m, "edges": {k: edges[k] for k in EDGE_KEYS} if comparable(edges) else None,
            "photo": [{"path": (where / one["image"]).relative_to(root).as_posix(), **{k: one[k] for k in PICTURE_KEYS}}
                      for one in photo["pictures"]] if comparable(photo) else None,
            "laps": [{**lap, "techniques": named(lap["techniques"]), "video": film(lap, root)} for lap in laps]}


def film(lap: dict, root: Path) -> dict | None:
    """La vidéo de ce tour, si elle est sur le disque."""
    video = lap.get("video")
    return video if video and _media(video["path"], root) else None


def named(techniques: list[dict]) -> list[dict]:
    """Les techniques d'un tour, avec le nom qu'elles portent partout."""
    return [{"name": TECHNIQUES[m["kind"]][1], **{k: m[k] for k in ("kind", "from_m", "to_m")}} for m in techniques if m["kind"] in TECHNIQUES]


CONTEXT_KEYS = ("pressing_share", "pressed_share", "pressing", "pressed")
CLOSE_CAR = {"attack": "ahead", "defense": "behind"}
PLAYED = {"overtake": "attack", "overtaken": "defense", "gained": "attack", "lost": "defense"}


def stance(lap: dict, fought: list[str]) -> str | None:
    """Ce que fait une voiture pendant un tour, en un mot : `attack` ou `defense` quand une place s'est jouée
    (`fought`, le plus parlant d'abord), sinon la pression seule, celle qu'elle met (`pressing`) avant celle qu'elle
    subit (`pressed`) ; None à l'air libre. Attaque et défense dans le même tour : la place gagnée ou perdue
    pendant ce tour décide."""
    if fought:
        kept = "attack" if (lap["places"] or 0) > 0 else "defense" if (lap["places"] or 0) < 0 else None
        return kept if kept in fought else fought[0]
    return "pressing" if lap["pressing"] else "pressed" if lap["pressed"] else None


def events_context(laps: list[dict], events: dict | None, corner_ids: set[str]) -> None:
    """Contexte de chaque tour, tel que `events.json` le donne : pression (`laps` du fichier),
    attaque ou défense probable (événements `attack` / `defense`, un par virage), et le tour en un mot
    (`stance`). Sans events.json, ou pour un tour que la brique n'a pas mesuré (trou dans la trace), la
    pression est inconnue (part null, pas de bande). Une attaque ou une défense n'est gardée que dans un
    virage de l'analyse actuelle (`corner_ids`) : sans analyse, ou avec un découpage refait depuis le
    calcul des événements, aucune (l'extraction suivante les recalcule)."""
    events = events or {}
    by_lap = {lap.get("n"): lap for lap in events.get("laps") or []}
    fights: dict[int, list[dict]] = {}
    for e in events.get("events") or []:
        if e.get("kind") in CLOSE_CAR and e.get("corner") in corner_ids and None not in (e.get("lap"), e.get("cost_s")):
            fights.setdefault(e["lap"], []).append({"corner": e.get("corner"), "cost_s": e["cost_s"],
                                                    "close_car": CLOSE_CAR[e["kind"]]})
    passes: dict[int, list[str]] = {}
    # Le dernier d'abord, à son instant fort : dans le fichier, un dépassement subi commence dès l'approche de l'autre.
    for e in sorted(events.get("events") or [], key=lambda e: -(e.get("peak_s") or 0)):
        # Une place reprise à la sortie des stands n'est dite que là (`exchange`).
        side = PLAYED.get(e.get("kind")) or PLAYED.get((e.get("details") or {}).get("exchange"))
        if side and e.get("counted") is not False:
            passes.setdefault(e.get("lap"), []).append(side)
    for lap in laps:
        known = by_lap.get(lap["n"]) or {}
        for key in CONTEXT_KEYS:
            lap[key] = known.get(key)
        lap["pressing"], lap["pressed"] = bool(lap["pressing"]), bool(lap["pressed"])
        lap["contested"] = fights.get(lap["n"], [])
        # Un dépassement est un fait ; une attaque ou une défense n'est que probable, la plus coûteuse d'abord.
        probable = sorted(lap["contested"], key=lambda fight: -fight["cost_s"])
        lap["stance"] = stance(lap, passes.get(lap["n"], [])
                               + ["attack" if fight["close_car"] == "ahead" else "defense" for fight in probable])


OFFICIAL_KEYS = ("arrivee_classe_officielle", "arrivee_officielle")


def class_ranking(course: dict) -> list[dict]:
    """Les voitures de ma classe classées à l'arrivée, du premier au dernier : la place officielle (pénalités
    comprises) de celles qui en ont une, une seule sorte pour toutes pour ne pas mélanger classe et général, puis
    les autres dans l'ordre calculé (je suis parti avant qu'elles arrivent). Vide si personne n'est arrivé."""
    me = course["pilote"]["car_idx"]
    cars = course.get("voitures") or []
    mine = next((v for v in cars if v.get("car_idx") == me), {})
    same = [v for v in cars if v.get("classe_id") == mine.get("classe_id")]
    key = next((k for k in OFFICIAL_KEYS if any(v.get(k) for v in same)), None)
    if not any(v.get("damier_s") is not None for v in same) or not (key or any(v.get("arrivee") for v in same)):
        return []
    return sorted(same, key=lambda v: (not v.get(key), v.get(key) or v.get("arrivee") or len(cars) + 1))


def winner_fight(lap: dict, rivals: list[dict[int, dict]]) -> list[str]:
    """La place que le vainqueur gagne (`attack`) ou perd (`defense`) sur un tour, si elle s'est jouée en piste : une
    voiture à moins de 1 s de ce côté, et ni lui ni la voiture qui change de côté avec lui ne passe au stand.
    `rivals` : les tours de chaque autre voiture, par numéro."""
    places = lap["places"] or 0
    if not places or lap["pit"] or not lap["pressing_share" if places > 0 else "pressed_share"]:
        return []
    side, before, after = (1 if places > 0 else -1), lap["position"] + places, lap["position"]
    for tours in rivals:
        then, now = (tours.get(n) or {} for n in (lap["n"] - 1, lap["n"]))
        if None in (then.get("position"), now.get("position")) or now.get("stand"):
            continue
        if (before - then["position"]) * side > 0 and (now["position"] - after) * side > 0:
            return ["attack" if places > 0 else "defense"]
    return []


def winner(course: dict, positions: dict, ref_lap_s: float) -> dict | None:
    """Le vainqueur de ma classe : ses tours, ses places et le contexte de pression, au même seuil que les miens.
    Calculé ici sur positions.json (events.json ne parle que de ma voiture) : contrairement à mes
    tours, une voiture au stand ou déjà arrivée compte aussi.
    None si c'est moi ou si le classement est inconnu (``field.won`` dit lequel)."""
    me = course["pilote"]["car_idx"]
    ranking = class_ranking(course)
    first = ranking[0] if ranking else None
    if first is None or first.get("car_idx") == me:
        return None
    gaps = NeighbourGaps(positions, first["car_idx"], ref_lap_s)
    laps, done = [], first.get("tours") or []
    for lap, places in zip(done, lap_places(done, first.get("grille"))):
        laps.append({"n": lap["n"], "time_s": rounded(lap.get("temps_officiel_s") or lap.get("temps_s")), **places,
                     "start_s": rounded(lap.get("debut_s"), 2), "end_s": rounded(lap.get("fin_s"), 2),
                     "clean": bool(lap.get("propre")), "pit": bool(lap.get("stand"))})
    s = Settings()   # les seuils de la détection (events.json ne parle que de ma voiture)
    lap_context(laps, gaps, s.pressure_gap_s, s.pressure_share)
    rivals = [{0: {"position": v.get("grille")}, **{lap["n"]: lap for lap in v.get("tours") or []}}
              for v in course.get("voitures") or [] if v is not first]
    for lap in laps:
        lap["stance"] = stance(lap, winner_fight(lap, rivals))
        del lap["start_s"], lap["end_s"]
    return {"car_idx": first["car_idx"], "name": first.get("nom"),
            "mean_lap_s": (first.get("resume") or {}).get("tour_moyen_s"), "laps": laps}


def theoretical_lap(car: dict, laps: list[dict]) -> float | None:
    """Mon tour théorique, celui de course.json : mes meilleurs secteurs réunis. None s'ils viennent tous
    du même tour (`laps` : `my_laps`) : ce serait ce tour-là, montré deux fois."""
    if any(lap["best_sectors"] and all(lap["best_sectors"]) for lap in laps):
        return None
    return (car.get("resume") or {}).get("tour_theorique_s")


def field(course: dict, my_laps: list[dict]) -> dict:
    """Meilleur tour de la course (ma classe, tours propres), le rang du mien, mes tours moyen et
    théorique, et si j'ai gagné (None : classement inconnu)."""
    me = course["pilote"]["car_idx"]
    cars = course.get("voitures") or []
    mine = next((v for v in cars if v.get("car_idx") == me), {})
    bests = sorted((v["car_idx"], v["resume"]["meilleur_tour_s"]) for v in cars
                   if v.get("classe_id") == mine.get("classe_id") and (v.get("resume") or {}).get("meilleur_tour_s"))
    times = sorted(t for _, t in bests)
    my_best = (mine.get("resume") or {}).get("meilleur_tour_s")
    ranking = class_ranking(course)
    won = ranking[0].get("car_idx") == me if ranking else None
    return {"best_lap_s": times[0] if times else None,
            "my_best_rank": 1 + sum(1 for t in times if t < my_best) if my_best is not None else None,
            "cars": len(times), "my_mean_lap_s": (mine.get("resume") or {}).get("tour_moyen_s"),
            "my_theoretical_lap_s": theoretical_lap(mine, my_laps),
            "won": won}


def my_race_end_s(chrono: dict, mine: dict, positions: dict, me: int) -> float | None:
    """Quand ma course finit : mon arrivée ; après un abandon, le damier, ou avant lui mon dernier instant en piste
    (ensuite garé à mon stand, ou parti : le replay s'arrête quand je quitte la session)."""
    if mine.get("damier_s") is not None:
        return mine["damier_s"]
    t, car = positions.get("t") or [], (positions.get("voitures") or {}).get(str(me)) or {}
    racing = [tk for tk, d, surface in zip(t, car.get("distance") or [], car.get("surface") or [])
              if d is not None and surface != IN_PIT_STALL]
    return min((x for x in (chrono.get("damier_s"), racing[-1] if racing else None) if x is not None), default=None)


def my_incidents(result: dict, folder: Path, finish_s: float | None) -> int | None:
    """Mes points d'incident : ceux des résultats d'iRacing ; quand le replay ne les donne pas, le
    compteur de ma télémétrie à la fin de ma course (les deux sont égaux quand on a les deux) ; sinon None, comme avec
    un enregistrement arrêté en route. `finish_s` : la fin de ma course (`my_race_end_s`)."""
    if result.get("incidents") is not None:
        return result["incidents"]
    channels = (TELEMETRY.read(folder) or {}).get("channels") or {}
    counted = [(t, n) for t, n in zip(channels.get("t") or [], channels.get("incident_count") or []) if n is not None]
    if not counted or finish_s is None or counted[-1][0] < finish_s - CLOCK_SLACK_S:
        return None
    return counted[-1][1]


def state(folder: Path, root: Path) -> tuple:
    """Ce qui change quand la vue est à refaire : un fichier de la course, les bords ou la photo d'un circuit."""
    read = [*(p for p in folder.iterdir() if p.is_file()), *(p for f in (TRACK_EDGES, TRACK_PHOTO) for p in root.glob(f"circuits/*/{f.filename}"))]
    return tuple(sorted((p.relative_to(root).as_posix(), p.stat().st_mtime_ns) for p in read))


def build(folder: Path, root: Path) -> dict:
    """La vue d'une course, à partir de son dossier `iRacingRetro/courses/<course>/`.
    Lève FileNotFoundError ou FormatError si course.json manque ou n'est pas lisible."""
    course = COURSE.load(folder)
    positions = POSITIONS.read(folder) or {}
    circuit = CIRCUIT.read(folder)
    me = course["pilote"]["car_idx"]
    result = course.get("resultat") or {}
    chrono = course.get("chrono") or {}
    mine = next((v for v in course.get("voitures") or [] if v.get("car_idx") == me), {})
    laps = my_laps(mine, result.get("grille"))
    events = EVENTS.read(folder)
    shown = moments(events, course)
    start = chrono.get("depart_s") or 0.0
    last_lap_end = max((lap["end_s"] for lap in laps if lap["end_s"] is not None), default=start)
    my_end = my_race_end_s(chrono, mine, positions, me)
    end = max([x for x in (chrono.get("damier_s"), my_end, last_lap_end) if x is not None]
              + [m["end_s"] for m in shown if m["end_s"] is not None])
    end = min(end + 5.0, chrono.get("fin_trace_s") or end + 5.0)
    circ = course.get("circuit") or {}
    plateau = course.get("plateau") or {}
    ref_lap_s = chrono.get("tour_reference_s") or 0.0

    # Bas de la page : virages face aux pilotes de mon niveau, contexte de chaque tour (events.json), vainqueur.
    analyse = ANALYSE.read(folder)
    cut = corners(analyse, circ.get("id"))
    events_context(laps, events, {c["id"] for c in cut})
    return {
        "format": "iretro.race-view", "version": VERSION,
        "id": course.get("id") or folder.name,
        "date": course.get("date"),
        "track": circ.get("nom_affiche") or circ.get("nom"),
        "track_config": circ.get("configuration"),
        "car": (course.get("voiture") or {}).get("nom"),
        "starters": plateau.get("partants"),
        "sof": plateau.get("sof_estime"),
        "incidents": my_incidents(result, folder, my_end),
        "grid": result.get("grille"),
        "finish": result.get("arrivee"),
        "finish_on_track": mine.get("arrivee") if mine.get("damier_s") is not None else None,   # ligne non vue : inconnue
        # sans drapeau à damier, le nombre de tours de la course est inconnu : mon dernier tour, même inachevé
        "laps_total": result.get("tours_course") or (mine.get("unfinished_lap") or {}).get("n") or len(laps),
        "race": {"start_s": rounded(start, 2), "end_s": rounded(end, 2), "checkered_s": rounded(chrono.get("damier_s"), 2)},
        "me": me,
        "drivers": {str(v["car_idx"]): v.get("nom") for v in course.get("voitures") or [] if v.get("car_idx") is not None},
        "laps": laps,
        "moments": shown,
        "map": {"points": circuit["points"], "sectors": (course.get("secteurs") or {}).get("debuts_pct") or []}
        if circuit and circuit.get("points") else None,
        "timeline": timeline(positions, me, start - 10.0, end, result.get("tours_course"), ref_lap_s,
                             {v["car_idx"]: v["damier_s"] for v in course.get("voitures") or [] if v.get("damier_s") is not None},
                             start, {v["car_idx"]: v["grille"] for v in course.get("voitures") or [] if v.get("grille") is not None}),
        "videos": {**videos(course, root), "highlights": highlights(events, course)},
        "corners": cut,
        "field": field(course, laps),
        "winner": winner(course, positions, ref_lap_s),
        "reference": reference(REFERENCE_GAP.read(folder), circ, DRIVING.read(folder), cut),
        "driving": on_the_map(folder, root),
        "weather": weather.of_course(course),
    }
