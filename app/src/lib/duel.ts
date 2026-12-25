// Moi face à un pilote plus rapide de ma course, virage par virage : où poser chaque chose sur la ligne d'un
// virage, et quel passage de la vidéo le montre. Fonctions pures, testées sans navigateur.
import type { RaceViewDoc } from '@/formats/generated';
import { clipSegments, type TimeRange, type VideoSegment } from './player/playlist';
import { carProgressAt } from './race';

export type RaceReference = NonNullable<RaceViewDoc['reference']>;
export type DuelCorner = RaceReference['corners'][number];
export type DuelDriving = DuelCorner['me'];

/** Part de la ligne avant le point le plus lent : c'est là que les deux pilotages se séparent le plus souvent. */
export const APEX_AT = 0.62;
const BRAKE_ROOM = 1.15; // la ligne commence un peu avant le premier des deux freinages
const MIN_BEFORE_M = 60;
const MAX_APPROACH_S = 10; // au plus, ce que la vidéo montre avant le virage

/** Du premier avancement au second, en part de tour, dans le sens de la course (un virage peut enjamber la ligne). */
const ahead = (from: number, to: number) => (((to - from) % 1) + 1) % 1;

export type DuelSpan = Pick<DuelCorner, 'start_pct' | 'apex_pct' | 'end_pct'> & { me: Pick<DuelDriving, 'brake_m'>; ref: Pick<DuelDriving, 'brake_m'> };

/** Mètres montrés avant le point le plus lent. */
export function shownBefore(corner: DuelSpan, trackM: number): number {
  const approach = ahead(corner.start_pct, corner.apex_pct) * trackM;
  const brakes = [corner.me.brake_m, corner.ref.brake_m].filter((m): m is number => m != null);
  return brakes.length > 0 ? Math.max(MIN_BEFORE_M, Math.max(...brakes) * BRAKE_ROOM) : Math.max(MIN_BEFORE_M, approach);
}

/** Place sur la ligne, de 0 à 1, d'un point à `metres` avant le plus lent. */
export function beforeApex(metres: number, before: number): number {
  return APEX_AT * (1 - metres / before);
}

/** Place sur la ligne d'un avancement sur le tour ; `null` hors du virage montré. */
export function duelPosition(corner: DuelSpan, trackM: number, progress: number): number | null {
  const toApex = ahead(progress, corner.apex_pct) * trackM;
  const before = shownBefore(corner, trackM);
  if (toApex <= before) return beforeApex(toApex, before);
  const exit = ahead(corner.apex_pct, corner.end_pct);
  const past = ahead(corner.apex_pct, progress);
  return exit > 0 && past <= exit ? APEX_AT + (1 - APEX_AT) * (past / exit) : null;
}

/** Quand j'ai pris ce virage dans mon tour de comparaison, en secondes de session. */
export function duelPassage(race: RaceViewDoc, corner: DuelSpan): (TimeRange & { apex: number }) | null {
  const lap = race.laps.find((l) => l.n === race.reference?.my_lap);
  if (lap?.start_s == null || lap.end_s == null) return null;
  const lapStart = lap.start_s;
  const lapEnd = lap.end_s;
  const STEP_S = 0.1;
  /** Premier instant du tour, après `from`, où j'ai passé cet avancement. */
  const reach = (progress: number, from: number) => {
    for (let t = from; t <= lapEnd; t += STEP_S) {
      const at = carProgressAt(race.timeline, String(race.me), t);
      // Au passage de la ligne, l'avancement est encore celui de la fin du tour d'avant.
      if (at !== null && at >= progress && !(at > 0.9 && t - lapStart < 5)) return t;
    }
    return lapEnd;
  };
  const start = reach(corner.start_pct, lapStart);
  // Un freinage commencé avant le virage (le premier du tour, avant la ligne d'arrivée) se voit aussi.
  const trackM = race.reference?.track_m ?? 0;
  const shown = (t: number) => {
    const at = carProgressAt(race.timeline, String(race.me), t);
    return at !== null && trackM > 0 && duelPosition(corner, trackM, at) !== null;
  };
  let from = start;
  while (start - from < MAX_APPROACH_S && shown(from - STEP_S)) from -= STEP_S;
  // Un virage qui finit sur la ligne finit avec le tour.
  const to = corner.end_pct >= 1 || corner.end_pct <= corner.start_pct ? lapEnd : reach(corner.end_pct, start);
  return to > from ? { from, to, apex: Math.min(reach(corner.apex_pct, start), to) } : null;
}

/** La vidéo de ce passage et son image au point le plus lent ; `null` quand elle n'est pas sur le disque. */
export function duelVideo(race: RaceViewDoc, corner: DuelSpan, segments: readonly VideoSegment[]): { segments: VideoSegment[]; thumbnail: { src: string; at: number } } | null {
  const passage = duelPassage(race, corner);
  const shown = passage ? clipSegments(segments, passage).filter((s) => s.src !== null) : [];
  // Sans le point le plus lent, l'extrait ne montrerait pas le virage.
  const still = shown.find((s) => passage && passage.apex >= s.from && passage.apex <= s.to);
  if (!passage || !still?.src) return null;
  return { segments: shown, thumbnail: { src: still.src, at: passage.apex - still.videoStart } };
}

/** Au centième, arrondi comme l'écrit `formatGap` : 0.145 donne 0,15 et −0.125 donne −0,13 (0.145 × 100 vaut 14,499…). */
const cents = (seconds: number) => (Math.sign(seconds) * Math.round(Math.round(Math.abs(seconds) * 1000) / 10)) / 100;

/**
 * L'entrée et la sortie telles qu'on les écrit, au centième : leur somme est l'écart du virage écrit ailleurs
 * (+0,324 et −0,066 s'arrondiraient à +0,32 et −0,07, mais font +0,26). Le centième va où il déforme le moins.
 */
export function writtenGaps({ loss_s: loss, entry_loss_s: entry, exit_loss_s: exit }: Pick<DuelCorner, 'loss_s' | 'entry_loss_s' | 'exit_loss_s'>): { entry: number | null; exit: number | null } {
  if (loss == null || entry == null || exit == null) return { entry, exit };
  const fromExit = { entry: cents(cents(loss) - cents(exit)), exit: cents(exit) };
  const fromEntry = { entry: cents(entry), exit: cents(cents(loss) - cents(entry)) };
  return Math.abs(fromExit.entry - entry) <= Math.abs(fromEntry.exit - exit) ? fromExit : fromEntry;
}

/** Le virage montré d'emblée : celui où je perds le plus. */
export function costliest(corners: readonly DuelCorner[]): DuelCorner | null {
  return corners.reduce<DuelCorner | null>((worst, c) => (c.loss_s != null && (worst?.loss_s == null || c.loss_s > worst.loss_s) ? c : worst), null);
}
