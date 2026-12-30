// Un tour déroulé, ou deux l'un sous l'autre, calés sur le même endroit de la piste : ce que chacun fait de ses pédales, ses
// rapports, et de combien de mètres l'un s'y prend plus tôt que l'autre.
import { gearsWithin, onLap, stretches, type CornerAt, type DrivenLap, type Span } from '@/lib/drivenLap';
import { formatLapTime } from '@/lib/format';
import { trace } from '@/lib/mapView';
import { useElementWidth } from '@/lib/useElementWidth';
import { BUBBLE_RADIUS, GearBubble, lowestGears, UNKNOWN_PRESSURE } from './layers';
import type { Read } from './DrivingTip';
import styles from './DrivingMap.module.css';

const ROW = { height: 18, gap: 8, gears: 24, thin: 3 };
const ROW_HEIGHT = ROW.gears + ROW.height;

export interface UnrolledLapsProps {
  /** Le mien d'abord. Sans nom, ils prennent toute la largeur : les vidéos au-dessus disent qui c'est. */
  laps: readonly [Read, ...Read[]];
  turns: readonly CornerAt[];
  /** Le bout de tour montré : le même que sur la carte. */
  span: Span;
  /** Où on lit, en avancement ; une liste : où en est chaque voiture. */
  at: number | null | readonly number[];
  onRead?: (m: number | null) => void;
  /** Un clic : l'endroit choisi. */
  onPick?: ((m: number) => void) | undefined;
}

export function UnrolledLaps({ laps, turns, span: [from, to], at, onRead, onPick }: UnrolledLapsProps) {
  const [box, width] = useElementWidth<HTMLDivElement>();
  const { length } = laps[0].path;
  const named = laps.some(({ name }) => name);
  const whole = to - from >= length;
  const x = (m: number) => ((m - from) / (to - from)) * width;
  const under = (event: { clientX: number; currentTarget: Element }) => onLap(from + ((event.clientX - event.currentTarget.getBoundingClientRect().left) / width) * (to - from), length);
  const height = laps.length * ROW_HEIGHT + (laps.length - 1) * ROW.gap;
  const shown = (m: number | null | undefined) => (m == null ? undefined : [m - length, m, m + length].find((one) => one >= from && one <= to));
  const cursors = typeof at === 'object' && at !== null ? laps.map((_, row) => ({ m: shown(at[row]), y1: row === 0 ? ROW.gears - 3 : ROW_HEIGHT + ROW.gap - 3, y2: row === 0 ? ROW_HEIGHT + 3 : height - ROW.gears + 3 })) : [{ m: shown(at), y1: ROW.gears - 3, y2: laps.length > 1 ? height - ROW.gears + 3 : height }];
  return (
    <div className={styles.unrolled} data-named={named}>
      {named && (
        <ul className={styles.drivers}>
          {laps.map(({ name, lap }, row) => (
            <li key={row} data-other={row === 1}>
              <span className={styles.driver}>{name}</span>
              <span className={styles.lapTime} data-shown={whole}>
                {formatLapTime(lap.time_s)}
              </span>
            </li>
          ))}
        </ul>
      )}
      <div ref={box} className={styles.rows} style={{ height }}>
        {width > 0 && (
          <svg
            width={width}
            height={height}
            role="img"
            data-click={onPick !== undefined}
            aria-label={laps.length > 1 ? 'Les deux tours déroulés, calés sur le même endroit de la piste' : 'Mon tour déroulé'}
            onPointerMove={(event) => onRead?.(under(event))}
            onPointerLeave={() => onRead?.(null)}
            onClick={(event) => onPick?.(under(event))}
          >
            {laps.map(({ lap, path }, row) => (
              <Row key={row} lap={lap} turns={whole ? turns : null} step={path.step} length={length} span={[from, to]} x={x} below={row === 1} />
            ))}
            {cursors.map(({ m, y1, y2 }, i) => m !== undefined && <line key={i} className={styles.cursor} x1={x(m)} y1={y1} x2={x(m)} y2={y2} />)}
          </svg>
        )}
      </div>
    </div>
  );
}

/** Un tour : un ruban aux couleurs de ses pédales, et ses rapports au-dessus, ou dessous pour le second. `turns` : le plus court
 * de chaque virage seulement, quand on voit tout le tour. */
function Row({ lap, turns, step, length, span: [from, to], x, below }: { lap: DrivenLap; turns: readonly CornerAt[] | null; step: number; length: number; span: Span; x: (m: number) => number; below: boolean }) {
  const middle = below ? ROW_HEIGHT + ROW.gap + ROW.height / 2 : ROW.gears + ROW.height / 2;
  const gearsAt = below ? 2 * ROW_HEIGHT + ROW.gap - BUBBLE_RADIUS : BUBBLE_RADIUS;
  const half = (pressure: number | null) => (ROW.thin + (ROW.height - ROW.thin) * (pressure ?? UNKNOWN_PRESSURE)) / 2;
  // Au bord, la bulle d'un rapport aussitôt quitté cacherait celle du suivant.
  const engaged = gearsWithin(lap, from, to, length).filter(({ from_m, to_m }) => from_m > from || x(to_m) - x(from) >= 3 * BUBBLE_RADIUS);
  // Quand deux bulles se toucheraient, celle du plus court : c'est lui qu'on vient lire, comme sur la carte.
  const gears = (turns ? lowestGears(lap, turns) : engaged.map(({ gear, from_m }) => ({ gear, at: from_m })))
    .sort((a, b) => a.gear - b.gear || a.at - b.at)
    .reduce<{ gear: number; at: number }[]>((shown, { gear, at: m }) => {
      const at = Math.min(Math.max(x(m), BUBBLE_RADIUS), x(to) - BUBBLE_RADIUS);
      return shown.some((other) => Math.abs(other.at - at) < 2 * BUBBLE_RADIUS) ? shown : [...shown, { gear, at }];
    }, []);
  return (
    <g>
      <g className={below ? styles.other : undefined}>
        {stretches(lap, from, to, { step, length }).map(({ kind, from: start, pressures }) => {
          const side = (sign: number) => pressures.map(({ m, pressure }) => ({ x: x(m), y: middle + sign * half(pressure) }));
          return <path key={start} className={styles.phase} data-kind={kind} d={`${trace([...side(-1), ...side(1).reverse()])}Z`} />;
        })}
      </g>
      {gears.map(({ gear, at }) => (
        <g key={at}>
          <line className={styles.gearLeader} x1={at} y1={gearsAt} x2={at} y2={middle} />
          <GearBubble gear={gear} x={at} y={gearsAt} radius={BUBBLE_RADIUS} />
        </g>
      ))}
    </g>
  );
}
