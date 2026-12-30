// Deux tours inventés autour d'un tracé : de quoi montrer la carte d'un tour sans la télémétrie de personne. Une voiture
// simple qui freine et accélère toujours pareil : sa vitesse à la corde de chaque virage donne tout le reste.
import type { DrivenLap, Driving, Phase } from '@/lib/drivenLap';

interface InventedCorner {
  /** Avancement du point le plus lent, de 0 à 1. */
  apex: number;
  kmh: number;
}

/** Comment roule un pilote : ce qui le distingue d'un autre. */
interface Style {
  car: number;
  me: boolean;
  /** Vitesse en plus à la corde, en km/h. */
  faster: number;
  /** Force du freinage, en m/s² : plus fort, donc plus tard. */
  braking: number;
  /** Écart entre le bord et sa trajectoire à la corde, en mètres. */
  wide: number;
  /** Ce qu'on ne sait pas de lui : la pression sur les pédales. */
  pedals: boolean;
}

const ME: Style = { car: 3, me: true, faster: 0, braking: 10, wide: 1.5, pedals: true };
const FASTER: Style = { car: 0, me: false, faster: 4, braking: 12.5, wide: 0.6, pedals: false };

const STEP_M = 4;
const HALF_ROAD_M = 6;
const TOP_KMH = 185;
const ACCELERATION = 3.2; // m/s²
const LIFT_M = 10; // du plein gaz au frein
const TRAIL_M = 45; // la fin du freinage, en tournant
const COAST_M = 14; // du frein au gaz
const FULL_M = 90; // du premier filet de gaz au plein gaz
const SHIFTS = [55, 95, 138]; // km/h auxquels passe chaque rapport

const round = (x: number, digits: number) => Number(x.toFixed(digits));

export interface InventedDriving extends Driving {
  laps: [mine: DrivenLap, faster: DrivenLap];
}

