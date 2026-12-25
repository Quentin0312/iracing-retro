// Deux places par course, reliées par un trait : celle que valait mon rythme (rond creux) et celle de l'arrivée
// (rond plein). Trait vert : arrivé mieux que mon rythme ; rouge : moins bien. P1 en haut, comme PositionChart.
// Tout est écrit : pas d'infobulle à suivre au curseur, le détail d'une course est au survol de son trait.
import { useId } from 'react';
import { formatPosition } from '@/lib/format';
import { linearAxis, position } from '@/lib/scales';
import { useElementWidth } from '@/lib/useElementWidth';
import styles from './Chart.module.css';
import own from './PlaceGapChart.module.css';

export interface PlaceGap {
  /** Numéro de la course, à partir de 1. */
  x: number;
  finish: number | null;
  pace: number | null;
}

export interface PlaceGapChartProps {
  /** Titre lu par les lecteurs d'écran (la carte qui contient le graphique l'affiche déjà). */
  title: string;
  races: readonly PlaceGap[];
}

const MARGIN = { top: 14, right: 14, bottom: 26, left: 56 };
const HEIGHT = 220;
const PER_PLACE_MAX = 12; // au-delà, une graduation toutes les 4 places
const COLUMN = 26; // largeur qu'il faut à un numéro de course
const POINT = 5.5;
const RING = 9; // les deux places sont la même : le rond creux entoure le plein

const orNone = (place: number | null) => (place === null ? '—' : formatPosition(place));

function toneOf({ finish, pace }: PlaceGap): 'gain' | 'loss' | 'neutral' {
  if (finish === null || pace === null || finish === pace) return 'neutral';
  return finish < pace ? 'gain' : 'loss';
}

export function PlaceGapChart({ title, races }: PlaceGapChartProps) {
  const titleId = useId();
  const [plotRef, width] = useElementWidth<HTMLDivElement>();
  const right = Math.max(MARGIN.left, width - MARGIN.right);
  const bottom = MARGIN.top + HEIGHT;
  const worst = Math.max(4, ...races.flatMap((race) => [race.finish ?? 0, race.pace ?? 0]));
  const step = worst > PER_PLACE_MAX ? 4 : 1;
  const places = [...new Set([1, ...Array.from({ length: Math.floor(worst / step) }, (_, i) => (i + 1) * step)])];

  const count = Math.max(1, races.length);
  const pad = (count - 1) * 0.03 || 0.5;
  const px = (x: number) => position(x, [1 - pad, count + pad], [MARGIN.left, right]);
  const py = (place: number) => position(place, [0.5, worst + 0.5], [MARGIN.top, bottom]);
  // Chaque course a son numéro s'il y a la place, sinon des graduations rondes.
  const numbers = races.map((race) => race.x);
  const numbered = new Set(
    (right - MARGIN.left) / count >= COLUMN
      ? numbers
      : linearAxis(numbers, String, { integer: true, tickCount: Math.max(2, Math.floor((right - MARGIN.left) / 48)) }).ticks.map((tick) => tick.value),
  );

  return (
    <figure className={styles.figure} aria-labelledby={titleId}>
      <figcaption id={titleId} className={styles.srOnly}>
        {title}
      </figcaption>
      <ul className={styles.legend} aria-hidden="true">
        <li>
          <svg width="12" height="12">
            <circle className={own.pace} cx="6" cy="6" r="4.5" />
          </svg>
          Au rythme
        </li>
        <li>
          <svg width="12" height="12">
            <circle className={own.finish} cx="6" cy="6" r="5" />
          </svg>
          À l’arrivée
        </li>
      </ul>
      <div ref={plotRef} className={styles.plot}>
        {width > 0 && (
          <svg width={width} height={bottom + MARGIN.bottom} role="img" aria-labelledby={titleId}>
            {places.map((place) => (
              <g key={place}>
                <line className={styles.grid} x1={MARGIN.left} x2={right} y1={py(place)} y2={py(place)} />
                <text className={styles.yTick} x={MARGIN.left - 8} y={py(place)} dy="0.35em" textAnchor="end">
                  {formatPosition(place)}
                </text>
              </g>
            ))}
            {races.map((race) => {
              const { x, finish, pace } = race;
              const same = finish !== null && finish === pace;
              const tone = toneOf(race);
              return (
                <g key={x} data-tone={tone}>
                  <title>{`Course ${x} : au rythme ${orNone(pace)}, à l’arrivée ${orNone(finish)}`}</title>
                  <line className={styles.grid} x1={px(x)} x2={px(x)} y1={MARGIN.top} y2={bottom} />
                  {numbered.has(x) && (
                    <text className={styles.xTick} x={px(x)} y={bottom + 17} textAnchor="middle">
                      {x}
                    </text>
                  )}
                  {finish !== null && pace !== null && <line className={own.gap} x1={px(x)} x2={px(x)} y1={py(pace)} y2={py(finish)} />}
                  {pace !== null && <circle className={own.pace} cx={px(x)} cy={py(pace)} r={same ? RING : POINT - 0.5} />}
                  {finish !== null && (
                    <>
                      <circle className={own.finish} cx={px(x)} cy={py(finish)} r={POINT} />
                      <text className={own.value} x={px(x) + (same ? RING + 5 : 10)} y={py(finish)} dy={tone === 'loss' ? '0.6em' : '0.1em'}>
                        {formatPosition(finish)}
                      </text>
                    </>
                  )}
                </g>
              );
            })}
            <line className={styles.axis} x1={MARGIN.left} x2={MARGIN.left} y1={MARGIN.top} y2={bottom} />
            <line className={styles.axis} x1={MARGIN.left} x2={right} y1={bottom} y2={bottom} />
          </svg>
        )}
      </div>
      <table className={styles.srOnly}>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">Course</th>
            <th scope="col">Au rythme</th>
            <th scope="col">À l’arrivée</th>
          </tr>
        </thead>
        <tbody>
          {races.map((race) => (
            <tr key={race.x}>
              <th scope="row">{race.x}</th>
              <td>{orNone(race.pace)}</td>
              <td>{orNone(race.finish)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
