// Ma trajectoire sur un tour : la ligne prend la couleur de ce que je fais des pédales et l'épaisseur de ma pression, une bulle
// dit le rapport engagé, le détail vient au survol. Un clic sur un virage s'en approche.
import { memo, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { cornerHeading } from '@/lib/corners';
import {
  cornerNear,
  cornerSpans,
  fromScreen,
  headingAt,
  lapPath,
  nearestOn,
  nodesOf,
  onLap,
  placeAt,
  placeBubbles,
  placeTip,
  ribbon,
  smoothTrace,
  spanAt,
  toScreen,
  trace,
  valueAt,
  viewBetween,
  viewOf,
  type Box,
  type CornerAt,
  type DrivenLap,
  type Driving,
  type Phase,
  type Size,
  type TrackEdges,
  type View,
} from '@/lib/drivenLap';
import { formatLapTime, formatNumber } from '@/lib/format';
import { placeLabels, type Point } from '@/lib/labelLayout';
import { useElementWidth } from '@/lib/useElementWidth';
import { Icon } from './Icon';
import { Legend, type LegendItem } from './Legend';
import styles from './DrivingMap.module.css';

const LEGEND: readonly LegendItem[] = [
  { label: 'accélérateur', marker: 'stroke', tone: 'throttle' },
  { label: 'pied levé', marker: 'stroke', tone: 'lifted' },
  { label: 'frein', marker: 'stroke', tone: 'brake' },
  { label: 'trail braking', marker: 'stroke', tone: 'trail' },
  { label: 'rapport', marker: 'gear', tone: 'neutral' },
];

const HEIGHT = { share: 0.54, least: 320, most: 640 }; // de la carte, en part de sa largeur, puis en pixels
const LAP_MARGIN = 44; // autour du tour entier : la place des noms et des bulles
const CORNER_MARGIN = 56;
const CLOSEST = 0.12; // mètres par pixel : plus près, la trajectoire n'apprend plus rien
const THIN = { far: 1.8, near: 2.4 }; // épaisseur du trait pied levé, en pixels, de loin et de près
const THICK = { far: 5.5, near: 8.5 }; // et pédale à fond
const FLAT = 0.55; // la pression n'est pas connue : un trait toujours pareil
const SCALES = { far: 1.4, near: 0.35 }; // mètres par pixel : où l'on est « de loin » et « de près »
const BUBBLE_RADIUS = 9;
const REACH_PX = { far: 26, near: 90 }; // jusqu'où la souris accroche la trajectoire
const GLIDE_MS = 420;
const KEY_STEP_PX = 6;

export interface DrivingMapProps {
  driving: Driving;
  lap: DrivenLap;
  /** Les virages du circuit : leur nom, et l'avancement de leur point le plus lent, de 0 à 1. */
  corners: readonly { id: string; name?: string | null; progress: number }[];
  /** Description pour les lecteurs d'écran. */
  label: string;
}

export function DrivingMap({ driving, lap, corners, label }: DrivingMapProps) {
  const [box, width] = useElementWidth<HTMLDivElement>();
  const size = useMemo<Size>(() => ({ width, height: Math.round(Math.min(Math.max(width * HEIGHT.share, HEIGHT.least), HEIGHT.most)) }), [width]);
  const [corner, setCorner] = useState<string | null>(null);
  const [at, setAt] = useState<number | null>(null);

  const path = useMemo(() => lapPath(lap, driving), [lap, driving]);
  const turns = useMemo<(CornerAt & { name: string })[]>(
    () => corners.map(({ id, name, progress }) => ({ id, name: cornerHeading(id, name), apex: progress * driving.length_m })).sort((a, b) => a.apex - b.apex),
    [corners, driving.length_m],
  );
  const spans = useMemo(() => cornerSpans(lap, turns, path), [lap, turns, path]);

  const target = useMemo<View>(() => {
    const span = corner === null ? undefined : spans.get(corner);
    if (!span) return viewOf(path.points.filter((p): p is Point => p !== null), size, LAP_MARGIN);
    return viewOf(nodesOf(path, ...span).flat(), size, CORNER_MARGIN, CLOSEST);
  }, [corner, spans, path, size]);
  const view = useGlide(target, size.width);
  const still = view === target;
  const near = closeness(view);

  const open = (id: string | null) => {
    setCorner(id);
    setAt(null);
  };
  const step = (by: number) => {
    const from = turns.findIndex(({ id }) => id === corner);
    open(turns[(from + by + turns.length) % turns.length]?.id ?? null);
  };
  /** L'avancement sous la souris, si elle est assez près de la trajectoire. */
  const under = (event: PointerEvent | React.MouseEvent): number | null => {
    const frame = event.currentTarget.getBoundingClientRect();
    const found = nearestOn(path, fromScreen(view, size, { x: event.clientX - frame.left, y: event.clientY - frame.top }));
    return found && found.away / view.scale <= between(REACH_PX, near) ? found.m : null;
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape' && corner !== null) open(null);
    else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      const start = corner === null ? 0 : (spans.get(corner)?.[0] ?? 0);
      setAt((m) => onLap((m ?? start) + (event.key === 'ArrowRight' ? 1 : -1) * KEY_STEP_PX * view.scale, driving.length_m));
    } else return;
    event.preventDefault();
  };
  const chosen = turns.find(({ id }) => id === corner);

  return (
    <div className={styles.root}>
      <div className={styles.bar}>
        <Legend items={LEGEND} label="Légende de la trajectoire" />
        {!chosen && <span className={styles.time}>{formatLapTime(lap.time_s)}</span>}
        {chosen && (
          <div className={styles.steps} role="group" aria-label="Virage montré">
            <button type="button" aria-label="Virage précédent" onClick={() => step(-1)}>
              <Icon name="arrow-left" size={16} />
            </button>
            <strong>{chosen.name}</strong>
            <button type="button" aria-label="Virage suivant" onClick={() => step(1)}>
              <Icon name="arrow-right" size={16} />
            </button>
            <button type="button" aria-label="Tout le tour" title="Tout le tour" onClick={() => open(null)}>
              <Icon name="close" size={16} />
            </button>
          </div>
        )}
      </div>
      <div ref={box} className={styles.box} style={{ height: size.height }}>
        {width > 0 && (
          <svg
            className={styles.map}
            data-near={corner !== null}
            width={size.width}
            height={size.height}
            role="group"
            aria-label={label}
            tabIndex={0}
            onKeyDown={onKeyDown}
            onPointerMove={(event) => setAt(under(event))}
            onPointerLeave={() => setAt(null)}
            onClick={(event) => {
              const m = corner === null ? under(event) : null;
              if (m !== null) open(cornerNear(spans, turns, m, driving.length_m));
            }}
          >
            {driving.edges && <Road edges={driving.edges} view={view} size={size} />}
            <StartLine path={path} view={view} size={size} />
            {at !== null && <Highlight lap={lap} path={path} at={at} view={view} size={size} />}
            <LapLine lap={lap} path={path} view={view} size={size} />
            {still && <Marks lap={lap} path={path} turns={turns} chosen={corner} view={view} size={size} onOpen={open} />}
            {at !== null && <Dot path={path} at={at} view={view} size={size} />}
          </svg>
        )}
        {at !== null && <Tip lap={lap} path={path} at={at} view={view} size={size} />}
      </div>
    </div>
  );
}

