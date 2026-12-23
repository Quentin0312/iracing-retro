// Mise en place du calque « Mes moments » : ma place au fil de la course, mes actions posées dessus au moment
// où elles arrivent, et mes batailles en barres dessous. Tout est à l'échelle de la barre de lecture : un
// instant tombe à l'aplomb du curseur. Fonctions pures, testées sans navigateur.
import { assignLanes, groupMarks, type MomentKind } from '../race';
import { playlistDuration, playlistPosition, playlistTime, type VideoSegment } from './playlist';

export interface BandMoment {
  id: string;
  kind: MomentKind;
  /** Secondes de session : l'instant fort, puis l'étendue. Une bataille est une barre, le reste une marque. */
  at: number;
  start: number;
  end: number;
  /** Ce qui se dit pendant le moment (« Je dépasse Keller, P6 à P5 »). */
  title: string;
  /** Au survol et pour les lecteurs d'écran : la même chose, avec le tour. */
  label: string;
  opponent?: string;
  /** Ma place à l'instant fort, pour poser la marque : 5,5 entre P6 et P5. Absente : celle de la courbe. */
  place?: number;
}

/** Ma place à pas fixe, une valeur toutes les `step` secondes depuis `start`. */
export interface BandPlaces {
  start: number;
  step: number;
  values: readonly (number | null)[];
}

export interface BandLayout {
  height: number;
  /** Une ligne fine par place entre ma meilleure et ma moins bonne ; `label` : assez de place pour l'écrire. */
  rows: { place: number; y: number; label: boolean }[];
  path: string;
  marks: { id: string; kind: MomentKind; x: number; y: number; members: BandMoment[] }[];
  battles: { id: string; x: number; y: number; width: number; named: boolean; moment: BandMoment }[];
  graphHeight: number;
}

const GRAPH = 62; // hauteur visée entre ma meilleure et ma moins bonne place
const ROW_MIN = 7;
const ROW_MAX = 16;
const PAD_TOP = 13;
const PAD_BOTTOM = 11;
const LABEL_ROW = 12; // un nom de place fait 11 px de haut
export const MARK_SIZE = 20;
const COUNT_WIDTH = 10;
export const BATTLE_HEIGHT = 14;
const LANE = BATTLE_HEIGHT + 2;
const BATTLE_MIN = 6;
const LETTER = 6; // largeur moyenne d'une lettre en 11 px

/** Ma place à l'instant t, ou `null` hors de la course. */
export function placeAt(places: BandPlaces, t: number): number | null {
  const i = Math.round((t - places.start) / places.step);
  return places.values[Math.min(places.values.length - 1, Math.max(0, i))] ?? null;
}

/**
 * Écarte des marques trop proches sans changer leur ordre, en les déplaçant le moins possible au total :
 * deux moments au même instant se lisent tous les deux.
 */
export function spreadApart(wanted: readonly number[], widths: readonly number[], min: number, max: number): number[] {
  // Décalées de la place prise par les précédentes, les marques n'ont plus qu'à rester dans l'ordre : celles
  // qui se doublent partagent leur moyenne (régression isotone).
  const offsets: number[] = [];
  widths.forEach((width, i) => {
    offsets.push(i === 0 ? 0 : (offsets[i - 1] ?? 0) + ((widths[i - 1] ?? 0) + width) / 2);
  });
  const blocks: { sum: number; count: number }[] = [];
  wanted.forEach((x, i) => {
    blocks.push({ sum: x - (offsets[i] ?? 0), count: 1 });
    for (let last = blocks.at(-1), before = blocks.at(-2); last && before && before.sum / before.count > last.sum / last.count; last = blocks.at(-1), before = blocks.at(-2)) {
      blocks.pop();
      before.sum += last.sum;
      before.count += last.count;
    }
  });
  const total = offsets.at(-1) ?? 0;
  return blocks
    .flatMap(({ sum, count }) => Array.from({ length: count }, () => sum / count))
    .map((x, i) => Math.max(min, Math.min(x, max - total)) + (offsets[i] ?? 0));
}

/** La largeur d'une marque : plus large quand elle en réunit plusieurs, avec leur nombre. */
export const markWidth = (members: number): number => MARK_SIZE + (members > 1 ? COUNT_WIDTH : 0);

