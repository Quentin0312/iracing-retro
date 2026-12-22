// Bas de la page « Une course » : mes tours sur cette course (régularité, virages face aux pilotes de
// mon niveau) et mon chrono face au vainqueur, tour par tour. Fonctions pures, testées sans navigateur.
// Les mots suivent le vocabulaire de la spec de l'appli (je mets la pression, je suis sous pression,
// attaque ou défense probable, tour propre, pilotes de mon niveau).
import type { MarkTone, Tone } from '@/design/tones';
import type { RaceViewDoc } from '@/formats/generated';
import { atCorner } from './corners';
import { formatGap, formatPercent, gapTone } from './format';
import { momentKind, momentLabel, placesLost, standaloneMoments, type RaceLap, type RaceMoment } from './race';

export type RaceCorner = RaceViewDoc['corners'][number];

/** En dessous de cet écart, un virage est « pareil » que les pilotes de mon niveau (gris). */
export const SAME_GAP_S = 0.05;
/** Demi-largeur de la zone « régulier » autour de ma moyenne, sur la régularité. */
export const STEADY_BAND_S = 0.3;

export function mean(values: readonly number[]): number | null {
  return values.length > 0 ? values.reduce((sum, v) => sum + v, 0) / values.length : null;
}

/**
 * Mes tours propres, chronométrés. Le « tour propre » (vocabulaire) est jugé une seule fois, côté
 * Python (`course_data.is_clean_lap`), et servi tel quel dans `lap.clean` : l'appli ne le recalcule
 * pas. Le tour à l'air libre est une autre notion, qui ne le retire pas.
 */
export function steadyLaps(laps: readonly RaceLap[]): (RaceLap & { time_s: number })[] {
  return laps.filter((lap): lap is RaceLap & { time_s: number } => lap.clean && lap.time_s != null);
}

/**
 * L'instant où un moment a lieu : son pic, ou son début pour un incident (qui commence à la perte de
 * contrôle). Sa fenêtre s'ouvre plusieurs secondes avant, parfois dans le tour précédent.
 */
export function momentInstant(m: RaceMoment): number | null {
  return m.kind === 'incident' ? m.start_s : (m.peak_s ?? m.start_s);
}

/** Le moment a lieu pendant ce tour : à son pic, ou à son début pour un incident. */
export function happensInLap(lap: RaceLap, m: RaceMoment): boolean {
  const t = momentInstant(m);
  return t != null && lap.start_s != null && lap.end_s != null && t >= lap.start_s && t < lap.end_s;
}

/** Ce qui écarte un tour de la régularité, en mots courts (« tour 5 : sortie de piste »). */
export function exclusionReason(lap: RaceLap, moments: readonly RaceMoment[]): string | null {
  if (lap.clean) return null;
  if (lap.n === 1) return 'départ';
  if (lap.pit) return 'arrêt au stand';
  // Le jugement est celui d'iRacing, tel qu'events.json le donne : ma faute du tour, nommée comme sur la
  // frise (un incident l'emporte sur la sortie de piste notée dans le même tour), sinon la sortie de piste.
  const inLap = moments.find((m) => momentKind(m) === 'mistake' && m.part_of == null && happensInLap(lap, m));
  if (inLap) return momentLabel({ ...inLap, opponent: null }).toLowerCase();
  if (lap.off_track) return 'sortie de piste';
  return lap.time_s == null ? 'tour non chronométré' : 'incident noté par iRacing';
}

/** Couleur d'un virage face aux pilotes de mon niveau : gris tant que l'écart est sous SAME_GAP_S. */
export function cornerTone(gap: number | null | undefined): Tone {
  if (gap == null || Math.abs(gap) < SAME_GAP_S) return 'neutral';
  return gapTone(gap);
}

/** Le virage où je perds le plus face aux pilotes de mon niveau, s'il y en a un où je perds vraiment. */
export function worstCorner(corners: readonly RaceCorner[]): RaceCorner | null {
  let worst: RaceCorner | null = null;
  for (const corner of corners) {
    if (corner.gap_s != null && corner.gap_s >= SAME_GAP_S && (worst === null || corner.gap_s > (worst.gap_s ?? 0))) worst = corner;
  }
  return worst;
}

export interface LapPoint {
  x: number;
  y: number;
}

export interface LapBand {
  x: number;
  above: boolean;
  below: boolean;
  description: string;
}

export interface LapMark {
  x: number;
  y: number;
  shape: 'up' | 'down' | 'diamond' | 'square';
  tone: MarkTone;
  place: 'on' | 'above';
  label?: string;
  detail?: string;
  description: string;
}

interface LapContext {
  n: number;
  pressing: boolean;
  pressed: boolean;
  pressing_share: number | null;
  pressed_share: number | null;
}

