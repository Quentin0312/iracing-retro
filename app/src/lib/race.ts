// Ce que la page « Une course » tire de la vue servie par le serveur local (RaceViewDoc) :
// catégories et libellés des moments, valeurs à un instant de la course, points de la carte,
// lecture enchaînée des clips du Résumé. Fonctions pures, testées sans navigateur.
import type { RaceViewDoc } from '@/formats/generated';
import { formatGap, formatPosition } from './format';

export type RaceMoment = RaceViewDoc['moments'][number];
export type RaceLap = RaceViewDoc['laps'][number];
export type RaceTimeline = RaceViewDoc['timeline'];

/**
 * Catégories de la frise « Mes moments », validées avec Quentin le 20/12 : mes actions en marques
 * (je dépasse, je suis dépassé, erreur, départ, arrivée) et chaque bataille en barre.
 * `passed` : une place gagnée sans réaction sur une voiture en perdition (décision de Quentin du 20/12) :
 * pas un dépassement comme les autres, le même triangle en gris.
 * `other` regroupe ce qui reste rare (incident évité devant moi, sortie des stands).
 */
export type MomentKind = 'overtake' | 'passed' | 'overtaken' | 'mistake' | 'start' | 'finish' | 'battle' | 'other';

/** Ce qu'il faut d'un moment pour le ranger et le nommer (types d'events.json, docs/format-events.md). */
export type MomentFacts = Pick<RaceMoment, 'kind'> & Partial<Pick<RaceMoment, 'counted' | 'my_reaction'>>;

const KIND_BY_EVENT: Record<string, MomentKind> = {
  start: 'start',
  close_finish: 'finish',
  overtake: 'overtake',
  overtaken: 'overtaken',
  incident: 'mistake',
  off_track: 'mistake',
  mistake: 'mistake',
  battle: 'battle',
};

/** Une voiture en perdition passée, avec ou sans réaction de ma part (`counted: false`). */
function passedInTrouble(moment: MomentFacts): boolean {
  return moment.kind === 'overtake' && moment.counted === false;
}

/**
 * J'ai réagi à l'incident de la voiture passée, sans la toucher : c'est une esquive, dite comme l'incident évité.
 * Une réaction qu'on n'a pas pu mesurer (`null`) se dit de la même façon (décision du 21/12, écart N°20) ;
 * sans réaction (`none`), c'est une voiture en difficulté, et avec un contact, une partie de mon incident.
 */
function avoided(moment: MomentFacts): boolean {
  return passedInTrouble(moment) && (moment.my_reaction === 'reaction' || moment.my_reaction == null);
}

/**
 * Catégorie d'un moment. Une esquive qui me fait gagner une place (l'incident évité, avec la voiture
 * passée pendant son incident) est un triangle vert, comme sur la carte de La semaine : la place est
 * gagnée par ma réaction. Sans place gagnée, l'incident évité reste un moment rare (`other`).
 */
export function momentKind(moment: MomentFacts & Partial<Pick<RaceMoment, 'position_before' | 'position_after'>>): MomentKind {
  if (avoided(moment)) return 'overtake';
  if (passedInTrouble(moment)) return 'passed';
  const { position_before: before, position_after: after } = moment;
  if (moment.kind === 'avoidance') return before != null && after != null && after < before ? 'overtake' : 'other';
  return KIND_BY_EVENT[moment.kind] ?? 'other';
}

/** Libellé de légende du losange : mes erreurs, sorties de piste et incidents (Une course, La semaine). */
export const MISTAKE_LEGEND_LABEL = 'erreur, sortie de piste, incident';

/** Libellé de légende du triangle gris : une place gagnée sur une voiture en perdition, sans réaction. */
export const PASSED_LEGEND_LABEL = 'place gagnée sur une voiture en difficulté';

/**
 * Les moments que la page montre seuls : une conséquence (`part_of` : une place perdue pendant mon
 * incident, une voiture passée pendant l'incident que j'évite) se montre dans sa cause, jamais seule.
 * La règle est celle d'events.json (`caused_by`) : la page ne juge rien.
 */
export function standaloneMoments<M extends Pick<RaceMoment, 'part_of'>>(moments: readonly M[]): M[] {
  return moments.filter((m) => m.part_of == null);
}