export function layoutBand(moments: readonly BandMoment[], places: BandPlaces, segments: readonly VideoSegment[], width: number): BandLayout {
  const duration = Math.max(1, playlistDuration(segments));
  const x = (position: number) => (position / duration) * width;

  // Seulement mes places de cette course : la courbe tient en peu de hauteur et ses marches se voient.
  const known = places.values.filter((v): v is number => v !== null);
  const best = known.length > 0 ? Math.min(...known) : 1;
  const worst = known.length > 0 ? Math.max(...known) : 1;
  const row = Math.min(ROW_MAX, Math.max(ROW_MIN, GRAPH / Math.max(1, worst - best)));
  const y = (place: number) => PAD_TOP + (Math.min(worst, Math.max(best, place)) - best) * row;
  const graphHeight = y(worst) + PAD_BOTTOM;
  const every = Math.ceil(LABEL_ROW / row);
  const rows = Array.from({ length: worst - best + 1 }, (_, i) => ({
    place: best + i,
    y: y(best + i),
    // La dernière place est toujours écrite ; une voisine trop proche lui laisse la sienne.
    label: i === worst - best || (i % every === 0 && worst - best - i >= every),
  }));

  // La courbe, morceau par morceau : rien n'est tracé entre deux clips.
  const path = segments.map((segment, index) => {
    const at = (t: number) => x(playlistTime(segments, index, t)).toFixed(1);
    let d = '';
    let last: number | null = null;
    let lastT = segment.from;
    for (let i = Math.max(0, Math.ceil((segment.from - places.start) / places.step)); i < places.values.length; i++) {
      const t = places.start + i * places.step;
      if (t > segment.to) break;
      const value = places.values[i] ?? null;
      if (value !== last) {
        if (last !== null) d += `H${at(value === null ? lastT : t)}`;
        if (value !== null) d += last === null ? `M${at(t)} ${y(value).toFixed(1)}` : `V${y(value).toFixed(1)}`;
        last = value;
      }
      if (value !== null) lastT = t;
    }
    return last === null ? d : `${d}H${at(lastT)}`;
  }).join('');

  // Chaque moment à sa place dans la vidéo ; ceux qu'elle ne montre pas n'y sont pas.
  const placed = moments.flatMap((moment) => {
    if (moment.kind === 'battle') return [];
    const position = playlistPosition(segments, moment.at);
    return position === null ? [] : [{ kind: moment.kind, at: x(position), moment }];
  });
  const groups = groupMarks(placed, (at) => at, MARK_SIZE);
  const centers = spreadApart(
    groups.map((g) => g.at),
    groups.map((g) => markWidth(g.members.length)),
    0,
    width,
  );
  const marks = groups.map((group, i) => {
    const members = group.members.map((m) => m.moment);
    const at = members.map((m) => m.place ?? placeAt(places, m.at) ?? best);
    return { id: group.moment.id, kind: group.kind, x: centers[i] ?? group.at, y: y((Math.min(...at) + Math.max(...at)) / 2), members };
  });

  // Une bataille se coupe aux limites des clips : on garde la partie montrée.
  const bars = moments
    .filter((m) => m.kind === 'battle')
    .flatMap((moment) =>
      segments.flatMap((segment, index) => {
        const from = Math.max(moment.start, segment.from);
        const to = Math.min(moment.end, segment.to);
        if (to <= from) return [];
        const left = x(playlistTime(segments, index, from));
        return [{ id: `${moment.id}-${index}`, x: left, width: Math.max(BATTLE_MIN, x(playlistTime(segments, index, to)) - left), moment }];
      }),
    );
  const lanes = assignLanes(bars.map((b) => ({ start: b.x, end: b.x + b.width })), 2);
  const battles = bars.map((bar, i) => ({
    ...bar,
    y: graphHeight + (lanes[i] ?? 0) * LANE,
    named: bar.width >= (bar.moment.opponent?.length ?? 0) * LETTER + 6,
  }));
  const laneCount = Math.max(0, ...lanes.map((lane) => lane + 1));
  return { height: graphHeight + laneCount * LANE + (laneCount > 0 ? 4 : 0), rows, path, marks, battles, graphHeight };
}

/** L'action en cours à l'instant t. Une bataille n'en est pas une : sa barre, sous le curseur, la montre déjà. */
export function momentAt(moments: readonly BandMoment[], t: number): BandMoment | null {
  return moments.find((m) => m.kind !== 'battle' && t >= m.start && t <= m.end) ?? null;
}
