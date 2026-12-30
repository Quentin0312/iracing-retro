// Ce qui se dessine sur la carte d'un tour, du fond vers le dessus : la route, la ligne de départ, la trajectoire, les noms
// des virages et les rapports, ce qu'on lit sous la souris.
import { memo, useMemo, type KeyboardEvent } from 'react';
import { mediaUrl } from '@/lib/api';
import { headingAt, nodesOf, pedalOf, placeAt, shifts, type CornerAt, type DrivenLap, type Path, type TrackEdges, type TrackPicture } from '@/lib/drivenLap';
import { formatGapNumber, gapTone } from '@/lib/format';
import { placeLabels, type Point } from '@/lib/labelLayout';
import { picturesOf, placeBubbles, ribbon, smoothLoop, toScreen, trace, type Box, type Size, type View } from '@/lib/mapView';
import styles from './DrivingMap.module.css';

export interface Layer {
  view: View;
  size: Size;
}

/** Une grandeur à l'écran, qui change quand on s'approche : tout le circuit (`far`), un virage (`near`). */
interface Sized {
  far: number;
  near: number;
}

const SCALES = { far: 1.4, near: 0.35 }; // mètres par pixel : où l'on est « de loin » et « de près »
const THIN: Sized = { far: 1.8, near: 2.4 }; // épaisseur du trait, pédale relâchée
const THICK: Sized = { far: 5.5, near: 8.5 }; // et pédale à fond
export const UNKNOWN_PRESSURE = 0.55; // la pression n'est pas connue : un trait toujours pareil
const HALO = 8; // l'autre tour, sous le mien : plus large
const RIM = 2; // un liseré sombre détache mon trait de la photo, et du tour qui passe dessous
const FADE_M = 0.7; // un bord qui n'est pas mesuré partout se fond dans le noir : rien ne dit qu'il est exactement là

/** La grandeur à cette échelle. */
export function atScale({ far, near }: Sized, { scale }: View): number {
  const share = (Math.log(SCALES.far) - Math.log(scale)) / (Math.log(SCALES.far) - Math.log(SCALES.near));
  return far + (near - far) * Math.max(0, Math.min(1, share));
}

/** La piste sous la trajectoire : avec ses lignes blanches quand on les connaît partout, sinon là où je roule d'habitude, sans bord net. */
export const Road = memo(function Road({ edges, view, size }: Layer & { edges: TrackEdges }) {
  const loops = [edges.left, [...edges.right].reverse()].map((edge) => smoothLoop(edge.map(([x, y]) => toScreen(view, size, { x, y: -y })))).join('');
  const measured = !edges.left_line.includes(false) && !edges.right_line.includes(false);
  return (
    <>
      <path className={styles.road} style={measured ? undefined : { filter: `blur(${(FADE_M / view.scale).toFixed(2)}px)` }} d={loops} />
      {measured && <path className={styles.roadLine} d={loops} />}
    </>
  );
});

/** Le circuit vu d'au-dessus. Les images à charger sont celles de la vue où l'on va (`aim`), pas de chaque pas du trajet. */
export const Photo = memo(function Photo({ pictures, aim, view, size }: Layer & { pictures: readonly TrackPicture[]; aim: View }) {
  const shown = useMemo(() => picturesOf(pictures, aim, size, window.devicePixelRatio), [pictures, aim, size]);
  return (
    <g className={styles.photo}>
      {shown.map((one) => (
        <image key={one.path} href={mediaUrl(one.path)} {...toScreen(view, size, { x: one.left_m, y: -one.top_m })} width={one.width_m / view.scale} height={one.height_m / view.scale} preserveAspectRatio="none" />
      ))}
    </g>
  );
});

export interface LapLayer extends Layer {
  lap: DrivenLap;
  path: Path;
}