/** Places qu'un moment m'a coûtées, conséquences comprises (de la place avant à la place après). */
export function placesLost(moment: Pick<RaceMoment, 'position_before' | 'position_after'>): number {
  const { position_before: before, position_after: after } = moment;
  return before != null && after != null ? Math.max(0, after - before) : 0;
}

/**
 * Le moment a lieu pendant ce tour. Le tour est celui d'events.json, jugé à l'instant du moment : sa fenêtre
 * s'ouvre plusieurs secondes avant, parfois dans le tour précédent. Sans tour : son pic.
 */
export function happensInLap(lap: RaceLap, m: Pick<RaceMoment, 'lap' | 'peak_s' | 'start_s'>): boolean {
  if (m.lap != null) return m.lap === lap.n;
  const t = m.peak_s ?? m.start_s;
  return t != null && lap.start_s != null && lap.end_s != null && t >= lap.start_s && t < lap.end_s;
}

/**
 * Ma faute à nommer quand un tour en compte plusieurs : l'incident (contact, mur, perte de contrôle) avant la
 * sortie de piste ou l'erreur, puis celle qui coûte le plus de places, puis le plus de temps.
 */
export function mainMistake(lap: RaceLap, moments: readonly RaceMoment[]): RaceMoment | null {
  const weight = (m: RaceMoment) => [m.kind === 'incident' ? 1 : 0, placesLost(m), m.time_lost_s ?? 0];
  const heavier = (a: RaceMoment, b: RaceMoment) => {
    const other = weight(b);
    return weight(a).map((w, i) => w - (other[i] ?? 0)).find((d) => d !== 0) ?? 0;
  };
  return standaloneMoments(moments)
    .filter((m) => momentKind(m) === 'mistake' && happensInLap(lap, m))
    .reduce<RaceMoment | null>((worst, m) => (worst === null || heavier(m, worst) > 0 ? m : worst), null);
}

type LabelFacts = MomentFacts & Pick<RaceMoment, 'opponent' | 'position_before' | 'position_after' | 'tags'>;

/** Libellé court d'un moment, comme le dirait le pilote (« Je dépasse Søren Holm, P3 à P2 »). */
export function momentLabel(moment: LabelFacts): string {
  const who = moment.opponent ?? 'un pilote';
  const positions =
    moment.position_before != null && moment.position_after != null && moment.position_before !== moment.position_after
      ? `, ${formatPosition(moment.position_before)} à ${formatPosition(moment.position_after)}`
      : '';
  const tags = new Set(moment.tags);
  if (avoided(moment)) return `${moment.opponent ? `J’évite l’incident de ${moment.opponent}` : 'Incident évité'}${positions}`;
  if (passedInTrouble(moment)) return `Je passe ${who}, en difficulté${positions}`;
  switch (moment.kind) {
    case 'start':
      return moment.position_before != null ? `Départ en ${formatPosition(moment.position_before)}` : 'Départ';
    case 'close_finish':
      return moment.position_after != null ? `Arrivée en ${formatPosition(moment.position_after)}` : 'Arrivée';
    case 'overtake':
      return `Je dépasse ${who}${positions}`;
    case 'overtaken':
      return `${who} me dépasse${positions}`;
    case 'battle':
      return `Bataille avec ${who}`;
    case 'incident':
      // Vocabulaire validé le 20/12 : incident = ce qu'iRacing note (contact, mur, perte de contrôle).
      // Un contact qui abîme ma voiture reste « Contact avec X » ; ses dégâts sont notés dans events.json.
      if (tags.has('probable_contact')) return moment.opponent ? `Contact avec ${moment.opponent}` : 'Contact';
      if (tags.has('damage')) return 'Incident avec dégâts';
      return 'Incident';
    case 'off_track':
      return 'Sortie de piste';
    case 'mistake':
      return 'Erreur de pilotage';
    case 'avoidance':
      return `${moment.opponent ? `J’évite l’incident de ${moment.opponent}` : 'Incident évité'}${positions}`;
    case 'pit_exit':
      return 'Sortie des stands';
    default:
      return 'Moment';
  }
}

