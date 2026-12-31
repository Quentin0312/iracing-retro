// Un tour vu de près : où passe la voiture, ce que son pilote fait des pédales, ses rapports. Tout se lit à un avancement sur
// le tour, en mètres depuis la ligne : le même endroit de la piste pour tous les pilotes, donc deux tours se comparent.
// Les places sont en mètres, x vers l'est et y vers le bas de l'écran (le nord est en haut).
import type { RaceViewDoc } from '@/formats/generated';
import type { Point } from './labelLayout';

export type Driving = NonNullable<RaceViewDoc['driving']>;
export type DrivenLap = Driving['laps'][number];
export type TrackEdges = NonNullable<Driving['edges']>;
export type TrackPicture = NonNullable<Driving['photo']>[number];
export type Phase = NonNullable<DrivenLap['phases'][number]['kind']>;
type Column = readonly (number | null)[] | null;

/** Un trajet autour du circuit : une place tous les `step` mètres d'avancement, `null` où elle n'est pas connue. */
export interface Path {
  points: readonly (Point | null)[];
  step: number;
  /** Longueur du tour, en avancement. */
  length: number;
  /** Le tour finit là où il a commencé. Sinon la voiture a passé la ligne une fois à gauche et une fois à droite : rien ne relie ses deux bouts. */
  closed: boolean;
}

export function lapPath(lap: Pick<DrivenLap, 'x_m' | 'y_m'>, driving: Pick<Driving, 'step_m' | 'length_m'>): Path {
  const { step_m: step, length_m: length } = driving;
  // Lu ailleurs, le tour peut avoir une valeur de plus, sur la ligne ou juste après : c'est déjà le tour suivant.
  const points = (lap.x_m ?? []).slice(0, Math.ceil(length / step)).map((x, i) => {
    const y = lap.y_m?.[i];
    return x == null || y == null ? null : { x, y: -y };
  });
  const [first, last] = [points[0], points.at(-1)];
  const closed = !first || !last || Math.hypot(first.x - last.x, first.y - last.y) < 1.5 * (length - (points.length - 1) * step) + 0.5;
  return { points, step, length, closed };
}

/** Ramène un avancement dans le tour : 10 m avant la ligne, c'est la fin du tour. */
export const onLap = (m: number, length: number) => ((m % length) + length) % length;

/** Entre quelles deux valeurs d'une colonne tombe un avancement ; après la dernière vient la première, le tour est une boucle. */
function between(m: number, step: number, count: number, length: number): { i: number; j: number; share: number } {
  const at = onLap(m, length);
  const i = Math.min(Math.floor(at / step), count - 1);
  const last = i === count - 1;
  return { i, j: last ? 0 : i + 1, share: (at - i * step) / (last ? length - i * step : step) };
}

const mix = (a: number, b: number, share: number) => a + (b - a) * share;

/** Où est la voiture à cet avancement ; `null` si on ne le sait pas. */
export function placeAt({ points, step, length, closed }: Path, m: number): Point | null {
  if (points.length === 0) return null;
  const { i, j, share } = between(m, step, points.length, length);
  const [a, b] = [points[i], points[closed || j > 0 ? j : i]];
  return a && b ? { x: mix(a.x, b.x, share), y: mix(a.y, b.y, share) } : null;
}

/** Une voie du tour (vitesse, pédale) à cet avancement. */
export function valueAt(column: Column, { step, length }: Pick<Path, 'step' | 'length'>, m: number): number | null {
  if (!column || column.length === 0) return null;
  const { i, j, share } = between(m, step, column.length, length);
  const [a, b] = [column[i], column[j]];
  return a == null || b == null ? null : mix(a, b, share);
}

/** Le temps mis entre deux avancements, la ligne de départ passée comprise ; `null` si on ne le sait pas. */
export function elapsed(lap: Pick<DrivenLap, 't_s' | 'time_s'>, { step, length }: Pick<Path, 'step' | 'length'>, from: number, to: number): number | null {
  const at = (m: number) => {
    const count = lap.t_s?.length ?? 0;
    const i = Math.min(Math.floor(onLap(m, length) / step), count - 1);
    const last = i === count - 1; // après elle vient la ligne : le temps du tour
    const [a, b] = [lap.t_s?.[i], last ? lap.time_s : lap.t_s?.[i + 1]];
    return a == null || b == null ? null : mix(a, b, (onLap(m, length) - i * step) / (last ? length - i * step : step)) + Math.floor(m / length) * lap.time_s;
  };
  const [start, end] = [at(from), at(to)];
  return start === null || end === null ? null : end - start;
}

