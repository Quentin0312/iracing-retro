// Ce que fait chaque pilote à l'endroit lu : sa technique, sa vitesse, son rapport, ses pédales et son volant.
import { useMemo, type CSSProperties } from 'react';
import { nodesOf, placeAt, spanAt, valueAt, type DrivenLap, type Path, type Phase } from '@/lib/drivenLap';
import { formatNumber } from '@/lib/format';
import { placeTip, toScreen } from '@/lib/mapView';
import { Icon } from '../Icon';
import type { Layer } from './layers';
import styles from './DrivingMap.module.css';

/** Un tour à lire, et le nom de son pilote quand il y en a deux. */
export interface Read {
  lap: DrivenLap;
  path: Path;
  name?: string;
}

// Place que prend l'aide, à peu près : elle se pose avant d'être mesurée. `values` : la ligne des valeurs.
const ROOM = { values: 190, dot: 44, char: 7.4, line: 24, padding: 18 };
const AWAY_PX = 16;

/** Avec deux pilotes, une ligne chacun : la mienne au-dessus et vive, comme dans le tour déroulé, qui dit leurs noms. */
export function DrivingTip({ laps, at, view, size }: Layer & { laps: readonly [Read, ...Read[]]; at: number }) {
  const [{ lap, path }] = laps;
  const line = useMemo(() => nodesOf(path, 0, path.length).flat().map((p) => toScreen(view, size, p)), [path, view, size]);
  const place = placeAt(path, at);
  if (!place) return null;
  const { x, y } = toScreen(view, size, place);
  const two = laps.length > 1;
  const now = laps.map((read) => read.lap.techniques.filter(({ from_m, to_m }) => at >= from_m && at < to_m));
  // La même chez les deux ne s'écrit qu'une fois.
  const shared = two ? (now[0] ?? []).filter(({ kind }) => now[1]?.some((other) => other.kind === kind)) : [];
  const techniques = now.map((own) => own.filter(({ kind }) => !shared.some((both) => both.kind === kind)));
  const written = (all: DrivenLap['techniques']) => (all.length > 0 ? ROOM.dot + ROOM.char * Math.max(...all.map(({ name }) => name.length)) : 0);
  const beside = ROOM.values + written(techniques.flat()) + written(shared);
  const narrow = two && beside > size.width; // les techniques passent sous les valeurs
  const width = two && !narrow ? beside : Math.max(ROOM.values, written(now.flat()));
  const lines = two && !narrow ? techniques.reduce((sum, own) => sum + Math.max(1, own.length), 0) : laps.length + shared.length + techniques.flat().length;
  const style = placeTip({ x, y }, line, size, { width, height: lines * ROOM.line + ROOM.padding }, AWAY_PX);
  if (!two) {
    return (
      <div className={styles.tip} style={style}>
        <Techniques techniques={techniques[0] ?? []} />
        <div className={styles.values}>
          <Values lap={lap} path={path} at={at} unit />
        </div>
      </div>
    );
  }
  return (
    <div className={styles.tip} data-two={narrow ? 'narrow' : shared.length > 0 ? 'shared' : ''} style={style}>
      {laps.map((read, i) => (
        <div key={i} className={styles.values} data-other={i > 0}>
          <Values lap={read.lap} path={read.path} at={at} />
          <div>
            <Techniques techniques={techniques[i] ?? []} />
          </div>
        </div>
      ))}
      <small className={styles.unit}>km/h</small>
      {shared.length > 0 && (
        <div className={styles.shared}>
          <Techniques techniques={shared} />
        </div>
      )}
    </div>
  );
}

export function Techniques({ techniques }: { techniques: DrivenLap['techniques'] }) {
  return techniques.map(({ kind, name, from_m }) => (
    <strong key={`${kind}-${from_m}`} className={styles.technique} data-kind={phaseOf(kind)}>
      {name}
    </strong>
  ));
}

export function Values({ lap, path, at, unit = false }: { lap: DrivenLap; path: Path; at: number; unit?: boolean }) {
  const [speed, steering] = [valueAt(lap.speed_kmh, path, at), valueAt(lap.steering_deg, path, at)];
  const gear = spanAt(lap.gears, at)?.gear;
  const pedals = [
    { kind: 'braking', name: 'Frein', value: valueAt(lap.brake, path, at) },
    { kind: 'throttle', name: 'Accélérateur', value: valueAt(lap.throttle, path, at) },
  ] as const;
  return (
    <>
      <span className={styles.speed}>
        {formatNumber(speed)} {unit && <small className={styles.unit}>km/h</small>}
      </span>
      <span className={styles.tipGear}>{gear}</span>
      <span className={styles.pedals}>
        {pedals.map(({ kind, name, value }) => value !== null && <span key={kind} className={styles.pedal} data-kind={kind} role="img" aria-label={`${name} : ${formatNumber(value * 100)} %`} style={{ '--pressed': value } as CSSProperties} />)}
      </span>
      {steering !== null && (
        <span className={styles.wheel} role="img" aria-label={`Volant : ${formatNumber(Math.abs(steering))}° à ${steering >= 0 ? 'gauche' : 'droite'}`} style={{ transform: `rotate(${-steering}deg)` }}>
          <Icon name="steering-wheel" size={22} />
        </span>
      )}
    </>
  );
}

/** La couleur d'une technique : celle de la pédale qu'elle décrit, aucune pour l'équilibre de la voiture. */
function phaseOf(kind: string): Phase | undefined {
  if (kind === 'trail_braking') return 'trail_braking';
  if (kind.endsWith('_braking')) return 'braking';
  if (kind.endsWith('_throttle')) return 'throttle';
  return kind === 'lift' || kind === 'coasting' ? 'off_throttle' : undefined;
}