/** Une trajectoire, un morceau par phase. `halo` : l'autre tour, plus large et à demi transparent, sous le mien. */
export const LapLine = memo(function LapLine({ lap, path, view, size, halo = false }: LapLayer & { halo?: boolean }) {
  const pieces = useMemo(() => lap.phases.flatMap(({ kind, from_m, to_m }) => nodesOf(path, from_m, to_m, pedalOf(lap, kind)).map((nodes) => ({ kind, nodes }))), [lap, path]);
  const [thin, thick] = [atScale(THIN, view), atScale(THICK, view)];
  const width = (pressure: number | null) => (halo ? thick + HALO : thin + (thick - thin) * (pressure ?? UNKNOWN_PRESSURE));
  return (
    <g className={halo ? styles.other : undefined}>
      {!halo && <path className={styles.rim} d={pieces.map(({ nodes }) => ribbon(nodes, (p) => toScreen(view, size, p), (pressure) => width(pressure) + 2 * RIM)).join('')} />}
      {pieces.map(({ kind, nodes }, i) => (
        <path key={i} className={styles.phase} data-kind={kind} d={ribbon(nodes, (p) => toScreen(view, size, p), width)} />
      ))}
    </g>
  );
});

const START = { half: 9, halfM: 7, arrow: 16, head: 4.5 }; // en pixels ; la ligne va au moins d'un bord à l'autre de la piste

/** La ligne de départ, en travers de la piste, et le sens de la course au bout. `null` si sa place n'est pas connue. */
export function startMark(path: Path, view: View, size: Size): { line: string; box: Box } | null {
  const [at, heading, middle] = [placeAt(path, 0), headingAt(path, 0), middleOf(path)];
  if (!at || !heading) return null;
  const { x, y } = toScreen(view, size, at);
  const half = Math.max(START.half, START.halfM / view.scale);
  const side = heading.y * (at.x - middle.x) - heading.x * (at.y - middle.y) >= 0 ? 1 : -1; // vers l'extérieur du circuit
  const on = (along: number, across: number) => `${(x + heading.x * along + heading.y * side * across).toFixed(1)} ${(y + heading.y * along - heading.x * side * across).toFixed(1)}`;
  const { arrow, head } = START;
  return {
    line: `M${on(0, -half)}L${on(0, half)}L${on(arrow, half)}M${on(arrow - head, half - head)}L${on(arrow, half)}L${on(arrow - head, half + head)}`,
    box: { x: x + heading.x * (arrow / 2) + heading.y * side * half, y: y + heading.y * (arrow / 2) - heading.x * side * half, halfWidth: arrow / 2, halfHeight: arrow / 2 },
  };
}

function middleOf({ points }: Path): Point {
  const known = points.filter((p): p is Point => p !== null);
  return { x: known.reduce((sum, p) => sum + p.x, 0) / known.length, y: known.reduce((sum, p) => sum + p.y, 0) / known.length };
}

export const StartMark = memo(function StartMark({ path, view, size }: Layer & { path: Path }) {
  const mark = startMark(path, view, size);
  return mark && <path className={styles.start} d={mark.line} />;
});

/** Un rapport dans sa bulle. */
export function GearBubble({ gear, x, y, radius }: { gear: number | undefined; x: number; y: number; radius: number }) {
  return (
    <>
      <circle className={styles.bubble} cx={x} cy={y} r={radius} />
      <text className={styles.gear} x={x} y={y}>
        {gear}
      </text>
    </>
  );
}

export const BUBBLE_RADIUS = 9;
const BUBBLE_CLEAR = 6; // entre une bulle et la trajectoire
const NAME = { charWidth: 6.7, height: 18, room: 8, gapRoom: 6, gapWidth: 42 }; // `gapWidth` : un écart écrit, « +0,47 »
const TURN_M = 60; // avant et après le point le plus lent : de quel côté tourne le virage
const LOWEST_M = { before: 120, after: 60 }; // où chercher le rapport le plus court d'un virage
const FEW_SCALE = 3; // mètres par pixel : de plus loin (un téléphone), seul le rapport le plus court de chaque virage tient

