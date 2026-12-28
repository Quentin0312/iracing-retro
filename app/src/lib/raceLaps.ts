// Bas de la page « Une course » : mes tours sur cette course (régularité, virages face aux pilotes de
// mon niveau) et mon chrono face au vainqueur, tour par tour. Fonctions pures, testées sans navigateur.
// Les mots suivent le vocabulaire de la spec de l'appli (je mets la pression, je suis sous pression,
// attaque ou défense probable, tour propre, pilotes de mon niveau).
import type { ChartPoint, ChartSign } from '@/components/Chart';
import type { Tone } from '@/design/tones';
import type { RaceViewDoc } from '@/formats/generated';
import { atCorner } from './corners';
import { formatGap, formatGapNumber, formatPercent, formatPosition, gapTone, gapToneFrom } from './format';
import { happensInLap, mainMistake, momentKind, momentLabel, placesLost, standaloneMoments, type MomentKind, type RaceLap, type RaceMoment } from './race';

export type RaceCorner = RaceViewDoc['corners'][number];

/** En dessous de cet écart, un virage est « pareil » que les pilotes de mon niveau (gris). Sur une seule
 * course, un écart plus petit vient souvent du hasard ; La semaine, qui réunit les courses, va plus fin. */
export const SAME_GAP_S = 0.15;
/** Demi-largeur de la zone « régulier » autour de ma moyenne, sur la régularité. */
export const STEADY_BAND_S = 0.3;

/**
 * Mes tours propres, chronométrés. Le « tour propre » (vocabulaire) est jugé une seule fois, côté
 * Python (`course_data.is_clean_lap`), et servi tel quel dans `lap.clean` : l'appli ne le recalcule
 * pas. Le tour à l'air libre est une autre notion, qui ne le retire pas.
 */
export function steadyLaps(laps: readonly RaceLap[]): (RaceLap & { time_s: number })[] {
  return laps.filter((lap): lap is RaceLap & { time_s: number } => lap.clean && lap.time_s != null);
}

/** Ce qui écarte un tour de la régularité, en mots courts (« tour 5 : sortie de piste »). */
export function exclusionReason(lap: RaceLap, moments: readonly RaceMoment[]): string | null {
  if (lap.clean) return null;
  if (lap.n === 1) return 'départ';
  if (lap.pit) return 'arrêt au stand';
  // Le jugement est celui d'events.json (iRacing, à défaut le replay) : ma faute du tour, nommée comme sur la
  // frise (un incident l'emporte sur la sortie de piste notée dans le même tour), sinon la sortie de piste.
  const inLap = mainMistake(lap, moments);
  if (lap.off_track && inLap?.kind === 'mistake') return 'sortie de piste';   // une erreur seule ne retire pas le « propre »
  if (inLap) return momentLabel({ ...inLap, opponent: null }).toLowerCase();
  if (lap.off_track) return 'sortie de piste';
  return lap.time_s == null ? 'tour non chronométré' : 'incident';
}

/**
 * Pourquoi un tour roulé normalement n'est pas propre (« sortie de piste »), `null` s'il l'est. Son temps ne
 * compte pas, même plus rapide que mon meilleur tour : il porte partout le point rouge de la régularité. Le
 * départ et un arrêt au stand se disent déjà d'eux-mêmes.
 */
export function notCleanReason(lap: RaceLap, moments: readonly RaceMoment[]): string | null {
  return lap.n === 1 || lap.pit ? null : exclusionReason(lap, moments);
}

/** Couleur d'un virage face aux pilotes de mon niveau : gris tant que l'écart, tel qu'il est écrit, est sous SAME_GAP_S. */
export function cornerTone(gap: number | null | undefined): Tone {
  return gapToneFrom(gap, SAME_GAP_S);
}

interface LapContext {
  pressing: boolean;
  pressed: boolean;
  pressing_share: number | null;
  pressed_share: number | null;
}

