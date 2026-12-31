"""Formats de données : le contrat entre les briques.

Seul endroit qui connaît les noms de fichiers, les versions et la façon de
lire, écrire et faire monter de version chaque fichier durable. Une brique
lit les fichiers d'une autre par ce module, jamais avec son propre
`json.loads` : un changement de format se fait ici, avec sa page dans docs/
et son schéma JSON dans docs/schemas/, et toutes les briques le voient.

    from iretro.formats import COURSE, ANALYSE
    course = COURSE.load(dossier)          # erreur claire si absent ou incompatible
    analyse = ANALYSE.read(dossier)        # None si absent ou incompatible
    ANALYSE.write(dossier, doc)            # atomique, JSON standard, format + version posés

Vue d'ensemble : docs/formats.md. Bibliothèque standard seulement : tourne
sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from .analyse import ANALYSE, DECOUPAGE
from .analyses import ANALYSIS_SETTINGS
from .batch import BATCH_STATE, REPLAY_ARCHIVE
from .capture import CLIP_CAPTURES, MONTAGE_PLAN, clip_captures
from .car_frames import CAR_FRAMES, CarFrames, CarFramesWriter, read_car_frames
from .core import (DOCS_DIR, REPLACE_FOR_S, SCHEMAS_DIR, Format, FormatError, dumps, file_exists, read_file, read_json,
                   remove_file, replace_file, retry_while_locked, write_bytes_atomic, write_json)
from .driven_lap import DRIVEN_LAP, PHOTO_DIR, SEEN_LAPS, TRACK_EDGES, TRACK_PHOTO, circuit_folder
from .events import EVENTS
from .favorites import FAVORITES
from .full_race import (COMPRESSED_SUFFIX, FULL_RACE, is_filmed, needs_compression, passage, segment_at, segment_compressed, session_time,
                        tape_time, video_time)
from .course import CIRCUIT, COURSE, INDEX, MY_FAULTS, POSITIONS, time_jumps, video_sources, videos_covering
from .iracing import IRACING_LAPS
from .moments import MOMENTS
from .publication import PUBLICATION
from .reference import REFERENCE_GAP
from .semaine import SEMAINE
from .telemetrie import DRIVING, TELEMETRY
from .trace import TRACE, read_raw, read_session

# Tous les formats, dans l'ordre de la chaîne : chacun a sa page dans docs/ et son schéma.
ALL: tuple[Format, ...] = (TRACE, MOMENTS, FULL_RACE, CAR_FRAMES, IRACING_LAPS, EVENTS, COURSE, POSITIONS, CIRCUIT, INDEX, ANALYSE, DECOUPAGE, REFERENCE_GAP, SEMAINE,
                          TELEMETRY, DRIVING, DRIVEN_LAP, TRACK_EDGES, TRACK_PHOTO, ANALYSIS_SETTINGS, BATCH_STATE, REPLAY_ARCHIVE,
                          CLIP_CAPTURES, MONTAGE_PLAN, FAVORITES, PUBLICATION)
BY_NAME: dict[str, Format] = {f.name: f for f in ALL}

__all__ = ["MY_FAULTS", "Format", "FormatError", "file_exists", "read_file", "read_json", "remove_file", "retry_while_locked", "write_json", "write_bytes_atomic", "replace_file", "dumps", "read_raw", "read_session",
           "DOCS_DIR", "REPLACE_FOR_S", "SCHEMAS_DIR", "ALL", "BY_NAME",
           "TRACE", "MOMENTS", "FULL_RACE", "passage", "segment_at", "COMPRESSED_SUFFIX", "is_filmed", "needs_compression",
           "segment_compressed", "session_time", "tape_time", "time_jumps", "video_sources", "video_time", "videos_covering", "BATCH_STATE", "REPLAY_ARCHIVE", "CLIP_CAPTURES", "MONTAGE_PLAN", "clip_captures", "CAR_FRAMES", "CarFrames", "CarFramesWriter", "read_car_frames", "IRACING_LAPS", "EVENTS", "COURSE", "POSITIONS", "CIRCUIT", "INDEX", "ANALYSE", "DECOUPAGE", "REFERENCE_GAP", "SEMAINE",
           "TELEMETRY", "DRIVING", "DRIVEN_LAP", "SEEN_LAPS", "TRACK_EDGES", "TRACK_PHOTO", "PHOTO_DIR", "circuit_folder", "ANALYSIS_SETTINGS", "FAVORITES", "PUBLICATION"]