export interface Turn extends CornerAt {
  name: string;
}

/** Mon écart dans chaque virage, par identifiant ; `null` : aucun tour à comparer. */
type Gaps = ReadonlyMap<string, number> | null;

/** Les noms des virages et mes rapports, posés une fois la carte immobile. Un clic sur un nom ouvre le virage. `gaps`, face à un autre tour : mon écart dans chaque virage, à la place des rapports. */
export const Marks = memo(function Marks({ lap, path, view, size, turns, chosen, onOpen, gaps }: LapLayer & { turns: readonly Turn[]; chosen: string | null; onOpen: (id: string) => void; gaps: Gaps }) {
  const { names, bubbles } = useMemo(() => layOut({ lap, path, view, size, turns, chosen, gaps }), [lap, path, view, size, turns, chosen, gaps]);
  const onKeyDown = (event: KeyboardEvent, id: string) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    event.stopPropagation();
    onOpen(id);
  };
  return (
    <g className={styles.marks}>
      {/* Les traits des noms, puis les noms : là où il n'y a pas la place de les séparer, un trait passe derrière le nom, qui se lit. */}
      {names.map(({ id, leader }) => leader && <line key={id} className={styles.leader} {...leader} />)}
      {bubbles.map(({ id, gear, x, y, leader }) => (
        <g key={id}>
          <line className={styles.gearLeader} {...leader} />
          <GearBubble gear={gear} x={x} y={y} radius={BUBBLE_RADIUS} />
        </g>
      ))}
      {names.map(({ id, name, gap, x, y, width, height }) => (
        <g
          key={id}
          className={styles.name}
          role="button"
          tabIndex={0}
          onClick={(event) => {
            event.stopPropagation();
            onOpen(id);
          }}
          onKeyDown={(event) => onKeyDown(event, id)}
        >
          <rect className={styles.nameHit} x={x - width / 2} y={y - height / 2} width={width} height={height} />
          <text x={x} y={y}>
            {name}
            {gap !== undefined && (
              <tspan className={styles.nameGap} data-tone={gapTone(gap)} dx={NAME.gapRoom}>
                {formatGapNumber(gap, 2)}
              </tspan>
            )}
          </text>
        </g>
      ))}
    </g>
  );
});

function layOut({ lap, path, view, size, turns, chosen, gaps }: LapLayer & { turns: readonly Turn[]; chosen: string | null; gaps: Gaps }) {
  const shown = (p: Point, margin: number) => p.x > margin && p.x < size.width - margin && p.y > margin && p.y < size.height - margin;
  const line = nodesOf(path, 0, path.length)
    .flat()
    .map((p) => toScreen(view, size, p))
    .filter((p) => shown(p, -60));
  const nameOf = new Map(turns.map(({ id, name }) => [id, name]));
  const names = placeLabels({
    track: line,
    trackHalfWidth: 5,
    obstacles: [],
    bounds: { minX: 2, minY: 2, maxX: size.width - 2, maxY: size.height - 2 },
    labels: turns.flatMap(({ id, name, apex }) => {
      const at = placeAt(path, apex);
      const anchor = at && toScreen(view, size, at);
      if (!anchor || id === chosen || !shown(anchor, 20)) return [];
      return [{ id, anchor, outside: outsideOf(path, apex), width: name.length * NAME.charWidth + NAME.room + (gaps?.has(id) ? NAME.gapRoom + NAME.gapWidth : 0), height: NAME.height }];
    }),
  }).map((label) => ({ ...label, name: nameOf.get(label.id), gap: gaps?.get(label.id) }));
  const start = startMark(path, view, size);
  const boxes = [...names.map(({ x, y, width, height }): Box => ({ x, y, halfWidth: width / 2, halfHeight: height / 2 })), ...(start ? [start.box] : [])];
  const gearsShown = gaps ? [] : gearMarks(lap, turns, path.length).filter(({ lowest }) => lowest || view.scale < FEW_SCALE);
  const marks = gearsShown.flatMap(({ gear, from_m, lowest }) => {
    const [at, heading] = [placeAt(path, from_m), headingAt(path, from_m)];
    const p = at && toScreen(view, size, at);
    return p && heading && shown(p, 0) ? [{ id: String(from_m), gear, at: p, heading, close: !lowest }] : [];
  });
  const gears = new Map(marks.map(({ id, gear }) => [id, gear]));
  return { names, bubbles: placeBubbles(marks, { line, boxes, links: names.flatMap(({ leader }) => leader ?? []), size, radius: BUBBLE_RADIUS, clear: BUBBLE_CLEAR }).map((bubble) => ({ ...bubble, gear: gears.get(bubble.id) })) };
}