/** La pression d'un tour, en mots : celle que je mets et celle que je subis, avec leur part du tour. */
function pressure(lap: LapContext, who: 'me' | 'winner'): string[] {
  const [pressing, pressed] = who === 'me' ? ['Je mets la pression', 'Je suis sous pression'] : ['Met la pression', 'Sous pression'];
  const line = (words: string, share: number | null) => (share == null ? words : `${words} ${formatPercent(share)} du tour`);
  return [...(lap.pressing ? [line(pressing, lap.pressing_share)] : []), ...(lap.pressed ? [line(pressed, lap.pressed_share)] : [])];
}

interface TimedLap {
  n: number;
  time_s: number;
  pit: boolean;
}

/** Un tour plus près que cela du rythme du vainqueur (part d'un tour : 6 s sur 1:40) reste toujours sur l'échelle. */
const OFF_SCALE_SHARE = 0.06;
/** Au-delà de ce nombre de fois mon écart habituel au vainqueur, un tour est hors échelle. */
const OFF_SCALE_FACTOR = 2.5;

/** La valeur du milieu ; de deux, la plus petite : sur une course de deux tours, un tour raté ne fait pas la norme. */
function middle(values: readonly number[]): number {
  return [...values].sort((a, b) => a - b)[Math.floor((values.length - 1) / 2)] ?? 0;
}

/**
 * Juge si un tour se pose au-dessus de l'échelle : bien plus lent que le rythme du vainqueur, et que le rythme du moment
 * (le plus rapide des deux pilotes, au milieu de trois tours, hors stands). C'est l'écart entre les deux courbes qui se
 * lit : quand la pluie les ralentit tous les deux, l'échelle suit.
 */
function offScaleRule(mine: readonly TimedLap[], winners: readonly TimedLap[]): (lap: TimedLap) => boolean {
  const shared = mine.flatMap((lap) => {
    const other = winners.find(({ n }) => n === lap.n);
    return other && !lap.pit && !other.pit ? [{ n: lap.n, fastest: Math.min(lap.time_s, other.time_s) }] : [];
  });
  const pace = middle((winners.length > 0 ? winners : mine).map((lap) => lap.time_s));
  const paceAt = (n: number) => Math.max(pace, middle(shared.filter((lap) => Math.abs(lap.n - n) <= 1).map((lap) => lap.fastest)));
  const room = Math.max(OFF_SCALE_SHARE * pace, OFF_SCALE_FACTOR * middle(mine.map((lap) => lap.time_s - paceAt(lap.n))));
  return (lap) => lap.time_s > paceAt(lap.n) + room;
}

/** Un arrêt au stand tient souvent sur deux tours, l'entrée puis la sortie : nommé une fois, sur le plus long. */
function namesStop(laps: readonly TimedLap[], i: number): boolean {
  const lap = laps[i];
  return Boolean(lap?.pit) && ![laps[i - 1], laps[i + 1]].some((next) => next?.pit && lap && next.time_s > lap.time_s);
}

/** Le signe d'un tour, un seul pour se lire d'un coup d'œil : l'épée, j'attaque ; le bouclier, je défends ; creux, la pression seule. */
const SIGNS: Record<NonNullable<RaceLap['stance']>, ChartSign> = {
  attack: { shape: 'attack' },
  defense: { shape: 'defense' },
  pressing: { shape: 'attack', hollow: true },
  pressed: { shape: 'defense', hollow: true },
};

export interface WinnerComparison {
  me: ChartPoint[];
  winner: ChartPoint[] | null;
  /** Les signes creux qui sont sur le graphique, à mettre en légende (« pression ») ; les pleins se disent d'eux-mêmes. */
  pressure: ChartSign[];
}

/**
 * Mon chrono face au vainqueur, tour par tour, sans le départ (tour 1). À côté de mon point : mon écart à son tour, le
 * signe de ce tour et mon erreur en toutes lettres ; tout le reste est au survol. Le vainqueur a les mêmes signes.
 */