/** 0 quand tout le circuit est à l'écran, 1 de près. */
function closeness({ scale }: View): number {
  const share = (Math.log(SCALES.far) - Math.log(scale)) / (Math.log(SCALES.far) - Math.log(SCALES.near));
  return Math.max(0, Math.min(1, share));
}

const between = ({ far, near }: { far: number; near: number }, share: number) => far + (near - far) * share;

/** La vue glisse jusqu'à `target` ; quand la carte change de taille, elle y est tout de suite. */
function useGlide(target: View, width: number): View {
  const [shown, setShown] = useState({ view: target, width });
  const current = useRef(shown.view);
  const jump = shown.width !== width;
  useEffect(() => {
    if (jump || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      current.current = target;
      setShown({ view: target, width });
      return;
    }
    if (current.current === target) return;
    const [from, start] = [current.current, performance.now()];
    let frame = requestAnimationFrame(function glide(now) {
      const share = Math.min(1, (now - start) / GLIDE_MS);
      current.current = share < 1 ? viewBetween(from, target, share * share * (3 - 2 * share)) : target;
      setShown({ view: current.current, width });
      if (share < 1) frame = requestAnimationFrame(glide);
    });
    return () => cancelAnimationFrame(frame);
  }, [target, width, jump]);
  return jump ? target : shown.view;
}

interface Layer {
  view: View;
  size: Size;
}

const FADE_M = 0.7; // un bord qui n'est pas partout mesuré se fond dans le noir : rien ne dit qu'il est exactement là

/** La piste sous la trajectoire : avec ses lignes blanches quand on les connaît partout, sinon là où je roule d'habitude, sans bord net. */
const Road = memo(function Road({ edges, view, size }: Layer & { edges: TrackEdges }) {
  const [left, right] = [edges.left, edges.right].map((edge) => edge.map(([x, y]) => toScreen(view, size, { x, y: -y }))) as [Point[], Point[]];
  const exact = !edges.left_line.includes(false) && !edges.right_line.includes(false);
  const borders = [smoothTrace(left, true), smoothTrace([...right].reverse(), true)];
  return (
    <>
      <path className={styles.road} style={exact ? undefined : { filter: `blur(${(FADE_M / view.scale).toFixed(2)}px)` }} d={borders.join('')} />
      {exact && <path className={styles.roadLine} d={borders.join('')} />}
    </>
  );
});