/** Tours couverts par un moment (« tour 4 », « tours 1 à 4 »), d'après mes tours. */
export function lapSpan(start: number | null, end: number | null, laps: readonly RaceLap[]): string {
  const lapAt = (t: number | null) => {
    if (t == null) return null;
    const lap = laps.find((l) => l.start_s != null && l.end_s != null && t >= l.start_s && t < l.end_s);
    if (lap) return lap.n;
    const first = laps[0];
    if (first?.start_s != null && t < first.start_s) return 1;
    return laps.at(-1)?.n ?? null;
  };
  const a = lapAt(start);
  const b = lapAt(end);
  if (a == null) return '';
  return b == null || b === a ? `tour ${a}` : `tours ${a} à ${b}`;
}

/** Indice de l'échantillon de la timeline le plus proche de l'instant t (secondes de session). */
export function timelineIndex(timeline: RaceTimeline, t: number): number | null {
  const n = timeline.position.length;
  if (n === 0 || timeline.start_s == null) return null;
  const i = Math.round((t - timeline.start_s) / timeline.step_s);
  return Math.min(n - 1, Math.max(0, i));
}

export interface RaceState {
  position: number | null;
  lap: number | null;
  ahead: number | null;
  gapAhead: number | null;
  behind: number | null;
  gapBehind: number | null;
}

/** Ma position, mon tour et mes écarts à l'instant t. */
export function raceStateAt(timeline: RaceTimeline, t: number): RaceState | null {
  const i = timelineIndex(timeline, t);
  if (i === null) return null;
  return {
    position: timeline.position[i] ?? null,
    lap: timeline.lap[i] ?? null,
    ahead: timeline.ahead[i] ?? null,
    gapAhead: timeline.gap_ahead_s[i] ?? null,
    behind: timeline.behind[i] ?? null,
    gapBehind: timeline.gap_behind_s[i] ?? null,
  };
}

/** Avancement d'une voiture sur le tour à l'instant t (0 à 1), interpolé entre deux échantillons. */
export function carProgressAt(timeline: RaceTimeline, car: string, t: number): number | null {
  const series = timeline.cars[car];
  if (!series || series.length === 0 || timeline.start_s == null) return null;
  const x = (t - timeline.start_s) / timeline.step_s;
  const i = Math.min(series.length - 1, Math.max(0, Math.floor(x)));
  const a = series[i];
  const b = series[Math.min(series.length - 1, i + 1)];
  if (a == null) return b ?? null;
  if (b == null) return a;
  let delta = b - a;
  if (delta < -0.5) delta += 1; // passage de la ligne
  if (delta > 0.5) delta -= 1;
  const f = Math.min(1, Math.max(0, x - i));
  return (((a + delta * f) % 1) + 1) % 1;
}

export interface MapPoint {
  x: number;
  y: number;
}

/** Place sur la carte d'un avancement sur le tour, interpolée entre les points du tracé. */
export function mapPointAt(points: readonly (readonly number[])[], progress: number): MapPoint | null {
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last) return null;
  const pct = (p: readonly number[] | undefined) => p?.[0] ?? 0;
  let a: readonly number[];
  let b: readonly number[];
  let pa: number;
  let pb: number;
  if (progress <= pct(first)) return { x: first[1] ?? 0, y: first[2] ?? 0 };
  if (progress >= pct(last)) {
    // Au-delà du dernier point, on rejoint le premier : le tracé est fermé.
    [a, b, pa, pb] = [last, first, pct(last), 1];
  } else {
    let lo = 0;
    let hi = points.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (pct(points[mid]) <= progress) lo = mid;
      else hi = mid;
    }
    a = points[lo] ?? first;
    b = points[hi] ?? last;
    [pa, pb] = [pct(a), pct(b)];
  }
  const f = pb > pa ? (progress - pa) / (pb - pa) : 0;
  const ax = a[1] ?? 0;
  const ay = a[2] ?? 0;
  return { x: ax + ((b[1] ?? 0) - ax) * f, y: ay + ((b[2] ?? 0) - ay) * f };
}

/**
 * Rangées des éléments d'une frise : chaque élément va dans la première rangée où il ne touche pas
 * le précédent (au moins `gap` d'écart). Rend l'indice de rangée de chaque élément, dans l'ordre reçu.
 */
