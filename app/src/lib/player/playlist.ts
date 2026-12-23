// Une liste de morceaux de vidéo lus bout à bout comme une seule vidéo (les moments forts d'une course, les
// parties de la course entière) : durées, positions, passage d'un morceau à l'autre. Chaque morceau garde le
// temps de session de la course : c'est lui qui relie la vidéo aux données. Fonctions pures.

/** Morceau de vidéo à lire : le fichier, le temps de session de sa première image, la partie à montrer. */
export interface VideoSegment {
  src: string;
  videoStart: number;
  from: number;
  to: number;
}

/** Durée totale d'une liste de morceaux lus bout à bout. */
export function playlistDuration(segments: readonly VideoSegment[]): number {
  return segments.reduce((sum, s) => sum + Math.max(0, s.to - s.from), 0);
}

/** Position dans la liste (secondes depuis le début du premier morceau) d'un instant de session. */
export function playlistTime(segments: readonly VideoSegment[], index: number, t: number): number {
  let elapsed = 0;
  for (let k = 0; k < index; k++) {
    const s = segments[k];
    if (s) elapsed += Math.max(0, s.to - s.from);
  }
  const current = segments[index];
  return current ? elapsed + Math.min(Math.max(0, t - current.from), current.to - current.from) : elapsed;
}

/** Position dans la liste d'un instant de session, ou null si aucun morceau ne le montre (moment hors du résumé). */
export function playlistPosition(segments: readonly VideoSegment[], t: number): number | null {
  const index = segments.findIndex((s) => t >= s.from && t <= s.to);
  return index === -1 ? null : playlistTime(segments, index, t);
}

/** Inverse de playlistTime : le morceau et l'instant de session à une position de la liste. */
export function locatePlaylist(segments: readonly VideoSegment[], position: number): { index: number; t: number } | null {
  let left = Math.max(0, position);
  for (let k = 0; k < segments.length; k++) {
    const s = segments[k];
    if (!s) continue;
    const length = Math.max(0, s.to - s.from);
    if (left < length || k === segments.length - 1) return { index: k, t: s.from + Math.min(left, length) };
    left -= length;
  }
  return null;
}

/** Le morceau qui montre l'instant t ; à défaut le suivant ; à défaut le dernier. */
export function segmentFor(segments: readonly VideoSegment[], t: number): number | null {
  if (segments.length === 0) return null;
  const inside = segments.findIndex((s) => t >= s.from && t < s.to);
  if (inside !== -1) return inside;
  const next = segments.findIndex((s) => s.from > t);
  return next !== -1 ? next : segments.length - 1;
}

/** Images par seconde des vidéos : la capture d'iRacing est en 60 i/s. */
export const VIDEO_FPS = 60;

/**
 * Instant, dans le fichier, de l'image d'avant ou d'après celle montrée à `time`. On vise le milieu de
 * l'image, pour que l'arrondi du navigateur ne retombe pas sur la voisine.
 */
export function neighbourFrame(time: number, direction: -1 | 1, fps = VIDEO_FPS): number {
  return (Math.floor(time * fps + 0.01) + direction + 0.5) / fps;
}

/**
 * Le moment suivant ou précédent celui qu'on regarde, parmi ceux que la vidéo montre. La lecture d'un
 * moment démarre une seconde avant lui : « suivant » ne doit pas y retomber, et « précédent » le relance
 * quand on l'a dépassé de plus d'une seconde.
 */
export function adjacentMoment<T extends { at: number; start: number }>(
  items: readonly T[],
  segments: readonly VideoSegment[],
  position: number,
  direction: -1 | 1,
): T | null {
  const placed = items
    .flatMap((item) => {
      const index = segments.findIndex((s) => item.at >= s.from && item.at <= s.to);
      return index === -1 ? [] : [{ item, position: playlistTime(segments, index, item.start) }];
    })
    .sort((a, b) => a.position - b.position);
  const found =
    direction === 1
      ? placed.find((m) => m.position > position + 2)
      : placed.findLast((m) => m.position < position - 1);
  return found?.item ?? null;
}

/** « 1:05 », « 12:40 » : position dans une vidéo. */
export function formatClock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const m = Math.floor(total / 60);
  return `${m}:${String(total % 60).padStart(2, '0')}`;
}
