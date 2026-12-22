// Page « Mes moments » : filtres, textes et extraits vidéo de mes plus belles actions. Le choix des
// actions et leur petit plus viennent du serveur (iretro.moments_view) : rien n'est jugé ici.
import type { FilterOption, IconName } from '@/components';
import type { Tone } from '@/design/tones';
import type { MomentsViewDoc } from '@/formats/generated';
import { cornerNumber } from './corners';
import { formatDateTime, formatGap, formatNumber, formatPosition, formatSeconds, gapTone } from './format';
import { momentLabel, type MomentKind } from './race';
import { ALL } from './races';
import { seasonWeekDate, seasonWeekKey, seasonWeekLabel } from './seasonWeek';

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

/** Les listes de filtres de la page : ce que vaut chacune pour un moment, `null` s'il ne le dit pas. */
const FACETS = {
  week: (m: FineMoment) => (m.season_week ? seasonWeekKey(m.season_week) : null),
  track: (m: FineMoment) => m.track ?? null,
  car: (m: FineMoment) => m.car ?? null,
  race: (m: FineMoment) => m.race,
};

export type MomentFacet = keyof typeof FACETS;
export type MomentFilters = Readonly<Record<MomentFacet, string>>;

const FACET_NAMES = Object.keys(FACETS) as MomentFacet[];

export const NO_FILTER: MomentFilters = { week: ALL, track: ALL, car: ALL, race: ALL };

/** Les moments qui passent les listes ; le genre d'action et les favoris se comptent à part. */
export function filterMoments(moments: readonly FineMoment[], filters: MomentFilters): FineMoment[] {
  return moments.filter((m) => FACET_NAMES.every((facet) => filters[facet] === ALL || FACETS[facet](m) === filters[facet]));
}

/**
 * Choisir dans une liste ne mène jamais à une page vide : un autre filtre qui contredit ce choix (la semaine
 * d'un autre circuit) s'efface.
 */
export function chooseFilter(moments: readonly FineMoment[], filters: MomentFilters, facet: MomentFacet, value: string): MomentFilters {
  let next: MomentFilters = { ...NO_FILTER, [facet]: value };
  for (const other of FACET_NAMES) {
    if (other === facet || filters[other] === ALL) continue;
    const candidate = { ...next, [other]: filters[other] };
    if (filterMoments(moments, candidate).length > 0) next = candidate;
  }
  return next;
}

/** Les choix d'une liste. Semaines et courses dans l'ordre reçu (la plus récente en haut), les autres de A à Z. */
export function facetOptions(moments: readonly FineMoment[], filters: MomentFilters, facet: MomentFacet): FilterOption[] {
  // Les courses se comptent par dizaines : seules celles des autres filtres sont proposées.
  const from = facet === 'race' ? filterMoments(moments, { ...filters, race: ALL }) : moments;
  const options = new Map<string, FilterOption>();
  for (const m of from) {
    const id = FACETS[facet](m);
    if (id !== null && !options.has(id)) options.set(id, { id, ...facetText(m, facet) });
  }
  const list = [...options.values()];
  return facet === 'week' || facet === 'race' ? list : list.sort((a, b) => a.label.localeCompare(b.label, 'fr'));
}

function facetText(m: FineMoment, facet: MomentFacet): Omit<FilterOption, 'id'> {
  switch (facet) {
    case 'week':
      return m.season_week ? { label: seasonWeekLabel(m.season_week), detail: seasonWeekDate(m.season_week) } : { label: '' };
    case 'track':
      return { label: trackLabel(m.track) ?? '' };
    case 'car':
      return { label: m.car ?? '' };
    case 'race':
      return { label: formatDateTime(m.date), detail: trackLabel(m.track) ?? undefined };
  }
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

/** « Oulton Park Circuit » : le dernier mot n'apprend rien à côté d'une action. */
export const trackLabel = (track: string | null | undefined): string | null => track?.replace(/ Circuit$/, '') ?? null;

/** La partie de la vidéo à passer en boucle, telle que le serveur l'a choisie. */
export function momentClip({ video }: Pick<FineMoment, 'video'>, src: (path: string) => string): { src: string; from: number; to: number } {
  return { src: src(video.path), from: video.start_s, to: video.end_s };
}