export function assignLanes(spans: readonly { start: number; end: number }[], gap = 0): number[] {
  const order = spans.map((_, i) => i).sort((a, b) => (spans[a]?.start ?? 0) - (spans[b]?.start ?? 0));
  const laneEnds: number[] = [];
  const lanes = new Array<number>(spans.length).fill(0);
  for (const i of order) {
    const span = spans[i];
    if (!span) continue;
    let lane = laneEnds.findIndex((end) => span.start >= end + gap);
    if (lane === -1) {
      lane = laneEnds.length;
      laneEnds.push(span.end);
    } else {
      laneEnds[lane] = span.end;
    }
    lanes[i] = lane;
  }
  return lanes;
}

/**
 * Marques d'une frise : plusieurs moments du même genre à moins de `minGap` pixels (quatre pilotes
 * qui me dépassent pendant mon incident) forment une seule marque, avec leurs membres. `x` place un
 * instant en pixels ; les moments sont rendus dans l'ordre du temps.
 */
export function groupMarks<T extends { kind: string; at: number }>(items: readonly T[], x: (t: number) => number, minGap: number): (T & { members: T[] })[] {
  const marks: (T & { members: T[] })[] = [];
  for (const item of [...items].sort((a, b) => a.at - b.at)) {
    const last = marks.at(-1);
    if (last && last.kind === item.kind && x(item.at) - x(last.at) < minGap) last.members.push(item);
    else marks.push({ ...item, members: [item] });
  }
  return marks;
}

/**
 * Réunit les intervalles d'une même clé (les batailles contre un même pilote) qui se chevauchent ou
 * se suivent à moins de `gap` secondes, comme dans la maquette validée. Rend le premier de chaque
 * groupe avec le début et la fin du groupe, dans l'ordre du début.
 */
export function mergeSpans<T extends { start: number; end: number }>(
  items: readonly T[],
  key: (item: T) => string,
  gap = 10,
): { first: T; start: number; end: number }[] {
  const out: { first: T; start: number; end: number; key: string }[] = [];
  const open = new Map<string, { first: T; start: number; end: number; key: string }>();
  for (const item of [...items].sort((a, b) => a.start - b.start)) {
    const k = key(item);
    const current = open.get(k);
    if (current && item.start <= current.end + gap) {
      current.end = Math.max(current.end, item.end);
    } else {
      const group = { first: item, start: item.start, end: item.end, key: k };
      out.push(group);
      open.set(k, group);
    }
  }
  return out.map(({ first, start, end }) => ({ first, start, end }));
}

/**
 * Ma place à chaque instant sans les sautes d'une ou deux secondes (deux voitures côte à côte, le
 * passage de la ligne) : une nouvelle place ne compte que si elle tient au moins `minRun` mesures.
 */
export function steadyPositions(values: readonly (number | null)[], minRun = 3): (number | null)[] {
  const out = [...values];
  let current: number | null = null;
  for (let i = 0; i < values.length; i++) {
    const v = values[i] ?? null;
    if (v === null || current === null || v === current) {
      if (v !== null) current = v;
      out[i] = v;
      continue;
    }
    let run = 0;
    while (i + run < values.length && values[i + run] === v) run++;
    if (run >= minRun || i + run >= values.length) {
      current = v;
    } else {
      out[i] = current;
    }
  }
  return out;
}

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

/** Places gagnées ou perdues sur un tour : « +1 », « −2 » (vrai signe moins), rien si aucune. */
export function formatPlaces(places: number | null | undefined): string {
  if (places == null || places === 0) return '';
  return places > 0 ? `+${places}` : `\u2212${-places}`;
}

/**
 * Libellé d'une erreur avec ce qu'elle m'a coûté : « Sortie de piste, je perds 4 places » ; avec le temps
 * perdu quand on le donne : « Sortie de piste, +5,9 s, je perds 4 places ».
 */
export function mistakeLabel(
  moment: LabelFacts,
  placesLost: number,
  short = false,
  timeLost: number | null = null,
): string {
  const label = short ? momentLabel({ ...moment, opponent: null }) : momentLabel(moment);
  const parts = [label];
  if (timeLost != null && Number.isFinite(timeLost) && timeLost > 0) parts.push(formatGap(timeLost, 1));
  if (placesLost > 0) parts.push(`je perds ${placesLost} ${placesLost > 1 ? 'places' : 'place'}`);
  return parts.join(', ');
}

