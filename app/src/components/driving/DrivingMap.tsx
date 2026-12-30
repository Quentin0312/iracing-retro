// Ma trajectoire sur un tour : la ligne prend la couleur de ce que je fais des pédales et l'épaisseur de ma pression, une bulle
// dit le rapport engagé, le détail vient au survol. Un clic sur un virage s'en approche. Avec un second tour, le mien passe
// dessus, et les deux se déroulent l'un sous l'autre.
import { useMemo, useState, type KeyboardEvent, type MouseEvent } from 'react';
import { cornerHeading } from '@/lib/corners';
import { cornerNear, cornerSpans, lapPath, nearestOn, nodesOf, onLap, type DrivenLap, type Driving } from '@/lib/drivenLap';
import { formatLapTime } from '@/lib/format';
import { fromScreen, viewOf, type Size } from '@/lib/mapView';
import type { Point } from '@/lib/labelLayout';
import { useElementWidth } from '@/lib/useElementWidth';
import { Icon } from '../Icon';
import { Legend, type LegendItem } from '../Legend';
import { DrivingTip, type Read } from './DrivingTip';
import { atScale, Dot, Highlight, LapLine, Marks, Road, StartMark, type Turn } from './layers';
import { UnrolledLaps } from './UnrolledLaps';
import { useGlide, type Frame } from './useGlide';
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
const REACH_PX = { far: 26, near: 90 }; // jusqu'où la souris accroche la trajectoire
const KEY_STEP_PX = 6;

export interface DrivingMapProps {
  driving: Driving;
  /** Mon tour. */
  lap: DrivenLap;
  /** Un second tour, pour comparer. */
  other?: { lap: DrivenLap; name: string } | undefined;
  /** Les virages du circuit : leur nom, et l'avancement de leur point le plus lent, de 0 à 1. */
  corners: readonly { id: string; name?: string | null; progress: number }[];
  /** Description pour les lecteurs d'écran. */
  label: string;
}

export function DrivingMap({ driving, lap, other, corners, label }: DrivingMapProps) {
  const [box, width] = useElementWidth<HTMLDivElement>();
  const size = useMemo<Size>(() => ({ width, height: Math.round(Math.min(Math.max(width * HEIGHT.share, HEIGHT.least), HEIGHT.most)) }), [width]);
  const [corner, setCorner] = useState<string | null>(null);
  const [at, setAt] = useState<number | null>(null);

  const { length_m: length } = driving;
  const path = useMemo(() => lapPath(lap, driving), [lap, driving]);
  const theirs = useMemo<Read | null>(() => (other ? { ...other, path: lapPath(other.lap, driving) } : null), [other, driving]);
  const turns = useMemo<Turn[]>(() => corners.map(({ id, name, progress }) => ({ id, name: cornerHeading(id, name), apex: progress * length })).sort((a, b) => a.apex - b.apex), [corners, length]);
  const spans = useMemo(() => cornerSpans(lap, turns, path), [lap, turns, path]);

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
  const openAt = (m: number | null) => {
    if (m !== null && corner === null) open(cornerNear(spans, turns, m, length));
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
    else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') setAt((m) => onLap((m ?? target.span[0]) + (event.key === 'ArrowRight' ? 1 : -1) * KEY_STEP_PX * view.scale, length));
    else return;
    event.preventDefault();
  };
  const chosen = turns.find(({ id }) => id === corner);
  const layer = { view, size };

  return (
    <div className={styles.root}>
      <div className={styles.bar}>
        <Legend items={LEGEND} label="Légende de la trajectoire" />
        {!chosen && !other && <span className={styles.time}>{formatLapTime(lap.time_s)}</span>}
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
            onClick={(event) => openAt(under(event))}
          >
            {driving.edges && <Road edges={driving.edges} {...layer} />}
            <StartMark path={path} {...layer} />
            {theirs && <LapLine lap={theirs.lap} path={theirs.path} {...layer} halo />}
            {at !== null && !theirs && <Highlight lap={lap} path={path} at={at} {...layer} />}
            <LapLine lap={lap} path={path} {...layer} />
            {frame === target && <Marks lap={lap} path={path} turns={turns} chosen={corner} onOpen={open} {...layer} />}
            {at !== null && theirs && <Dot path={theirs.path} at={at} {...layer} other />}
            {at !== null && <Dot path={path} at={at} {...layer} />}
          </svg>
        )}
        {at !== null && <DrivingTip laps={theirs ? [{ lap, path, name: 'Moi' }, theirs] : [{ lap, path }]} at={at} {...layer} />}
      </div>
      {theirs && <UnrolledLaps laps={[{ lap, path, name: 'Moi' }, theirs]} span={frame.span} at={at} onRead={setAt} onPick={openAt} />}
    </div>
  );
}