type Timed = Pick<DrivenLap, 't_s' | 'time_s' | 'start_s'>;

/** Les passages connus d'un tour, du départ à l'arrivée : l'endroit, et le temps depuis la ligne. */
function passages(lap: Timed, { step, length }: Pick<Path, 'step' | 'length'>): { m: number; at: number }[] {
  const known = (lap.t_s ?? []).flatMap((at, i) => (at == null || i === 0 || i * step >= length ? [] : [{ m: i * step, at }]));
  return [{ m: 0, at: 0 }, ...known, { m: length, at: lap.time_s }];
}

/** Lit une droite brisée : la valeur de `to` là où `by` vaut `value`, sans sortir de ses deux bouts. */
function readAlong(points: readonly Record<'m' | 'at', number>[], by: 'm' | 'at', to: 'm' | 'at', value: number): number {
  const next = points.findIndex((point) => point[by] > value);
  const [a, b] = next === -1 ? [points.at(-1), undefined] : [points[Math.max(next - 1, 0)], next === 0 ? undefined : points[next]];
  if (!a) return 0;
  return b ? mix(a[to], b[to], (value - a[by]) / (b[by] - a[by])) : a[to];
}

/** Quand la voiture passe à cet endroit de son tour, en secondes de session ; estimé entre deux passages connus. */
export const whenAt = (lap: Timed, path: Pick<Path, 'step' | 'length'>, m: number): number => lap.start_s + readAlong(passages(lap, path), 'm', 'at', m);

/** Où est la voiture à cet instant de la session ; avant le tour, sur la ligne ; après, au bout. */
export const whereAt = (lap: Timed, path: Pick<Path, 'step' | 'length'>, t: number): number => readAlong(passages(lap, path), 'at', 'm', t - lap.start_s);

const LEAST_CLIP_M = 200;

/** Le bout de tour à regarder autour d'un endroit d'un virage. Un virage à cheval sur la ligne s'y coupe : un film ne montre qu'un tour. */
export function clipAround([from, to]: Span, m: number, length: number): Span {
  const lap = Math.floor((m - from) / length) * length; // le tronçon peut commencer avant la ligne
  const [start, end] = [Math.max(from + lap, 0), Math.min(to + lap, length)];
  return [Math.max(Math.min(start, end - LEAST_CLIP_M), 0), Math.min(Math.max(end, start + LEAST_CLIP_M), length)];
}

/** Mon écart de temps avec un autre tour sur un tronçon, donné de 0 à 1 : positif quand je suis plus lent ; `null` si l'un des deux temps manque. */
export function gapOver(mine: Pick<DrivenLap, 't_s' | 'time_s'>, other: Pick<DrivenLap, 't_s' | 'time_s'>, path: Pick<Path, 'step' | 'length'>, [from, to]: Span): number | null {
  const [me, them] = [mine, other].map((lap) => elapsed(lap, path, from * path.length, to * path.length));
  return me == null || them == null ? null : me - them;
}

/** Le tronçon qui contient cet avancement. */
export function spanAt<T extends { from_m: number; to_m: number }>(spans: readonly T[], m: number): T | undefined {
  return spans.find((span) => m >= span.from_m && m < span.to_m);
}

/** La direction de la marche, en vecteur unité ; `null` si on ne la sait pas. Jamais lue par-dessus la ligne : un tour finit à côté de son début. */
export function headingAt(path: Path, m: number): Point | null {
  const { step, length, points } = path;
  const line = Math.floor(m / length) * length;
  const [a, b] = [placeAt(path, Math.max(m - step, line)), placeAt(path, Math.min(m + step, line + (points.length - 1) * step))];
  if (!a || !b) return null;
  const moved = Math.hypot(b.x - a.x, b.y - a.y);
  return moved > 0 ? { x: (b.x - a.x) / moved, y: (b.y - a.y) / moved } : null;
}

