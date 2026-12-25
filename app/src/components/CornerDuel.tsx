// Un virage, deux pilotes : ma ligne et celle d'un pilote plus rapide, calées sur le même endroit de la piste.
// En haut, nos deux vitesses ; puis le début du freinage de chacun et, avec ma télémétrie, mes gestes jusqu'à la
// pleine charge ; dessous, le temps que je perds ou gagne à l'entrée et à la sortie, toujours ensemble : une entrée
// gagnée qui coûte la sortie se voit.
import type { CSSProperties } from 'react';
import { formatGap, formatNumber } from '@/lib/format';
import { APEX_AT, beforeApex, phasesOf, PLOT_END, shownBefore, speedLines, writtenGaps, type DuelCorner, type DuelDriving, type DuelSpan, type Phase, type SpeedLine } from '@/lib/duel';
import { SAME_GAP_S } from '@/lib/raceLaps';
import { Icon } from './Icon';
import { GapText } from './Stat';
import styles from './CornerDuel.module.css';

type Driving = Omit<DuelDriving, 'phases'> & { phases?: DuelDriving['phases'] };

export interface CornerDuelProps {
  corner: DuelSpan & Pick<DuelCorner, 'loss_s' | 'entry_loss_s' | 'exit_loss_s' | 'speed'> & { me: DuelDriving; ref: Driving };
  /** Nom de l'autre pilote. */
  name: string;
  /** Longueur du circuit, en mètres. */
  trackM: number;
  /** Où je suis sur la ligne, de 0 à 1, pendant la vidéo ; `null` hors du virage. */
  now?: number | null;
  /** Posé sur une vidéo : il garde sa marge et cache le moins d'image possible (les écarts restent sur la page). */
  overlay?: boolean;
}

/** Freinage si proche du point le plus lent que sa distance n'aurait pas la place : elle s'écrit à gauche du trait. */
const LATE_BRAKING = 0.2;
/** Freinage si court que « Trail » ou « Reprise » toucherait « Freinage » : le dessin et le survol suffisent. */
const TRAIL_ROOM = 0.2;
const PICK_UP_ROOM = 0.14;

const percent = (x: number) => `${(100 * x).toFixed(2)}%`;
const kmh = (value: number | null) => (value === null ? 'inconnue' : `${formatNumber(value)} km/h`);

export function CornerDuel({ corner, name, trackM, now = null, overlay = false }: CornerDuelProps) {
  const before = shownBefore(corner, trackM);
  const gaps = writtenGaps(corner);
  const brakes = [corner.me.brake_m, corner.ref.brake_m].filter((m): m is number => m !== null);
  const lines = speedLines(corner, trackM);
  const phases = phasesOf(corner, trackM);
  const brakeAt = brakes.length > 0 ? beforeApex(Math.max(...brakes), before) : 0;
  const trail = phases.find((p) => p.kind === 'trail' && p.to - brakeAt >= TRAIL_ROOM);
  const throttle = phases.find((p) => p.kind === 'pickup' || p.kind === 'lift' || p.kind === 'full');
  const pickUp = lines && throttle && throttle.from - brakeAt >= PICK_UP_ROOM ? throttle : null;
  const rows = [
    { id: 'me', name: 'Moi', driving: corner.me },
    { id: 'ref', name, driving: corner.ref },
  ];
  return (
    <div className={styles.duel} data-overlay={overlay} style={{ '--apex': percent(APEX_AT), '--plot-end': percent(PLOT_END) } as CSSProperties}>
      {lines && <Speeds me={lines.me} theirs={lines.ref} mine={corner.me.min_speed_kmh} other={corner.ref.min_speed_kmh} name={name} now={now} />}
      {/* Ce que sont les gestes et les nombres, une fois pour les deux pilotes, à l'aplomb des leurs. */}
      <div className={styles.head}>
        {brakes.length > 0 && (
          <span style={{ left: percent(brakeAt) }} title="Début du freinage, en mètres avant le point le plus lent">
            Freinage
          </span>
        )}
        {trail && (
          <span className={styles.trailHead} style={{ right: percent(1 - trail.to) }} title="Je tourne en relâchant le frein">
            Trail
          </span>
        )}
        {pickUp && (
          <span className={styles.pickUpHead} style={{ left: percent(pickUp.from) }} title="Je reprends l’accélérateur, jusqu’à la pleine charge">
            Reprise
          </span>
        )}
        {!lines && (
          <span className={styles.slowestHead} title="Vitesse la plus basse">
            Point lent
          </span>
        )}
        <span className={styles.exitHead} title="Vitesse au bout de la ligne droite">
          Sortie
        </span>
      </div>
      {rows.map((row) => (
        <Row key={row.id} name={row.name} driving={row.driving} before={before} now={now} mine={row.id === 'me'} phases={row.id === 'me' ? phases : []} slowest={!lines} />
      ))}
      {!overlay && (
        <div className={styles.gaps}>
          <span title={`À l’entrée, jusqu’au point le plus lent : ${formatGap(gaps.entry)}`}>
            <GapText seconds={gaps.entry} from={SAME_GAP_S} />
          </span>
          <span title={`À la sortie, jusqu’au bout de la ligne droite : ${formatGap(gaps.exit)}`}>
            <GapText seconds={gaps.exit} from={SAME_GAP_S} />
          </span>
        </div>
      )}
    </div>
  );
}