/**
 * Le fait marquant d'un tour pour la colonne Note. Une erreur d'abord (elle explique souvent le
 * reste), puis mes dépassements ou ceux que je subis : « Incident, je perds 4 places ». Une place
 * perdue pendant mon erreur en est la conséquence (`part_of`) : comptée dans l'erreur.
 * Sans moment : l'état du tour (arrêt au stand, meilleur tour, sortie de piste, départ).
 */
export function lapNote(lap: RaceLap, allMoments: readonly RaceMoment[]): string {
  const inLap = standaloneMoments(allMoments).filter((m) => happensInLap(lap, m));
  const of = (kind: MomentKind) => inLap.filter((m) => momentKind(m) === kind);
  const mistake = mainMistake(lap, allMoments);
  const gained = of('overtake');
  const lost = of('overtaken');
  // Une voiture en difficulté passée, un incident évité sans place gagnée : nommés, rares.
  const passed = [...of('passed'), ...inLap.filter((m) => momentKind(m) === 'other' && m.kind === 'avoidance')];
  // Un seul fait dans le tour : on nomme l'adversaire. Plusieurs : on compte, pour rester court.
  const several = [mistake ? 1 : 0, gained.length, lost.length, passed.length].filter((n) => n > 0).length > 1;
  const parts: string[] = [];
  // Au premier tour, la place change aussi au départ : le dire explique l'écart avec la colonne Places.
  if (lap.n === 1 && (mistake || gained.length > 0 || lost.length > 0 || passed.length > 0)) parts.push('Départ');
  if (mistake) parts.push(mistakeLabel(mistake, placesLost(mistake), several));
  const short = (m: RaceMoment) => momentLabel({ ...m, position_before: null, position_after: null });
  const pilots = (n: number) => (n > 1 ? `${n} pilotes` : '1 pilote');
  if (gained.length > 1 || (several && gained[0])) parts.push(`je dépasse ${pilots(gained.length)}`);
  else if (gained[0]) parts.push(short(gained[0]));
  const verb = lost.length > 1 ? 'me dépassent' : 'me dépasse';
  if (lost.length > 1 || (several && lost[0])) parts.push(gained.length > 0 ? `${lost.length} ${verb}` : `${pilots(lost.length)} ${verb}`);
  else if (lost[0]) parts.push(short(lost[0]));
  parts.push(...passed.map(short));
  if (parts.length > 0) {
    // Dans la phrase, « Je dépasse », « Contact »… perdent leur majuscule ; un nom de pilote la garde.
    const lower = (part: string) => (/^(Je|J’|Contact|Sortie|Incident|Erreur)/.test(part) ? part.charAt(0).toLowerCase() + part.slice(1) : part);
    const text = parts.map((part, i) => (i === 0 ? part : lower(part))).join(', ');
    return text.charAt(0).toUpperCase() + text.slice(1);
  }
  if (lap.pit) return 'Arrêt au stand';
  if (lap.best) return 'Meilleur tour';
  if (lap.off_track) return 'Sortie de piste';
  if (lap.n === 1) return 'Départ';
  return '';
}

/** Nom d'un groupe de marques du même genre réunies dans la frise (« 4 pilotes me dépassent »). */
export function groupLabel(kind: MomentKind, count: number): string {
  switch (kind) {
    case 'overtake':
      return `Je dépasse ${count} pilotes`;
    case 'overtaken':
      return `${count} pilotes me dépassent`;
    case 'mistake':
      return `${count} erreurs`;
    default:
      return `${count} moments`;
  }
}

/** Ce que dit la légende pour un moment rare, rangé à part (`other`) : type d'events.json. */
export function otherLabel(kind: string): string {
  if (kind === 'avoidance' || kind === 'overtake') return 'incident évité';
  if (kind === 'pit_exit') return 'sortie des stands';
  return 'autre moment';
}

/** « 1:05 », « 12:40 » : position dans une vidéo. */
export function formatClock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const m = Math.floor(total / 60);
  return `${m}:${String(total % 60).padStart(2, '0')}`;
}