/** Les avancements où s'arrêter pour dessiner de `from` à `to` : les deux bouts exacts, et chaque valeur entre eux. */
function stopsOf(from: number, to: number, step: number): number[] {
  const stops = [from];
  for (let k = Math.floor(from / step) + 1; k * step < to; k++) stops.push(k * step);
  return [...stops, to];
}

/** Un point d'un trait à dessiner : sa place, la direction de la marche, et la pédale enfoncée (de 0 à 1). */
export interface Node extends Point {
  heading: Point;
  pressure: number | null;
}

/** Un bout du tour à dessiner, coupé là où la place manque, et sur la ligne quand le tour ne s'y referme pas. */
export function nodesOf(path: Path, from: number, to: number, pressure: Column = null): Node[][] {
  const line = (Math.floor(from / path.length) + 1) * path.length;
  if (!path.closed && to >= line) {
    const last = line - path.length + (path.points.length - 1) * path.step;
    return [...(from < last ? nodesOf(path, from, last, pressure) : []), ...(to > line ? nodesOf(path, line, to, pressure) : [])];
  }
  const parts: Node[][] = [[]];
  for (const m of stopsOf(from, to, path.step)) {
    const [at, heading] = [placeAt(path, m), headingAt(path, m)];
    if (at && heading) parts.at(-1)?.push({ ...at, heading, pressure: valueAt(pressure, path, m) });
    else parts.push([]);
  }
  return parts.filter((part) => part.length > 1);
}

/** La pédale que montre une phase : le frein pendant un freinage, l'accélérateur le reste du temps. */
export const pedalOf = (lap: Pick<DrivenLap, 'brake' | 'throttle'>, kind: Phase | null): Column => (kind === 'braking' || kind === 'trail_braking' ? lap.brake : lap.throttle);

/** Les tronçons d'un tour entre deux avancements, coupés aux bords ; `from` peut tomber avant la ligne, `to` après. */
export function within<T extends { from_m: number; to_m: number }>(spans: readonly T[], from: number, to: number, length: number): T[] {
  return [-length, 0, length]
    .flatMap((lap) => spans.map((span) => ({ ...span, from_m: Math.max(span.from_m + lap, from), to_m: Math.min(span.to_m + lap, to) })))
    .filter((span) => span.to_m > span.from_m);
}

/** Les rapports engagés entre deux avancements ; tenu en passant la ligne, un rapport n'en fait qu'un. */
export function gearsWithin(lap: Pick<DrivenLap, 'gears'>, from: number, to: number, length: number): DrivenLap['gears'] {
  return within(lap.gears, from, to, length).reduce<DrivenLap['gears']>((held, next) => {
    const last = held.at(-1);
    return last?.gear === next.gear ? [...held.slice(0, -1), { ...last, to_m: next.to_m }] : [...held, next];
  }, []);
}

const SAME_SHIFT_M = 100; // d'un tour à l'autre, le même passage de rapport se fait à quelques dizaines de mètres près

/** Où le pilote engage chaque rapport. Le même juste avant la ligne, puis juste après au début du tour : un seul endroit de la piste, compté une fois. */
export function shifts({ gears }: Pick<DrivenLap, 'gears'>, length: number): DrivenLap['gears'] {
  const last = gears.at(-1);
  return gears.filter(({ gear, from_m }) => from_m > 0 && !(last && gear === last.gear && from_m < last.from_m && from_m + length - last.from_m < SAME_SHIFT_M));
}

/** Une phase du tour déroulé en ligne droite : la pédale tout du long. */
export interface Stretch {
  kind: Phase;
  from: number;
  pressures: readonly { m: number; pressure: number | null }[];
}

/** Ce que fait un pilote de ses pédales entre deux avancements ; rien là où on ne le sait pas. */
export function stretches(lap: Pick<DrivenLap, 'phases' | 'brake' | 'throttle'>, from: number, to: number, path: Pick<Path, 'step' | 'length'>): Stretch[] {
  return within(lap.phases, from, to, path.length).flatMap(({ kind, from_m, to_m }) =>
    kind === null ? [] : [{ kind, from: from_m, pressures: stopsOf(from_m, to_m, path.step).map((m) => ({ m, pressure: valueAt(pedalOf(lap, kind), path, m) })) }],
  );
}