/** Le côté extérieur d'un virage, en vecteur unité ; `null` quand la piste y est droite. */
function outsideOf(path: Path, apex: number): Point | null {
  const [before, at, after] = [placeAt(path, apex - TURN_M), placeAt(path, apex), placeAt(path, apex + TURN_M)];
  if (!before || !at || !after) return null;
  const [x, y] = [at.x - (before.x + after.x) / 2, at.y - (before.y + after.y) / 2];
  const away = Math.hypot(x, y);
  return away > 3 ? { x: x / away, y: y / away } : null;
}

/** Le rapport le plus court de chaque virage, et où il est engagé, au plus tôt à l'approche du virage. */
export function lowestGears({ gears }: Pick<DrivenLap, 'gears'>, turns: readonly CornerAt[]): { gear: number; from_m: number; at: number }[] {
  return turns.flatMap(({ apex }) => {
    const [lowest] = gears.filter(({ from_m, to_m }) => to_m > apex - LOWEST_M.before && from_m < apex + LOWEST_M.after).sort((a, b) => a.gear - b.gear);
    return lowest ? [{ gear: lowest.gear, from_m: lowest.from_m, at: Math.max(lowest.from_m, apex - LOWEST_M.before) }] : [];
  });
}

/** Où j'engage chaque rapport. Le plus court de chaque virage d'abord : s'il manque de la place, c'est lui qu'on veut lire. */
function gearMarks(lap: DrivenLap, turns: readonly Turn[], length: number) {
  const lowest = new Set(lowestGears(lap, turns).map(({ from_m }) => from_m));
  return shifts(lap, length)
    .map((gear) => ({ ...gear, lowest: lowest.has(gear.from_m) }))
    .sort((a, b) => Number(b.lowest) - Number(a.lowest) || a.from_m - b.from_m);
}

/** L'étendue des techniques en cours là où on lit. */
export function Highlight({ lap, path, at, view, size }: LapLayer & { at: number }) {
  const width = atScale(THICK, view) + HALO;
  return lap.techniques
    .filter(({ from_m, to_m }) => at >= from_m && at < to_m)
    .flatMap(({ kind, from_m, to_m }) => nodesOf(path, from_m, to_m).map((nodes, i) => <path key={`${kind}-${from_m}-${i}`} className={styles.highlight} strokeWidth={width} d={trace(nodes.map((p) => toScreen(view, size, p)))} />));
}

/** La voiture, là où on lit. `play` : un clic y lance la vidéo. */
export function Dot({ path, at, view, size, other = false, play = false }: Layer & { path: Path; at: number; other?: boolean; play?: boolean }) {
  const place = placeAt(path, at);
  if (!place) return null;
  const { x, y } = toScreen(view, size, place);
  return (
    <>
      <circle className={styles.dot} data-other={other} cx={x} cy={y} r={play ? 11 : 6} />
      {play && <path className={styles.play} d={`M${x - 3} ${y - 5}l8.5 5l-8.5 5z`} />}
    </>
  );
}
