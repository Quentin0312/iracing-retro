// De la vue d'une course (RaceViewDoc) à ce que montre son lecteur : la vidéo, les tours, les moments forts, mes
// moments et ma place. Fonctions pures, testées sans navigateur.
import type { RaceViewDoc } from '@/formats/generated';
import type { BandMoment, BandPlaces } from './player/momentsBand';
import type { Chapter } from './player/playerContext';
import { clipSegments, rangesShown, type TimeRange, type VideoSegment } from './player/playlist';
import {
  carProgressAt,
  lapSpan,
  mergeSpans,
  mistakeLabel,
  momentKind,
  momentLabel,
  placesLost,
  raceStateAt,
  standaloneMoments,
  type MomentKind,
  type RaceLap,
  type RaceMoment,
} from './race';

/** Secondes gardées avant le départ, pour voir les feux. */
const START_LEAD_S = 5;

/** Du départ à la fin de la course : l'attente sur la grille ne se regarde pas. */
function raceRange(race: RaceViewDoc): TimeRange {
  const start = race.race.start_s ?? race.timeline.start_s ?? 0;
  const { position, step_s: step, start_s: first } = race.timeline;
  const last = race.race.end_s ?? race.race.checkered_s ?? (first ?? start) + position.length * step;
  return { from: Math.min(start, ...race.videos.highlights.map((h) => h.start_s)) - START_LEAD_S, to: Math.max(last, start + 1) };
}

/**
 * Ce que lit le lecteur : la course entière ; à défaut (les premières courses filmées) les clips de ses moments ;
 * sans aucune vidéo, la course sans image, que l'on parcourt par la carte et mes moments.
 */
export function raceSegments(race: RaceViewDoc, src: (path: string) => string): VideoSegment[] {
  const range = raceRange(race);
  const jumps = race.videos.time_jumps?.map((jump) => ({ from: jump.from_s, to: jump.to_s }));
  const full = race.videos.full.map((part) => ({
    src: src(part.path),
    videoStart: part.video_start_s,
    from: part.video_start_s,
    to: part.video_end_s ?? range.to,
    ...(jumps && { jumps }),
  }));
  if (full.length > 0) return clipSegments(full, range);
  const clips = race.videos.summary.map((clip) => ({ src: src(clip.path), videoStart: clip.video_start_s, from: clip.start_s, to: clip.end_s }));
  return clips.length > 0 ? clips : [{ src: null, videoStart: 0, ...range }];
}

/** Les moments forts à lire seuls, tels que la vidéo les montre ; aucun quand elle n'est faite que de clips. */
export function raceHighlights(race: RaceViewDoc, segments: readonly VideoSegment[]): TimeRange[] {
  return race.videos.full.length > 0 ? rangesShown(race.videos.highlights.map((h) => ({ from: h.start_s, to: h.end_s })), segments) : [];
}

/** La vidéo montre ce tour, au moins en partie : on peut l'y lancer (d'un clip, elle part de son début). */
export function lapShown({ start_s: from, end_s: to }: Pick<RaceLap, 'start_s' | 'end_s'>, segments: readonly VideoSegment[]): boolean {
  return from != null && segments.some((s) => s.to > from && s.from < (to ?? from + 1));
}

export function raceChapters(laps: readonly RaceLap[]): Chapter[] {
  return laps.flatMap((lap) => (lap.start_s != null ? [{ at: lap.start_s, label: `Tour ${lap.n}` }] : []));
}

/** Ma place à chaque seconde : elle change au moment même du dépassement. */
export function racePlaces(race: RaceViewDoc): BandPlaces {
  return { start: race.timeline.start_s ?? 0, step: race.timeline.step_s, values: race.timeline.position };
}

/** Ce que je dirais d'un moment ; une erreur dit aussi ce qu'elle m'a coûté. */
const titleOf = (m: RaceMoment) => (momentKind(m) === 'mistake' ? mistakeLabel(m, placesLost(m)) : momentLabel(m));

/** Une place prise ou perdue se pose entre les deux ; le reste (départ, erreur) sur la courbe, là où j'étais. */
const BETWEEN_PLACES: readonly MomentKind[] = ['overtake', 'passed', 'overtaken'];

/**
 * Mes moments, prêts à être posés sur la vidéo. Les pilotes qui me passent pendant mon erreur en sont la
 * conséquence : comptés dans l'erreur. Les batailles proches contre un même pilote n'en font qu'une.
 */
export function raceMoments(moments: readonly RaceMoment[], laps: readonly RaceLap[]): BandMoment[] {
  const withLaps = (title: string, start: number, end: number) => [title, lapSpan(start, end, laps)].filter(Boolean).join(', ');
  const all = standaloneMoments(moments).flatMap((m): BandMoment[] => {
    if (m.start_s == null || m.end_s == null) return [];
    const kind = momentKind(m);
    const title = titleOf(m);
    const { position_before: before, position_after: after } = m;
    return [
      {
        id: m.id,
        kind,
        at: m.peak_s ?? m.start_s,
        // Une bataille est une barre : elle garde son étendue. Le reste se lance quand l'action arrive.
        start: kind === 'battle' ? m.start_s : (m.play_from_s ?? m.start_s),
        end: m.end_s,
        title,
        label: withLaps(title, m.start_s, kind === 'battle' ? m.end_s : m.start_s),
        ...(m.opponent ? { opponent: m.opponent } : {}),
        ...(BETWEEN_PLACES.includes(kind) && before != null && after != null ? { place: (before + after) / 2 } : {}),
      },
    ];
  });
  const battles = mergeSpans(all.filter((m) => m.kind === 'battle'), (m) => m.opponent ?? '').map(({ first, start, end }) => ({
    ...first,
    start,
    end,
    label: withLaps(first.title, start, end),
  }));
  return [...all.filter((m) => m.kind !== 'battle'), ...battles].sort((a, b) => a.at - b.at);
}

export interface NearbyCar {
  position: number;
  name: string;
  gap: number | null;
}

/** Le classement autour de moi à l'instant t : la voiture devant, ma place, la voiture derrière. */
export function racePlaceAt(race: RaceViewDoc, t: number): { me: number | null; ahead: NearbyCar | null; behind: NearbyCar | null; lap: number | null } {
  const state = raceStateAt(race.timeline, t);
  const me = state?.position ?? null;
  const car = (id: number | null | undefined, position: number, gap: number | null | undefined): NearbyCar | null =>
    id == null ? null : { position, name: race.drivers[String(id)] ?? '?', gap: gap ?? null };
  const started = race.race.start_s == null || t >= race.race.start_s;
  return {
    me,
    ahead: me !== null && me > 1 ? car(state?.ahead, state?.aheadPosition ?? me - 1, state?.gapAhead) : null,
    behind: me !== null ? car(state?.behind, state?.behindPosition ?? me + 1, state?.gapBehind) : null,
    lap: started && state?.lap != null ? Math.min(state.lap, race.laps_total ?? state.lap) : null,
  };
}

/** Où est chaque voiture sur le circuit à l'instant t. */
export function raceCarsAt(race: RaceViewDoc, t: number): { id: string; progress: number; me: boolean; name: string }[] {
  return Object.keys(race.timeline.cars).flatMap((id) => {
    const progress = carProgressAt(race.timeline, id, t);
    if (progress === null) return [];
    const me = id === String(race.me);
    return [{ id, progress, me, name: me ? 'Moi' : (race.drivers[id] ?? `Voiture ${id}`) }];
  });
}
