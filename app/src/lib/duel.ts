// Moi face à un pilote plus rapide de ma course, virage par virage : où poser chaque chose sur la ligne d'un
// virage, et quel passage de la vidéo le montre. Fonctions pures, testées sans navigateur.
import type { RaceViewDoc } from '@/formats/generated';
import { clipSegments, videoSeconds, type TimeRange, type VideoSegment } from './player/playlist';
import { carProgressAt } from './race';

export type RaceReference = NonNullable<RaceViewDoc['reference']>;
export type DuelCorner = RaceReference['corners'][number];
export type DuelDriving = DuelCorner['me'];

/** Le point le plus lent, au milieu de la ligne. */
export const APEX_AT = 0.5;
/** Jusque-là, un mètre de piste a partout la même largeur ; au-delà, la fin de la ligne droite, resserrée. */
export const PLOT_END = 0.8;
const BRAKE_ROOM = 1.15; // la ligne commence un peu avant le premier des deux freinages
const MIN_BEFORE_M = 60;
const MAX_BEFORE_M = 400;
const MAX_APPROACH_S = 10; // au plus, ce que la vidéo montre avant le virage

/** Du premier avancement au second, en part de tour, dans le sens de la course (un virage peut enjamber la ligne). */
const ahead = (from: number, to: number) => (((to - from) % 1) + 1) % 1;

export type DuelSpan = Pick<DuelCorner, 'start_pct' | 'apex_pct' | 'end_pct'> & { me: Pick<DuelDriving, 'brake_m'> & Partial<Pick<DuelDriving, 'phases'>>; ref: Pick<DuelDriving, 'brake_m'> };

/** Mètres de l'entrée du virage à son point le plus lent. */
const approachMetres = (corner: Pick<DuelCorner, 'start_pct' | 'apex_pct'>, trackM: number) => ahead(corner.start_pct, corner.apex_pct) * trackM;

/** Mètres montrés avant le point le plus lent. */
export function shownBefore(corner: DuelSpan, trackM: number): number {
  const approach = approachMetres(corner, trackM);
  const brakes = [corner.me.brake_m, corner.ref.brake_m, corner.me.brake_m === null ? corner.me.phases?.brake_m : null].filter((m): m is number => m != null);
  return brakes.length > 0 ? Math.max(MIN_BEFORE_M, Math.max(...brakes) * BRAKE_ROOM) : Math.min(MAX_BEFORE_M, Math.max(MIN_BEFORE_M, approach));
}

/** Place sur la ligne, de 0 à 1, d'un point à `metres` avant le plus lent (négatif : après lui). */
export function beforeApex(metres: number, before: number): number {
  return APEX_AT * (1 - metres / before);
}

/** Place sur la ligne d'un avancement sur le tour ; `null` hors du virage montré. */
export function duelPosition(corner: DuelSpan, trackM: number, progress: number): number | null {
  const toApex = ahead(progress, corner.apex_pct) * trackM;
  const before = shownBefore(corner, trackM);
  if (toApex <= before) return beforeApex(toApex, before);
  const exit = exitMetres(corner, trackM);
  const past = ahead(corner.apex_pct, progress) * trackM;
  if (past > exit) return null;
  const at = beforeApex(-past, before);
  if (at <= PLOT_END) return at;
  const drawn = ((PLOT_END - APEX_AT) / APEX_AT) * before;
  return PLOT_END + (1 - PLOT_END) * ((past - drawn) / (exit - drawn));
}

/** Mètres du point le plus lent au bout de la ligne droite. */
const exitMetres = (corner: DuelSpan, trackM: number) => ahead(corner.apex_pct, corner.end_pct) * trackM;

export interface Point {
  /** Place sur la ligne, de 0 à 1. */
  x: number;
  /** Hauteur, de 0 (en haut, le plus rapide des deux) à 1 (le plus lent). */
  y: number;
}

export interface SpeedLine {
  points: Point[];
  /** Où s'écrit la vitesse la plus basse : à l'aplomb de la pointe de la courbe, sans toucher aucune des deux. */
  label: Point & { above: boolean };
}
/** Demi-largeur d'un nombre, sur la ligne la plus étroite de l'appli. */
const LABEL_HALF = 0.08;