export function winnerComparison(race: Pick<RaceViewDoc, 'laps' | 'moments' | 'winner' | 'corners'>): WinnerComparison {
  const shown = race.laps.filter((lap): lap is RaceLap & { time_s: number } => lap.n > 1 && lap.time_s != null);
  const winnerLaps = (race.winner?.laps ?? []).filter((lap): lap is typeof lap & { time_s: number } => lap.n > 1 && lap.time_s != null);
  const moments = standaloneMoments(race.moments);
  const isOffScale = offScaleRule(shown, winnerLaps);

  const me = shown.map((lap, i): ChartPoint => {
    const mistake = mainMistake(lap, moments);
    const what = mistake && momentLabel({ ...mistake, opponent: null });
    const lost = mistake ? placesLost(mistake) : 0;
    const why = notCleanReason(lap, race.moments);
    // La raison ne se répète pas quand l'erreur la dit déjà, juste dessous.
    const notClean = why && (why === what?.toLowerCase() ? 'pas propre' : `pas propre : ${why}`);
    const rival = winnerLaps.find((other) => other.n === lap.n);
    const gap = rival ? lap.time_s - rival.time_s : null;
    // L'arrêt au stand passe avant l'erreur : c'est lui qui explique le chrono.
    const text = namesStop(shown, i) ? 'arrêt au stand' : what?.toLowerCase();
    const during = (kind: MomentKind) => moments.filter((moment) => momentKind(moment) === kind && happensInLap(lap, moment));
    const [overtakes, inTrouble, overtaken] = [during('overtake'), during('passed'), during('overtaken')];
    const fights = [...lap.contested].sort((a, b) => b.cost_s - a.cost_s);
    // Le même pilote dépassé deux fois à la même place se dit une fois ; la place gagnée ou perdue sur le tour, seulement si rien d'autre ne la dit.
    const passed = [...new Set([...overtakes, ...inTrouble, ...overtaken].map((moment) => momentLabel(moment)))];
    const change = lost > 0 ? [] : placeChange(lap).filter((places) => !passed.some((label) => label.endsWith(places)));
    return {
      x: lap.n,
      y: lap.time_s,
      ...(isOffScale(lap) ? { offScale: true } : {}),
      ...(mistake ? { tone: 'incident' } : why ? { tone: 'loss' } : {}),
      ...(lap.clean ? {} : { note: notClean ?? exclusionReason(lap, race.moments) ?? '' }),
      label: {
        ...(gap != null ? { value: formatGapNumber(gap), fullValue: formatGap(gap), tone: gapTone(gap, 1) } : {}),
        ...(text ? { text } : {}),
        ...(lap.stance ? { sign: SIGNS[lap.stance] } : {}),
      },
      details: [
        ...(what ? [`${what}${lost > 0 ? `, je perds ${lost} ${lost > 1 ? 'places' : 'place'}` : ''}`] : []),
        ...change,
        ...passed,
        ...fights.slice(0, 2).map((fight) => fightLabel(fight, race.corners)),
        ...pressure(lap, 'me'),
      ],
    };
  });
  const winner = winnerLaps.map(
    (lap, i): ChartPoint => ({
      x: lap.n,
      y: lap.time_s,
      ...(isOffScale(lap) ? { offScale: true } : {}),
      ...(lap.pit ? { note: 'arrêt au stand' } : lap.clean ? {} : { tone: 'loss', note: 'pas propre' }),
      label: { ...(namesStop(winnerLaps, i) ? { text: 'arrêt au stand' } : {}), ...(lap.stance ? { sign: SIGNS[lap.stance] } : {}) },
      details: [...placeChange(lap), ...pressure(lap, 'winner')],
    }),
  );
  const alone = new Set([...shown, ...(race.winner ? winnerLaps : [])].map((lap) => lap.stance));
  return { me, winner: race.winner ? winner : null, pressure: (['pressing', 'pressed'] as const).filter((stance) => alone.has(stance)).map((stance) => SIGNS[stance]) };
}

/** « P4 à P5 » : la place avant et après un tour où elle change. */
function placeChange(lap: { position: number | null; places: number | null }): string[] {
  return lap.position != null && lap.places ? [`${formatPosition(lap.position + lap.places)} à ${formatPosition(lap.position)}`] : [];
}

const fightLabel = ({ corner, cost_s, close_car }: RaceLap['contested'][number], corners: readonly RaceCorner[]) =>
  `${close_car === 'ahead' ? 'Attaque' : 'Défense'} probable ${atCorner(corner, corners.find((c) => c.id === corner)?.name)}, ${formatGap(cost_s)}`;
