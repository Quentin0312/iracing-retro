// Une liste de morceaux de vidéo lus bout à bout comme une seule vidéo (les moments forts d'une course, les
// parties de la course entière) : durées, positions, passage d'un morceau à l'autre. Chaque morceau garde le
// temps de session de la course : c'est lui qui relie la vidéo aux données. Fonctions pures.

/** Morceau de vidéo à lire : le fichier, le temps de session de sa première image, la partie à montrer. */
export interface VideoSegment {
  /** `null` : pas de vidéo pour ce morceau ; les données s'y parcourent quand même. */
  src: string | null;
  videoStart: number;
  from: number;
  to: number;
  /** Le jeu s'est figé pendant la course : d'une image à la suivante, l'heure passe de `from` à `to`. */
  jumps?: readonly TimeRange[];
}

/** Secondes de vidéo entre deux instants de session : sans celles où le jeu était figé. */
export function videoSeconds({ jumps = [] }: VideoSegment, from: number, to: number): number {
  return jumps.reduce((left, jump) => left - Math.max(0, Math.min(to, jump.to) - Math.max(from, jump.from)), to - from);
}

/** L'instant de session où en est la vidéo, `seconds` après l'instant `t`. */
export function sessionAfter({ jumps = [] }: VideoSegment, t: number, seconds: number): number {
  return jumps.reduce((at, jump) => {
    const from = Math.max(t, jump.from);
    return from < jump.to && at > from ? at + jump.to - from : at;
  }, t + seconds);
}

/**
 * L'instant de session que montre la vidéo. Le navigateur arrondit au-dessous l'instant demandé (749,15 s relu
 * 749,149999) : sans cette milliseconde, un saut au début d'un passage se relit juste avant lui, et la lecture y
 * ressaute sans fin.
 */
export function sessionTime(segment: VideoSegment, videoTime: number): number {
  return sessionAfter(segment, segment.videoStart, videoTime + 0.001);
}

const lengthOf = (segment: VideoSegment) => Math.max(0, videoSeconds(segment, segment.from, segment.to));

/** Durée totale d'une liste de morceaux lus bout à bout. */
export function playlistDuration(segments: readonly VideoSegment[]): number {
  return segments.reduce((sum, s) => sum + lengthOf(s), 0);
}

/** Position dans la liste (secondes depuis le début du premier morceau) d'un instant de session. */
export function playlistTime(segments: readonly VideoSegment[], index: number, t: number): number {
  let elapsed = 0;
  for (let k = 0; k < index; k++) {
    const s = segments[k];
    if (s) elapsed += lengthOf(s);
  }
  const current = segments[index];
  return current ? elapsed + Math.min(videoSeconds(current, current.from, Math.max(t, current.from)), lengthOf(current)) : elapsed;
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
    const length = lengthOf(s);
    if (left < length || k === segments.length - 1) return { index: k, t: sessionAfter(s, s.from, Math.min(left, length)) };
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

/** Marge avant la fin d'un morceau : y sauter montre sa dernière image, pas le morceau suivant. */
export const END_MARGIN_S = 0.05;

/** Un passage de la course, en secondes de session. */
export interface TimeRange {
  from: number;
  to: number;
}

/** L'instant t est dans un des passages (sa fin n'en fait plus partie). */
export function inRanges(ranges: readonly TimeRange[], t: number): boolean {
  return ranges.some((r) => t >= r.from && t < r.to);
}

/** Le passage qui suit l'instant t, ou `null` après le dernier. */
export function nextRange(ranges: readonly TimeRange[], t: number): TimeRange | null {
  return ranges.find((r) => r.from > t) ?? null;
}

/** La partie des passages que montrent les morceaux : un moment tombé dans un trou de la capture ne se lit pas. */
export function rangesShown(ranges: readonly TimeRange[], segments: readonly VideoSegment[]): TimeRange[] {
  return ranges.flatMap((r) => clipSegments(segments, r).map(({ from, to }) => ({ from, to })));
}

/**
 * Les moments montrés par ces passages, avec le début que l'on y verra : d'une longue bataille, le passage ne
 * garde que le fort.
 */
export function momentsInRanges<T extends { at: number; start: number }>(items: readonly T[], ranges: readonly TimeRange[]): T[] {
  return items.flatMap((item) => {
    const range = ranges.find((r) => item.at >= r.from && item.at < r.to);
    return range ? [{ ...item, start: Math.max(item.start, range.from) }] : [];
  });
}

/** Combien de secondes des passages sont déjà vues à l'instant t. */
export function elapsedInRanges(ranges: readonly TimeRange[], t: number): number {
  return ranges.reduce((sum, r) => sum + Math.min(Math.max(t - r.from, 0), r.to - r.from), 0);
}

/** L'instant à `seconds` de t en ne comptant que les passages : reculer de 5 s peut mener à la fin du précédent. */
export function skipInRanges(ranges: readonly TimeRange[], t: number, seconds: number): number {
  let left = Math.max(0, elapsedInRanges(ranges, t) + seconds);
  for (const r of ranges) {
    if (left < r.to - r.from) return r.from + left;
    left -= r.to - r.from;
  }
  const last = ranges.at(-1);
  return last ? last.to - END_MARGIN_S : t;
}

/** Où tombent des passages sur la barre de lecture : leur début et leur durée, en secondes de vidéo. */
export function rangesPlaced(ranges: readonly TimeRange[], segments: readonly VideoSegment[]): { start: number; length: number }[] {
  return ranges.flatMap(({ from, to }) => {
    const start = playlistPosition(segments, from);
    return start === null ? [] : [{ start, length: (playlistPosition(segments, to) ?? start + to - from) - start }];
  });
}

/** La partie des morceaux entre deux instants : l'attente sur la grille avant le départ ne se regarde pas. */
export function clipSegments(segments: readonly VideoSegment[], { from, to }: TimeRange): VideoSegment[] {
  return segments
    .map((s) => ({ ...s, from: Math.max(s.from, from), to: Math.min(s.to, to) }))
    .filter((s) => s.to > s.from);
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