/** Le point du tour le plus proche d'un endroit, et à combien de mètres. */
export function nearestOn(path: Path, to: Point): { m: number; away: number } | null {
  let best: { m: number; away: number } | null = null;
  path.points.forEach((a, i) => {
    const last = i === path.points.length - 1;
    if (last && !path.closed) return;
    const b = path.points[last ? 0 : i + 1];
    if (!a || !b) return;
    const [dx, dy] = [b.x - a.x, b.y - a.y];
    const share = Math.max(0, Math.min(1, ((to.x - a.x) * dx + (to.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
    const away = Math.hypot(a.x + dx * share - to.x, a.y + dy * share - to.y);
    if (!best || away < best.away) best = { m: i * path.step + share * (last ? path.length - i * path.step : path.step), away };
  });
  return best;
}

export interface CornerAt {
  id: string;
  /** Point le plus lent, en mètres depuis la ligne. */
  apex: number;
}

export type Span = readonly [from: number, to: number];

const BEFORE_M = 40; // la ligne droite avant le premier geste
const AFTER_M = 60; // et après le plein gaz retrouvé
const BLIND_BEFORE_M = 120; // sans freinage ni lever de pied
const FARTHEST_BEFORE_M = 350; // un geste plus loin que ça n'ouvre pas ce virage
const LEAST_AFTER_M = 90;
const MOST_AFTER_M = 260;
const FULL_THROTTLE = 0.95;

/**
 * Ce qu'il faut voir de chaque virage, en avancement : du geste qui l'ouvre (le frein, sinon le lever de pied) au plein gaz
 * retrouvé, sans aller jusqu'au geste qui ouvre le suivant. Le début peut tomber avant la ligne (négatif), la fin après.
 */
export function cornerSpans(lap: Pick<DrivenLap, 'phases' | 'throttle'>, corners: readonly CornerAt[], path: Pick<Path, 'step' | 'length'>): Map<string, Span> {
  const { length } = path;
  const turns = corners.map(({ id, apex }, i) => {
    const previous = corners[(i + corners.length - 1) % corners.length];
    const room = Math.min(FARTHEST_BEFORE_M, (previous && onLap(apex - previous.apex, length)) || length);
    const gestures = lap.phases.map(({ kind, from_m: from }) => ({ kind, back: onLap(apex - from, length) })).filter(({ back }) => back < room);
    const nearest = (kind: Phase) => gestures.filter((gesture) => gesture.kind === kind).sort((a, b) => a.back - b.back)[0]?.back;
    return { id, apex, opens: apex - (nearest('braking') ?? nearest('trail_braking') ?? nearest('off_throttle') ?? Math.min(BLIND_BEFORE_M, room)) };
  });
  return new Map(
    turns.map(({ id, apex, opens }, i) => {
      const next = turns[(i + 1) % turns.length];
      const until = apex + ((next && onLap(next.opens - apex, length)) || length);
      let end = apex + MOST_AFTER_M;
      for (let m = apex; m < apex + MOST_AFTER_M - AFTER_M; m += path.step) {
        if ([m, m + AFTER_M / 2].every((at) => (valueAt(lap.throttle, path, at) ?? 0) >= FULL_THROTTLE)) {
          end = m + AFTER_M;
          break;
        }
      }
      return [id, [opens - BEFORE_M, Math.min(Math.max(end, apex + LEAST_AFTER_M), Math.max(until, apex + BEFORE_M))] as const];
    }),
  );
}

/** Le virage à ouvrir quand on clique à cet avancement : celui qu'on y prend, sinon celui dont on est le plus près. */
export function cornerNear(spans: ReadonlyMap<string, Span>, corners: readonly CornerAt[], m: number, length: number): string | null {
  const away = ({ id, apex }: CornerAt) => {
    const [from, to] = spans.get(id) ?? [apex, apex];
    if (onLap(m - from, length) <= to - from) return Math.min(onLap(m - apex, length), onLap(apex - m, length)) / length;
    return 1 + Math.min(onLap(from - m, length), onLap(m - to, length)) / length;
  };
  return [...corners].sort((a, b) => away(a) - away(b))[0]?.id ?? null;
}