interface LapLayer extends Layer {
  lap: DrivenLap;
  path: ReturnType<typeof lapPath>;
}

/** La trajectoire, un morceau par phase. */
const LapLine = memo(function LapLine({ lap, path, view, size }: LapLayer) {
  const pieces = useMemo(
    () => lap.phases.flatMap(({ kind, from_m: from, to_m: to }) => nodesOf(path, from, to, kind === 'braking' || kind === 'trail_braking' ? lap.brake : lap.throttle).map((nodes) => ({ kind, from, nodes }))),
    [lap, path],
  );
  const near = closeness(view);
  const [thin, thick] = [between(THIN, near), between(THICK, near)];
  const width = (pressure: number | null) => thin + (thick - thin) * (pressure ?? FLAT);
  return pieces.map(({ kind, from, nodes }, i) => <path key={`${from}-${i}`} className={styles.phase} data-kind={kind} d={ribbon(nodes, (p) => toScreen(view, size, p), width)} />);
});

/** La ligne de départ, en travers de la piste, et le sens de la course. */
const StartLine = memo(function StartLine({ path, view, size }: Omit<LapLayer, 'lap'>) {
  const [at, heading] = [placeAt(path, 0), headingAt(path, 0)];
  if (!at || !heading) return null;
  const { x, y } = toScreen(view, size, at);
  const half = Math.max(9, 7 / view.scale);
  return <line className={styles.start} x1={x + heading.y * half} y1={y - heading.x * half} x2={x - heading.y * half} y2={y + heading.x * half} />;
});

const NAME_CHAR = 6.7; // largeur d'un caractère d'un nom de virage
const NAME_HEIGHT = 18;

/** Les noms des virages et les bulles de rapport, une fois la carte immobile. */
const Marks = memo(function Marks({ lap, path, turns, chosen, view, size, onOpen }: LapLayer & { turns: readonly (CornerAt & { name: string })[]; chosen: string | null; onOpen: (id: string) => void }) {
  const { names, bubbles } = useMemo(() => {
    const line = nodesOf(path, 0, path.length).flat().map((p) => toScreen(view, size, p));
    const inside = (p: Point, margin: number) => p.x > margin && p.x < size.width - margin && p.y > margin && p.y < size.height - margin;
    const visible = line.filter((p) => inside(p, -60));
    const names = placeLabels({
      track: visible,
      trackHalfWidth: 5,
      obstacles: [],
      bounds: { minX: 2, minY: 2, maxX: size.width - 2, maxY: size.height - 2 },
      labels: turns.flatMap(({ id, name, apex }) => {
        const at = placeAt(path, apex);
        const anchor = at && toScreen(view, size, at);
        if (!anchor || id === chosen || !inside(anchor, 20)) return [];
        const [before, after] = [placeAt(path, apex - 60), placeAt(path, apex + 60)];
        const inward = before && after ? { x: (before.x + after.x) / 2 - at.x, y: (before.y + after.y) / 2 - at.y } : { x: 0, y: 0 };
        const turn = Math.hypot(inward.x, inward.y);
        return [{ id, anchor, outside: turn > 3 ? { x: -inward.x / turn, y: -inward.y / turn } : null, width: name.length * NAME_CHAR + 8, height: NAME_HEIGHT }];
      }),
    });
    const boxes: Box[] = names.map((name) => ({ x: name.x, y: name.y, halfWidth: name.width / 2, halfHeight: name.height / 2 }));
    // Le rapport le plus court de chaque virage d'abord : s'il manque de la place, c'est lui qu'on veut lire.
    const lowest = new Set(turns.map(({ apex }) => lap.gears.filter(({ from_m, to_m }) => to_m > apex - 120 && from_m < apex + 60).sort((a, b) => a.gear - b.gear)[0]?.from_m));
    const marks = lap.gears
      .filter(({ from_m }) => from_m > 0)
      .sort((a, b) => Number(lowest.has(b.from_m)) - Number(lowest.has(a.from_m)) || a.from_m - b.from_m)
      .flatMap(({ gear, from_m }) => {
        const [at, heading] = [placeAt(path, from_m), headingAt(path, from_m)];
        const p = at && toScreen(view, size, at);
        return p && heading && inside(p, 0) ? [{ id: String(from_m), gear, at: p, heading }] : [];
      });
    const gears = new Map(marks.map(({ id, gear }) => [id, gear]));
    const bubbles = placeBubbles(marks, { line: visible, boxes, size, radius: BUBBLE_RADIUS, clear: 6 }).map((bubble) => ({ ...bubble, gear: gears.get(bubble.id) }));
    return { names, bubbles };
  }, [lap, path, turns, chosen, view, size]);
  const nameOf = new Map(turns.map(({ id, name }) => [id, name]));
  return (
    <g className={styles.marks}>
      {bubbles.map(({ id, gear, x, y, leader }) => (
        <g key={id}>
          <line className={styles.gearLeader} {...leader} />
          <circle className={styles.bubble} cx={x} cy={y} r={BUBBLE_RADIUS} />
          <text className={styles.gear} x={x} y={y}>
            {gear}
          </text>
        </g>
      ))}
      {names.map(({ id, x, y, width, height, leader }) => (
        <g
          key={id}
          className={styles.name}
          role="button"
          tabIndex={0}
          onClick={(event) => {
            event.stopPropagation();
            onOpen(id);
          }}
          onKeyDown={(event) => {
            if (event.key !== 'Enter' && event.key !== ' ') return;
            event.preventDefault();
            event.stopPropagation();
            onOpen(id);
          }}
        >
          {leader && <line className={styles.leader} {...leader} />}
          <rect className={styles.nameHit} x={x - width / 2} y={y - height / 2} width={width} height={height} />
          <text x={x} y={y}>
            {nameOf.get(id)}
          </text>
        </g>
      ))}
    </g>
  );
});

