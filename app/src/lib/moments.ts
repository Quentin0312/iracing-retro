// Page « Mes moments » : filtres, textes et extraits vidéo de mes plus belles actions. Le choix des
// actions et leur petit plus viennent du serveur (iretro.moments_view) : rien n'est jugé ici.
import type { IconName } from '@/components';
import type { Tone } from '@/design/tones';
import type { MomentsViewDoc } from '@/formats/generated';
import { cornerNumber } from './corners';
import { formatGap, formatNumber, formatPosition, formatSeconds, gapTone } from './format';
import { filterByPeriod, type Period } from './period';
import { momentLabel, type MomentKind } from './race';
import { ALL, groupByWeek } from './races';
import { LEAD_IN_S, LEAD_OUT_S } from './week';

export type FineMoment = MomentsViewDoc['moments'][number];
export type Highlight = NonNullable<FineMoment['highlight']>;

/** Les genres d'action du filtre. Départ et arrivée ont la même marque dans la frise : un seul choix. */
export type MomentGroup = 'overtake' | 'battle' | 'avoidance' | 'line';

export const MOMENT_GROUPS: readonly { id: MomentGroup; label: string; shape: MomentKind }[] = [
  { id: 'overtake', label: 'Dépassements', shape: 'overtake' },
  { id: 'battle', label: 'Batailles', shape: 'battle' },
  { id: 'avoidance', label: 'Incidents évités', shape: 'other' },
  { id: 'line', label: 'Départs, arrivées', shape: 'start' },
];

export function groupOf(moment: Pick<FineMoment, 'type'>): MomentGroup {
  return moment.type === 'start' || moment.type === 'finish' ? 'line' : moment.type;
}

/** La marque d'un moment, celle du filtre : un incident évité garde son losange même s'il me fait gagner
 * une place (la frise d'Une course en fait un triangle), sinon le filtre et les cartes se contrediraient. */
export function shapeOf(moment: Pick<FineMoment, 'type'>): MomentKind {
  return MOMENT_GROUPS.find((g) => g.id === groupOf(moment))?.shape ?? 'other';
}

export interface MomentFilters {
  track: string;
  car: string;
  period: Period;
  favorites: boolean;
}

export const momentTime = (moment: Pick<FineMoment, 'date'>): number | null => {
  const t = moment.date ? new Date(moment.date).getTime() : Number.NaN;
  return Number.isNaN(t) ? null : t;
};

/** Les moments qui passent les filtres, hors genre d'action (compté à part pour chaque genre). */
export function filterMoments(moments: readonly FineMoment[], filters: MomentFilters, now: number): FineMoment[] {
  const kept = moments.filter(
    (m) => (filters.track === ALL || m.track === filters.track) && (filters.car === ALL || m.car === filters.car) && (!filters.favorites || m.favorite),
  );
  if (filters.period === 'all') return kept;
  return filterByPeriod(
    kept.filter((m) => momentTime(m) !== null),
    (m) => momentTime(m) ?? 0,
    filters.period,
    now,
  );
}

/** À côté de la marque : contre qui. Le départ, sans adversaire, porte son nom. */
export function momentName(moment: Pick<FineMoment, 'type' | 'opponent'>): string {
  if (moment.type === 'start') return 'Départ';
  return moment.opponent ?? (moment.type === 'finish' ? 'Arrivée' : 'Un pilote');
}

/** L'action en toutes lettres (« Je dépasse Keller, P6 à P5 ») : au survol et pour les lecteurs d'écran. */
export function momentSentence(moment: FineMoment): string {
  const label = momentLabel(moment);
  return moment.type === 'finish' && moment.opponent ? `${label}, au coude à coude avec ${moment.opponent}` : label;
}

/** Le virage : son vrai nom, ou son seul numéro (« 4 ») ; l'icône dit déjà que c'est un virage. */
export const cornerLabel = ({ corner }: Pick<FineMoment, 'corner'>): string | null =>
  corner && (corner.name !== corner.id ? corner.name : cornerNumber(corner.id));

/** Le petit plus d'une action qui sort du lot : une icône et une valeur ; la phrase au survol. L'écart à
 * l'arrivée se passe d'icône : la marque dit l'arrivée, le signe et la couleur disent qui est devant. */
export function highlightOf({ kind, value }: Highlight): { icon: IconName | null; text: string | null; sentence: string; tone?: Tone } {
  const n = value ?? 0;
  switch (kind) {
    case 'last_lap':
      return { icon: 'flag', text: null, sentence: 'Dans le dernier tour' };
    case 'places':
      return { icon: 'climb', text: `+${n}`, sentence: `${n} places d’un coup`, tone: 'gain' };
    case 'side_by_side':
      return { icon: 'side-by-side', text: formatSeconds(n, 0), sentence: `Côte à côte pendant ${formatSeconds(n, 0)}` };
    case 'battle_laps':
      return { icon: 'battle', text: `${n} tours`, sentence: `${n} tours de bataille` };
    case 'irating': {
      const gap = formatNumber(Math.floor(n / 10) * 10);
      return { icon: 'driver', text: `+${gap} iR`, sentence: `Face à un pilote à +${gap} d’iRating` };
    }
    case 'finish_ahead':
      return { icon: null, text: formatGap(-n), tone: gapTone(-n), sentence: `Arrivée ${formatSeconds(n)} devant` };
    case 'finish_behind':
      return { icon: null, text: formatGap(n), tone: gapTone(n), sentence: `Arrivée à ${formatSeconds(n)}` };
  }
}

/** La place avant et après, quand elle a changé ; sinon celle de l'arrivée. */
export function placesOf(moment: Pick<FineMoment, 'type' | 'position_before' | 'position_after'>): { before: number; after: number } | string | null {
  const { position_before: before, position_after: after } = moment;
  if (moment.type === 'finish') return after != null ? formatPosition(after) : null;
  return before != null && after != null && before !== after ? { before, after } : null;
}

export interface MomentSection {
  key: string;
  track: string | null;
  week: string;
  items: FineMoment[];
}

/**
 * Une rubrique par semaine et par circuit, dans l'ordre reçu : le circuit et la semaine se lisent une fois
 * dans son titre au lieu de se répéter sur chaque carte.
 */
export function momentSections(moments: readonly FineMoment[], now: number): MomentSection[] {
  return groupByWeek(moments, momentTime, now).flatMap((week) => {
    const byTrack = new Map<string | null, FineMoment[]>();
    for (const moment of week.items) byTrack.set(moment.track ?? null, [...(byTrack.get(moment.track ?? null) ?? []), moment]);
    return [...byTrack].map(([track, items]) => ({ key: `${week.start}/${track}`, track, week: week.label, items }));
  });
}

/** « Oulton Park Circuit » : le dernier mot n'apprend rien à côté d'une action. */
export const trackLabel = (track: string | null | undefined): string | null => track?.replace(/ Circuit$/, '') ?? null;

/** La partie de la vidéo à passer en boucle : quelques secondes avant l'action, un peu après. */
export function momentClip({ video }: Pick<FineMoment, 'video'>, src: (path: string) => string, leadIn: number = LEAD_IN_S): { src: string; from: number; to: number } {
  return { src: src(video.path), from: Math.max(0, video.start_s - leadIn), to: video.end_s + LEAD_OUT_S };
}