/** `points` : le tracé, [avancement, x, y] en mètres, x vers l'est et y vers le nord. */
export function inventedDriving(points: readonly (readonly number[])[], corners: readonly InventedCorner[], length: number): InventedDriving {
  const count = Math.ceil(length / STEP_M);
  const stops = Array.from({ length: count }, (_, i) => i * STEP_M);
  /** Le milieu de la piste. */
  const middle = (m: number) => {
    const at = ((((m / length) % 1) + 1) % 1) * points.length;
    const [a, b] = [points[Math.floor(at)], points[(Math.floor(at) + 1) % points.length]];
    const [, ax = 0, ay = 0] = a ?? [];
    const [, bx = 0, by = 0] = b ?? [];
    const share = at % 1;
    return { x: ax + (bx - ax) * share, y: ay + (by - ay) * share };
  };
  /** Vers la gauche du pilote, en vecteur unité. */
  const left = (m: number) => {
    const [a, b] = [middle(m - 15), middle(m + 15)];
    const away = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    return { x: -(b.y - a.y) / away, y: (b.x - a.x) / away };
  };
  /** Ce que tourne la piste : positif à gauche. */
  const bend = (m: number) => {
    const [a, b] = [left(m - 20), left(m + 20)];
    return a.x * b.y - a.y * b.x;
  };
  const beside = (m: number, by: number) => {
    const [at, side] = [middle(m), left(m)];
    return [round(at.x + side.x * by, 2), round(at.y + side.y * by, 2)] as const;
  };

  const drive = ({ car, me, faster, braking, wide, pedals }: Style): DrivenLap => {
    const turns = corners.map(({ apex, kmh }) => ({ at: apex * length, kmh: kmh + faster, side: Math.sign(bend(apex * length)) }));
    const back = (from: number, to: number) => (((to - from) % length) + length) % length; // mètres de `from` à `to` dans le sens de la course
    const speedAt = (m: number) =>
      Math.min(TOP_KMH, ...turns.flatMap(({ at, kmh }) => [[back(m, at), braking], [back(at, m), ACCELERATION]].map(([away = 0, force = 0]) => Math.sqrt((kmh / 3.6) ** 2 + 2 * force * away) * 3.6)));
    const speeds = stops.map(speedAt);
    // De chaque virage : où commence le freinage. L'accélération d'avant l'arrête en un point, qu'on trouve pas à pas.
    const brakes = turns.map(({ at, kmh }) => {
      let away = 0;
      while (away < length / 2 && speedAt(at - away - 1) >= Math.sqrt((kmh / 3.6) ** 2 + 2 * braking * away) * 3.6) away += 1;
      return { at, from: away };
    });
    const doing = (m: number): { kind: Phase; pressure: number } => {
      for (const { at, from } of brakes) {
        const [before, after] = [back(m, at), back(at, m)];
        if (before <= from) {
          const pressure = Math.min((from - before) / 12, 1) * (0.1 + 0.8 * Math.min(1, before / from));
          return { kind: before <= Math.min(TRAIL_M, from / 2) ? 'trail_braking' : 'braking', pressure };
        }
        if (before <= from + LIFT_M || after < COAST_M) return { kind: 'off_throttle', pressure: 0 };
        if (after < COAST_M + FULL_M) return { kind: 'throttle', pressure: 0.2 + (0.8 * (after - COAST_M)) / FULL_M };
      }
      return { kind: 'throttle', pressure: 1 };
    };
    const line = (m: number) =>
      turns.reduce((sum, { at, side }) => {
        const bell = (from: number, reach: number) => Math.exp(-((Math.min(back(from, m), back(m, from)) / reach) ** 2));
        return sum + side * ((HALF_ROAD_M - wide) * bell(at, 42) - 3.5 * bell(at - 120, 60) - 3.5 * bell(at + 120, 60));
      }, 0);
    const told = stops.map(doing);
    const gears = speeds.map((kmh) => 1 + SHIFTS.filter((shift) => kmh >= shift).length);
    let seconds = 0;
    const times = speeds.map((kmh) => {
      const now = seconds;
      seconds += STEP_M / (kmh / 3.6);
      return round(now, 3);
    });
    const spans = <T,>(values: readonly T[]) =>
      values.reduce<{ value: T; from_m: number; to_m: number }[]>((found, value, i) => {
        const last = found.at(-1);
        if (last && last.value === value) last.to_m = Math.min((i + 1) * STEP_M, length);
        else found.push({ value, from_m: i * STEP_M, to_m: Math.min((i + 1) * STEP_M, length) });
        return found;
      }, []);
    const phases = spans(told.map(({ kind }) => kind)).map(({ value, ...span }) => ({ kind: value, ...span }));
    const places = stops.map((m) => beside(m, line(m)));
    const NAMES: Partial<Record<Phase, readonly [kind: string, name: string]>> = { braking: ['straight_braking', 'Freinage en ligne'], trail_braking: ['trail_braking', 'Trail braking'] };
    return {
      video: null,
      car_idx: car,
      me,
      data: me ? 'all' : 'any_car',
      lap: me ? 3 : 5,
      start_s: 0,
      time_s: round(seconds, 3),
      t_s: times,
      x_m: places.map(([x]) => x),
      y_m: places.map(([, y]) => y),
      speed_kmh: speeds.map((kmh) => round(kmh, 1)),
      throttle: pedals ? told.map(({ kind, pressure }) => (kind === 'throttle' ? round(pressure, 3) : 0)) : null,
      brake: pedals ? told.map(({ kind, pressure }) => (kind.endsWith('braking') ? round(pressure, 3) : 0)) : null,
      steering_deg: stops.map((m) => round(Math.asin(bend(m)) * 120, 1)),
      phases,
      gears: spans(gears).map(({ value, ...span }) => ({ gear: value, ...span })),
      techniques: phases.flatMap(({ kind, ...span }) => {
        const [technique, name] = NAMES[kind] ?? [];
        return technique && name ? [{ kind: technique, name, ...span }] : [];
      }),
    };
  };

  return {
    length_m: length,
    step_m: STEP_M,
    photo: null,
    edges: {
      step_m: STEP_M,
      left: stops.map((m) => [...beside(m, HALF_ROAD_M)]),
      right: stops.map((m) => [...beside(m, -HALF_ROAD_M)]),
      left_line: stops.map(() => true),
      right_line: stops.map(() => true),
    },
    laps: [drive(ME), drive(FASTER)],
  };
}