interface Reading extends LapLayer {
  at: number;
}

/** L'étendue des techniques en cours là où on lit. */
function Highlight({ lap, path, at, view, size }: Reading) {
  const width = between(THICK, closeness(view)) + 8;
  return lap.techniques
    .filter(({ from_m: from, to_m: to }) => at >= from && at < to)
    .flatMap(({ kind, from_m: from, to_m: to }) => nodesOf(path, from, to).map((nodes, i) => <path key={`${kind}-${from}-${i}`} className={styles.highlight} strokeWidth={width} d={trace(nodes.map((p) => toScreen(view, size, p)))} />));
}

function Dot({ path, at, view, size }: Omit<Reading, 'lap'>) {
  const place = placeAt(path, at);
  if (!place) return null;
  const { x, y } = toScreen(view, size, place);
  return <circle className={styles.dot} cx={x} cy={y} r={6} />;
}

const TIP = { width: 176, line: 22 }; // place que prend l'aide, à peu près : sa largeur, et la hauteur d'une ligne

/** Ce que je fais à cet endroit : la technique, la vitesse, le rapport et mes deux pédales. */
function Tip({ lap, path, at, view, size }: Reading) {
  const line = useMemo(() => nodesOf(path, 0, path.length).flat().map((p) => toScreen(view, size, p)), [path, view, size]);
  const place = placeAt(path, at);
  if (!place) return null;
  const { x, y } = toScreen(view, size, place);
  const speed = valueAt(lap.speed_kmh, path, at);
  const gear = spanAt(lap.gears, at)?.gear;
  const pedals = [
    { kind: 'braking' as const, name: 'Frein', value: valueAt(lap.brake, path, at) },
    { kind: 'throttle' as const, name: 'Accélérateur', value: valueAt(lap.throttle, path, at) },
  ];
  const techniques = lap.techniques.filter(({ from_m: from, to_m: to }) => at >= from && at < to);
  const { right, below } = placeTip({ x, y }, line, size, { width: TIP.width, height: (techniques.length + 2) * TIP.line });
  return (
    <div className={styles.tip} style={{ ...(right ? { left: x + 16 } : { right: size.width - x + 16 }), ...(below ? { top: y + 16 } : { bottom: size.height - y + 16 }) }}>
      {techniques.map(({ kind, name, from_m }) => (
        <strong key={`${kind}-${from_m}`} data-kind={phaseOf(kind)}>
          {name}
        </strong>
      ))}
      <div className={styles.values}>
        {speed !== null && (
          <span>
            {formatNumber(speed)} <small>km/h</small>
          </span>
        )}
        {gear !== undefined && <span className={styles.tipGear}>{gear}</span>}
        {pedals.map(({ kind, name, value }) => value !== null && <span key={kind} className={styles.pedal} data-kind={kind} role="img" aria-label={`${name} : ${formatNumber(value * 100)} %`} style={{ '--pressed': value } as React.CSSProperties} />)}
      </div>
    </div>
  );
}

/** La couleur d'une technique : celle de la pédale qu'elle décrit, aucune pour l'équilibre de la voiture. */
function phaseOf(kind: string): Phase | undefined {
  if (kind === 'trail_braking') return 'trail_braking';
  if (kind.endsWith('_braking')) return 'braking';
  if (kind.endsWith('_throttle')) return 'throttle';
  return kind === 'lift' || kind === 'coasting' ? 'off_throttle' : undefined;
}
