// Deux tours déroulés l'un sous l'autre, calés sur le même endroit de la piste : ce que chacun fait de ses pédales, ses
// rapports, et de combien de mètres l'un s'y prend plus tôt que l'autre.
import { onLap, stretches, within, type DrivenLap, type Span } from '@/lib/drivenLap';
import { formatLapTime } from '@/lib/format';
import { trace } from '@/lib/mapView';
import { useElementWidth } from '@/lib/useElementWidth';
import { BUBBLE_RADIUS, GearBubble, UNKNOWN_PRESSURE } from './layers';
import type { Read } from './DrivingTip';
import styles from './DrivingMap.module.css';

const ROW = { height: 18, gap: 8, gears: 24, thin: 3 };
const HEIGHT = 2 * (ROW.gears + ROW.height) + ROW.gap;

export interface UnrolledLapsProps {
  /** Le mien d'abord. */
  laps: readonly [Read, Read];
  /** Le bout de tour montré : le même que sur la carte. */
  span: Span;
  /** Où on lit, en avancement. */
  at: number | null;
  onRead: (m: number | null) => void;
  /** Un clic : l'endroit choisi. */
  onPick: (m: number) => void;
}

export function UnrolledLaps({ laps, span: [from, to], at, onRead, onPick }: UnrolledLapsProps) {
  const [box, width] = useElementWidth<HTMLDivElement>();
  const { length } = laps[0].path;
  const x = (m: number) => ((m - from) / (to - from)) * width;
  const under = (event: { clientX: number; currentTarget: Element }) => onLap(from + ((event.clientX - event.currentTarget.getBoundingClientRect().left) / width) * (to - from), length);
  const cursor = at === null ? undefined : [at - length, at, at + length].find((m) => m >= from && m <= to);
  return (
    <div className={styles.unrolled}>
      <ul className={styles.drivers}>
        {laps.map(({ name, lap }, row) => (
          <li key={row} data-other={row === 1}>
            <span className={styles.driver}>{name}</span>
            <span className={styles.lapTime}>{formatLapTime(lap.time_s)}</span>
          </li>
        ))}
      </ul>
      <div ref={box} className={styles.rows} style={{ height: HEIGHT }}>
        {width > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label="Les deux tours déroulés, calés sur le même endroit de la piste"
            onPointerMove={(event) => onRead(under(event))}
            onPointerLeave={() => onRead(null)}
            onClick={(event) => onPick(under(event))}
          >
            {laps.map(({ lap, path }, row) => (
              <Row key={row} lap={lap} step={path.step} length={length} span={[from, to]} x={x} below={row === 1} />
            ))}
            {cursor !== undefined && <line className={styles.cursor} x1={x(cursor)} y1={0} x2={x(cursor)} y2={HEIGHT} />}
          </svg>
        )}
      </div>
    </div>
  );
}

/** Un tour : un ruban aux couleurs de ses pédales, et ses rapports au-dessus, ou dessous pour le second. */
function Row({ lap, step, length, span: [from, to], x, below }: { lap: DrivenLap; step: number; length: number; span: Span; x: (m: number) => number; below: boolean }) {
  const middle = below ? HEIGHT - ROW.gears - ROW.height / 2 : ROW.gears + ROW.height / 2;
  const gearsAt = below ? HEIGHT - BUBBLE_RADIUS : BUBBLE_RADIUS;
  const half = (pressure: number | null) => (ROW.thin + (ROW.height - ROW.thin) * (pressure ?? UNKNOWN_PRESSURE)) / 2;
  // Quand deux bulles se toucheraient, celle du plus court : c'est lui qu'on vient lire, comme sur la carte.
  const gears = within(lap.gears, from, to, length)
    .sort((a, b) => a.gear - b.gear || a.from_m - b.from_m)
    .reduce<{ gear: number; at: number }[]>((shown, { gear, from_m }) => {
      const at = Math.max(x(from_m), BUBBLE_RADIUS);
      return shown.some((other) => Math.abs(other.at - at) < 2 * BUBBLE_RADIUS) ? shown : [...shown, { gear, at }];
    }, []);
  return (
    <g>
      {stretches(lap, from, to, { step, length }).map(({ kind, from: start, pressures }) => {
        const side = (sign: number) => pressures.map(({ m, pressure }) => ({ x: x(m), y: middle + sign * half(pressure) }));
        return <path key={start} className={styles.phase} data-kind={kind} d={`${trace([...side(-1), ...side(1).reverse()])}Z`} />;
      })}
      {gears.map(({ gear, at }) => (
        <g key={at}>
          <line className={styles.gearLeader} x1={at} y1={gearsAt} x2={at} y2={middle} />
          <GearBubble gear={gear} x={at} y={gearsAt} radius={BUBBLE_RADIUS} />
        </g>
      ))}
    </g>
  );
}