/** Nos deux vitesses au même endroit de la piste, la plus basse de chacun écrite à la pointe de sa courbe. */
function Speeds({ me, theirs, mine, other, name, now }: { me: SpeedLine; theirs: SpeedLine; mine: number | null; other: number | null; name: string; now: number | null }) {
  const sentence = `Vitesses : la plus basse, moi ${kmh(mine)}, ${name} ${kmh(other)}`;
  const path = ({ points }: SpeedLine) => points.map(({ x, y }, i) => `${i === 0 ? 'M' : 'L'}${(100 * x).toFixed(2)} ${(100 * y).toFixed(2)}`).join(' ');
  return (
    <div className={styles.speeds} role="img" aria-label={sentence} title={sentence}>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
        <path data-of="ref" d={path(theirs)} />
        <path data-of="me" d={path(me)} />
      </svg>
      {(['me', 'ref'] as const).map((who) => {
        const { label } = who === 'me' ? me : theirs;
        const value = who === 'me' ? mine : other;
        return (
          value !== null && (
            <span key={who} className={styles.lowest} data-of={who} data-above={label.above} style={{ left: percent(label.x), top: percent(label.y) }}>
              {kmh(value)}
            </span>
          )
        );
      })}
      {now !== null && <span className={styles.cursor} style={{ left: percent(now) }} />}
    </div>
  );
}

interface RowProps {
  name: string;
  driving: Driving;
  before: number;
  now: number | null;
  mine: boolean;
  /** Mes gestes ; vide pour l'autre pilote ou sans télémétrie : seul le début du freinage est alors connu. */
  phases: readonly Phase[];
  /** Écrire la vitesse la plus basse sur la ligne, quand il n'y a pas de courbe pour la porter. */
  slowest: boolean;
}

function Row({ name, driving, before, now, mine, phases, slowest }: RowProps) {
  const { brake_m: brake, braking_known: known, min_speed_kmh: lowest, exit_speed_kmh: exit } = driving;
  const braking = !known ? 'freinage inconnu' : brake === null ? 'pas de vrai freinage' : `freinage ${formatNumber(brake)} m avant le point le plus lent`;
  const sentence = `${name} : ${braking}, vitesse la plus basse ${kmh(lowest)}, vitesse de sortie ${kmh(exit)}`;
  return (
    <>
      <span className={styles.name} title={name}>
        {name}
      </span>
      <div className={styles.line} data-mine={mine} role="img" aria-label={sentence} title={sentence}>
        {phases.map((p) => (
          <span key={`${p.kind}${p.from}`} className={styles.phase} data-kind={p.kind} style={{ left: percent(p.from), width: percent(p.to - p.from) }} />
        ))}
        {brake !== null && (
          <span
            className={styles.brake}
            data-measured={phases.length > 0}
            data-late={APEX_AT - beforeApex(brake, before) < LATE_BRAKING}
            style={{ left: percent(beforeApex(brake, before)) }}
          >
            <span>{formatNumber(brake)} m</span>
          </span>
        )}
        {slowest && lowest !== null && <span className={styles.slowest}>{kmh(lowest)}</span>}
        {exit !== null && <span className={styles.exit}>{kmh(exit)}</span>}
        {now !== null && (
          <span className={styles.now} style={{ left: percent(now) }}>
            {mine && <Icon name="car" size={28} />}
          </span>
        )}
      </div>
    </>
  );
}