/** Nos deux courbes de vitesse sur la même échelle, dans le virage montré ; `null` quand elles ne sont pas connues. */
export function speedLines(corner: DuelSpan & Pick<DuelCorner, 'speed'>, trackM: number): { me: SpeedLine; ref: SpeedLine } | null {
  const speed = corner.speed;
  if (!speed) return null;
  const before = shownBefore(corner, trackM);
  const exit = exitMetres(corner, trackM);
  const seen = (values: readonly (number | null)[]) =>
    values.flatMap((kmh, i) => {
      const metres = speed.from_m + i * speed.step_m;
      const x = beforeApex(-metres, before);
      return kmh === null || x < 0 || x > PLOT_END || metres > exit ? [] : [{ x, kmh }];
    });
  const entry = beforeApex(approachMetres(corner, trackM), before);
  const mine = seen(speed.my_kmh);
  const theirs = seen(speed.ref_kmh);
  const all = [...mine, ...theirs].map((p) => p.kmh);
  if (mine.length < 2 || theirs.length < 2) return null;
  const top = Math.max(...all);
  const range = top - Math.min(...all) || 1;
  const drawn = (points: { x: number; kmh: number }[]): Point[] => points.map(({ x, kmh }) => ({ x, y: (top - kmh) / range }));
  const me = drawn(mine);
  const ref = drawn(theirs);
  // La pointe est celle de ce virage : le dessin peut remonter jusque dans le virage d'avant.
  const tip = (points: Point[]) => (points.some((p) => p.x >= entry) ? points.filter((p) => p.x >= entry) : points).reduce((low, p) => (p.y > low.y ? p : low));
  const refFaster = tip(ref).y <= tip(me).y;
  const label = (points: Point[], above: boolean) => {
    const { x } = tip(points);
    const near = [...me, ...ref].filter((p) => Math.abs(p.x - x) <= LABEL_HALF).map((p) => p.y);
    return { x, y: above ? Math.min(...near) : Math.max(...near), above };
  };
  return { me: { points: me, label: label(me, !refFaster) }, ref: { points: ref, label: label(ref, refFaster) } };
}

/** `lift` : une reprise que je relâche ; `again` : celle qui la suit. */
export type PhaseKind = 'braking' | 'trail' | 'pickup' | 'lift' | 'again' | 'full';
export interface Phase {
  kind: PhaseKind;
  from: number;
  to: number;
}

/** Plus court, un relâchement pendant la reprise ne se verrait pas. */
const MIN_PICK_UP = 0.04;

/** Mes gestes sur la ligne, dans l'ordre : freinage, trail braking, reprise, pleine charge ; vide sans télémétrie. */
export function phasesOf(corner: DuelSpan & { me: Pick<DuelDriving, 'brake_m' | 'phases'> }, trackM: number): Phase[] {
  const marks = corner.me.phases;
  if (!marks || marks.release_m === null) return [];
  // Le trait de mon freinage, comparable à celui de l'autre pilote ; à défaut, ce que dit ma pédale.
  const seen = corner.me.brake_m;
  const brake = Math.max(marks.release_m, seen !== null && seen > marks.release_m ? seen : (marks.brake_m ?? 0));
  const before = shownBefore(corner, trackM);
  const end = Math.min(PLOT_END, beforeApex(-exitMetres(corner, trackM), before));
  const at = (metres: number) => Math.min(end, beforeApex(metres, before));
  // Je tourne déjà en commençant à freiner : tout le freinage est du trail braking.
  const turnIn = marks.turn_in_m === null ? marks.release_m : Math.min(brake, Math.max(marks.release_m, marks.turn_in_m));
  const phases: Phase[] = [
    { kind: 'braking', from: at(brake), to: at(turnIn) },
    { kind: 'trail', from: at(turnIn), to: at(marks.release_m) },
  ];
  if (marks.throttle_m !== null) {
    const throttle = Math.min(marks.throttle_m, marks.release_m);
    const full = marks.full_throttle_m === null ? null : Math.min(marks.full_throttle_m, throttle);
    const drop = marks.first_drop_m;
    const pickUpEnd = full === null ? end : at(full);
    if (drop !== null && at(drop) - at(throttle) >= MIN_PICK_UP && pickUpEnd - at(drop) >= MIN_PICK_UP) phases.push({ kind: 'lift', from: at(throttle), to: at(drop) }, { kind: 'again', from: at(drop), to: pickUpEnd });
    else phases.push({ kind: 'pickup', from: at(throttle), to: pickUpEnd });
    if (full !== null) phases.push({ kind: 'full', from: at(full), to: end });
  }
  return phases.filter((p) => p.to > p.from);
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
  return { segments: shown, thumbnail: { src: still.src, at: videoSeconds(still, still.videoStart, passage.apex) } };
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