/** Bande de contexte d'un tour : au-dessus = je mets la pression, au-dessous = je suis sous pression. */
export function contextBand(lap: LapContext, who: 'me' | 'winner'): LapBand | null {
  if (!lap.pressing && !lap.pressed) return null;
  const share = (value: number | null) => (value == null ? '' : ` ${formatPercent(value)} du tour`);
  const words =
    who === 'me'
      ? [lap.pressing && `je mets la pression${share(lap.pressing_share)}`, lap.pressed && `je suis sous pression${share(lap.pressed_share)}`]
      : [lap.pressing && `met la pression${share(lap.pressing_share)}`, lap.pressed && `sous pression${share(lap.pressed_share)}`];
  return { x: lap.n, above: lap.pressing, below: lap.pressed, description: words.filter(Boolean).join(', ') };
}

export interface WinnerComparison {
  me: { points: LapPoint[]; bands: LapBand[] };
  winner: { points: LapPoint[]; bands: LapBand[] } | null;
  marks: LapMark[];
}

/**
 * Mon chrono face au vainqueur, tour par tour, sans le départ (tour 1). Sur ma ligne : les bandes de
 * pression, mes dépassements (triangles de la frise), une erreur nommée avec son coût sur ma moyenne
 * des tours propres, sinon une attaque ou défense probable avec son coût dans le virage.
 */
export function winnerComparison(race: Pick<RaceViewDoc, 'laps' | 'moments' | 'winner' | 'corners'>): WinnerComparison {
  const shown = race.laps.filter((lap): lap is RaceLap & { time_s: number } => lap.n > 1 && lap.time_s != null);
  const steady = mean(steadyLaps(race.laps).map((lap) => lap.time_s));
  const moments = standaloneMoments(race.moments);
  const inLap = happensInLap;
  const marks: LapMark[] = [];
  for (const lap of shown) {
    const mistake = moments.find((m) => momentKind(m) === 'mistake' && inLap(lap, m));
    const cost = steady != null ? lap.time_s - steady : null;
    if (mistake) {
      const what = momentLabel({ ...mistake, opponent: null });
      const lost = placesLost(mistake);
      marks.push({
        x: lap.n,
        y: lap.time_s,
        shape: 'diamond',
        tone: 'incident',
        place: 'on',
        label: what.toLowerCase(),
        ...(cost != null ? { detail: formatGap(cost) } : {}),
        description: `${what}${cost != null ? `, ${formatGap(cost)} sur ma moyenne des tours propres` : ''}${
          lost > 0 ? `, je perds ${lost} ${lost > 1 ? 'places' : 'place'}` : ''
        }`,
      });
    } else {
      const fight = [...lap.contested].sort((a, b) => b.cost_s - a.cost_s)[0];
      if (fight) {
        const kind = fight.close_car === 'ahead' ? 'attaque' : 'défense';
        marks.push({
          x: lap.n,
          y: lap.time_s,
          shape: 'square',
          tone: 'neutral',
          place: 'on',
          description: `${kind.charAt(0).toUpperCase()}${kind.slice(1)} probable ${atCorner(fight.corner, race.corners.find((c) => c.id === fight.corner)?.name)}, ${formatGap(fight.cost_s)} sur mon temps médian dans ce virage`,
        });
      }
    }
    // Un seul triangle par sens et par tour, même pour plusieurs dépassements : le détail au survol.
    // Une place gagnée sur une voiture en difficulté, sans réaction : le même triangle, en gris.
    for (const [kind, shape, tone] of [
      ['overtake', 'up', 'gain'],
      ['passed', 'up', 'muted'],
      ['overtaken', 'down', 'loss'],
    ] as const) {
      const these = moments.filter((x) => inLap(lap, x) && momentKind(x) === kind);
      if (these.length === 0) continue;
      marks.push({ x: lap.n, y: lap.time_s, shape, tone, place: 'above', description: these.map((m) => momentLabel(m)).join(' ; ') });
    }
  }
  const bandsOf = (laps: readonly LapContext[], who: 'me' | 'winner') =>
    laps.flatMap((lap) => {
      const band = contextBand(lap, who);
      return band ? [band] : [];
    });
  const winnerLaps = (race.winner?.laps ?? []).filter((lap) => lap.n > 1 && lap.time_s != null);
  return {
    me: { points: shown.map((lap) => ({ x: lap.n, y: lap.time_s })), bands: bandsOf(shown, 'me') },
    winner: race.winner
      ? {
          points: winnerLaps.map((lap) => ({ x: lap.n, y: lap.time_s ?? 0 })),
          bands: bandsOf(winnerLaps, 'winner'),
        }
      : null,
    marks,
  };
}
