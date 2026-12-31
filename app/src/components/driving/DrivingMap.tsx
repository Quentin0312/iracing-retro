// Ma trajectoire sur un tour : la ligne prend la couleur de ce que je fais des pédales et l'épaisseur de ma pression, une bulle
// dit le rapport engagé, le détail vient au survol. Un clic sur un virage s'en approche, un autre lance la vidéo (`onWatch`). Avec un
// second tour, le mien passe dessus, et les deux se déroulent l'un sous l'autre.
import { useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from 'react';
import { cornerHeading } from '@/lib/corners';
import { cornerNear, cornerSpans, gapOver, lapPath, nearestOn, nodesOf, onLap, type DrivenLap, type Driving, type Span } from '@/lib/drivenLap';
import { formatLapTime } from '@/lib/format';
import { fromScreen, viewOf, type Size } from '@/lib/mapView';
import type { Point } from '@/lib/labelLayout';
import { useElementWidth } from '@/lib/useElementWidth';
import { Icon } from '../Icon';
import { Legend, type LegendItem } from '../Legend';
import { GapText } from '../Stat';
import { DrivingTip, type Read } from './DrivingTip';
import { atScale, Dot, Highlight, LapLine, Marks, Photo, Road, StartMark, type Turn } from './layers';
import { UnrolledLaps } from './UnrolledLaps';
import { useGlide, type Frame } from './useGlide';
import styles from './DrivingMap.module.css';

const LEGEND: readonly LegendItem[] = [
  { label: 'accélérateur', marker: 'stroke', tone: 'throttle' },
  { label: 'pied levé', marker: 'stroke', tone: 'lifted' },
  { label: 'frein', marker: 'stroke', tone: 'brake' },
  { label: 'trail braking', marker: 'stroke', tone: 'trail' },
];

const HEIGHT = { share: 0.54, least: 320, most: 640 }; // de la carte, en part de sa largeur, puis en pixels
const LAP_MARGIN = 44; // autour du tour entier : la place des noms et des bulles
const CORNER_MARGIN = 56;
const CLOSEST = 0.12; // mètres par pixel : plus près, la trajectoire n'apprend plus rien
const REACH_PX = { far: 26, near: 90 }; // jusqu'où la souris accroche la trajectoire
const KEY_STEP_PX = 6;

/** L'endroit du tour qu'on veut voir en vidéo. */
export interface WatchedPlace {
  /** En avancement. */
  m: number;
  /** Le virage où il se trouve, et ce qu'il faut en voir. */
  corner: Turn;
  span: Span;
}

export interface DrivingMapProps {
  driving: Driving;
  /** Mon tour. */
  lap: DrivenLap;
  /** Un second tour, pour comparer. */
  other?: { lap: DrivenLap; name: string } | undefined;
  /** Les virages du circuit, en avancement de 0 à 1 : le point le plus lent, et le tronçon où l'écart d'un virage se compte. */
  corners: readonly { id: string; name?: string | null; progress: number; span: Span | undefined }[];
  /** Devant un virage, un clic sur la trajectoire demande la vidéo de cet endroit ; absent, il n'y en a pas. */
  onWatch?: ((place: WatchedPlace) => void) | undefined;
  /** Description pour les lecteurs d'écran. */
  label: string;
}

export function DrivingMap({ driving, lap, other, corners, onWatch, label }: DrivingMapProps) {
  const [box, width] = useElementWidth<HTMLDivElement>();
  const map = useRef<SVGSVGElement>(null);
  const size = useMemo<Size>(() => ({ width, height: Math.round(Math.min(Math.max(width * HEIGHT.share, HEIGHT.least), HEIGHT.most)) }), [width]);
  const [corner, setCorner] = useState<string | null>(null);
  const [at, setAt] = useState<number | null>(null);

  const { length_m: length } = driving;
  const path = useMemo(() => lapPath(lap, driving), [lap, driving]);
  const theirs = useMemo<Read | null>(() => (other ? { ...other, path: lapPath(other.lap, driving) } : null), [other, driving]);
  const turns = useMemo<Turn[]>(() => corners.map(({ id, name, progress }) => ({ id, name: cornerHeading(id, name), apex: progress * length })).sort((a, b) => a.apex - b.apex), [corners, length]);
  const spans = useMemo(() => cornerSpans(lap, turns, path), [lap, turns, path]);
  /** Mon écart dans chaque virage, face à l'autre tour. */
  const gaps = useMemo(
    () => new Map(corners.flatMap(({ id, span }) => {
      const gap = theirs && span ? gapOver(lap, theirs.lap, path, span) : null;
      return gap === null ? [] : [[id, gap] as const];
    })),
    [corners, theirs, lap, path],
  );

  const target = useMemo<Frame>(() => {
    const span = corner === null ? undefined : spans.get(corner);
    if (!span) return { view: viewOf(path.points.filter((p): p is Point => p !== null), size, LAP_MARGIN), span: [0, length] };
    return { view: viewOf(nodesOf(path, ...span).flat(), size, CORNER_MARGIN, CLOSEST), span };
  }, [corner, spans, path, size, length]);
  const frame = useGlide(target, width);
  const { view } = frame;

  const open = (id: string | null) => {
    setCorner(id);
    setAt(null);
  };
  const keepFocus = () => map.current?.focus({ preventScroll: true });
  const inside = (m: number, [from, to]: Span) => onLap(m - from, length) <= to - from;
  /** Un clic à cet endroit : son virage, puis sa vidéo. */
  const choose = (m: number | null) => {
    if (m === null) return;
    const shown = corner === null ? undefined : spans.get(corner);
    if (!shown) {
      open(cornerNear(spans, turns, m, length));
      return;
    }
    // La vue montre aussi un bout des virages voisins : la vidéo est celle de l'endroit cliqué.
    const id = inside(m, shown) ? corner : cornerNear(spans, turns, m, length);
    const [turn, span] = [turns.find((one) => one.id === id), id === null ? undefined : spans.get(id)];
    if (turn && span) onWatch?.({ m, corner: turn, span });
  };
  const step = (by: number) => {
    const from = turns.findIndex(({ id }) => id === corner);
    open(turns[(from + by + turns.length) % turns.length]?.id ?? null);
  };
  /** L'avancement sous la souris, si elle est assez près de la trajectoire. */
  const under = (event: MouseEvent) => {
    const { left, top } = event.currentTarget.getBoundingClientRect();
    const found = nearestOn(path, fromScreen(view, size, { x: event.clientX - left, y: event.clientY - top }));
    return found && found.away / view.scale <= atScale(REACH_PX, view) ? found.m : null;
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape' && corner !== null) open(null);
    else if (event.key === 'Enter' && at !== null) choose(at);
    else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      const m = onLap((at ?? target.span[0]) + (event.key === 'ArrowRight' ? 1 : -1) * KEY_STEP_PX * view.scale, length);
      if (inside(m, target.span)) setAt(m); // devant un virage, la lecture s'arrête à ses bouts
    } else return;
    event.preventDefault();
  };
  /** Le nom cliqué disparaît avec la vue qu'il change : le clavier passe à la carte, au lieu de se perdre. */
  const openName = (id: string) => {
    open(id);
    keepFocus();
  };
  const chosen = turns.find(({ id }) => id === corner);
  const gap = theirs && (corner === null ? gapOver(lap, theirs.lap, path, [0, 1]) : (gaps.get(corner) ?? null));
  const layer = { view, size };

  return (
    <div className={styles.root}>
      <div className={styles.bar}>
        <div className={styles.shown}>
          {chosen && (
            <div className={styles.steps} role="group" aria-label="Virage montré">
              <button
                type="button"
                aria-label="Tout le tour"
                title="Tout le tour"
                onClick={() => {
                  open(null);
                  keepFocus();
                }}
              >
                <Icon name="zoom-out" size={18} />
              </button>
              <button type="button" aria-label="Virage précédent" onClick={() => step(-1)}>
                <Icon name="arrow-left" size={16} />
              </button>
              <strong>{chosen.name}</strong>
              <button type="button" aria-label="Virage suivant" onClick={() => step(1)}>
                <Icon name="arrow-right" size={16} />
              </button>
            </div>
          )}
          {gap !== null && (
            <span className={styles.figure}>
              <span className={styles.whose}>Moi</span> <GapText seconds={gap} />
            </span>
          )}
          {!chosen && !theirs && <span className={styles.figure}>{formatLapTime(lap.time_s)}</span>}
        </div>
        <Legend items={LEGEND} label="Légende de la trajectoire" />
      </div>
      <div ref={box} className={styles.box} style={{ height: size.height }}>
        {width > 0 && (
          <svg
            ref={map}
            className={styles.map}
            data-click={at === null ? undefined : corner === null ? 'closer' : onWatch && 'watch'}
            width={size.width}
            height={size.height}
            role="group"
            aria-label={label}
            tabIndex={0}
            onKeyDown={onKeyDown}
            onPointerMove={(event) => setAt(under(event))}
            onPointerLeave={() => setAt(null)}
            onClick={(event) => choose(under(event))}
          >
            {driving.photo ? <Photo pictures={driving.photo} aim={target.view} {...layer} /> : driving.edges && <Road edges={driving.edges} {...layer} />}
            <StartMark path={path} {...layer} />
            {theirs && <LapLine lap={theirs.lap} path={theirs.path} {...layer} halo />}
            {at !== null && !theirs && <Highlight lap={lap} path={path} at={at} {...layer} />}
            <LapLine lap={lap} path={path} {...layer} />
            {frame === target && <Marks lap={lap} path={path} turns={turns} chosen={corner} onOpen={openName} gaps={theirs && gaps} {...layer} />}
            {at !== null && theirs && <Dot path={theirs.path} at={at} {...layer} other />}
            {at !== null && <Dot path={path} at={at} {...layer} play={corner !== null && onWatch !== undefined} />}
          </svg>
        )}
        {at !== null && <DrivingTip laps={theirs ? [{ lap, path, name: 'Moi' }, theirs] : [{ lap, path }]} at={at} {...layer} />}
      </div>
      {theirs && <UnrolledLaps laps={[{ lap, path, name: 'Moi' }, theirs]} turns={turns} span={frame.span} at={at} onRead={setAt} onPick={corner !== null && !onWatch ? undefined : choose} />}
    </div>
  );
}
