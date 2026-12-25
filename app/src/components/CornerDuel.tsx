// Un virage, deux pilotes : ma ligne et celle d'un pilote plus rapide, calées sur le même endroit de la piste.
// Le début du freinage, la vitesse la plus basse, la vitesse de sortie ; dessous, le temps que je perds ou gagne
// à l'entrée et à la sortie, toujours ensemble : une entrée gagnée qui coûte la sortie se voit.
import type { CSSProperties } from 'react';
import { formatGap, formatNumber } from '@/lib/format';
import { APEX_AT, beforeApex, shownBefore, writtenGaps, type DuelDriving, type DuelSpan } from '@/lib/duel';
import { SAME_GAP_S } from '@/lib/raceLaps';
import { Icon } from './Icon';
import { GapText } from './Stat';
import styles from './CornerDuel.module.css';

export interface CornerDuelProps {
  corner: DuelSpan & { loss_s: number | null; entry_loss_s: number | null; exit_loss_s: number | null; me: DuelDriving; ref: DuelDriving };
  /** Nom de l'autre pilote. */
  name: string;
  /** Longueur du circuit, en mètres. */
  trackM: number;
  /** Où je suis sur la ligne, de 0 à 1, pendant la vidéo ; `null` hors du virage. */
  now?: number | null;
  /** Posé sur une vidéo : il garde sa marge. */
  overlay?: boolean;
}

/** Freinage si proche du point le plus lent que sa distance passerait sous la vitesse : elle s'écrit à gauche du trait. */
const LATE_BRAKING = 0.2;

const percent = (x: number) => `${(100 * x).toFixed(2)}%`;

export function CornerDuel({ corner, name, trackM, now = null, overlay = false }: CornerDuelProps) {
  const before = shownBefore(corner, trackM);
  const gaps = writtenGaps(corner);
  const brakes = [corner.me.brake_m, corner.ref.brake_m].filter((m): m is number => m !== null);
  const rows = [
    { id: 'me', name: 'Moi', driving: corner.me },
    { id: 'ref', name, driving: corner.ref },
  ];
  return (
    <div className={styles.duel} data-overlay={overlay} style={{ '--apex': percent(APEX_AT) } as CSSProperties}>
      {/* Ce que sont les nombres, une fois pour les deux pilotes, à l'aplomb des leurs. */}
      <div className={styles.head}>
        {brakes.length > 0 && (
          <span className={styles.brakeHead} style={{ left: percent(beforeApex(Math.max(...brakes), before)) }} title="Début du freinage, en mètres avant le point le plus lent">
            Freinage
          </span>
        )}
        <span className={styles.slowestHead} title="Vitesse la plus basse">
          Point lent
        </span>
        <span className={styles.exitHead} title="Vitesse au bout de la ligne droite">
          Sortie
        </span>
      </div>
      {rows.map((row) => (
        <Row key={row.id} name={row.name} driving={row.driving} before={before} now={now} mine={row.id === 'me'} />
      ))}
      <div className={styles.gaps}>
        <span title={`À l’entrée, jusqu’au point le plus lent : ${formatGap(gaps.entry)}`}>
          <GapText seconds={gaps.entry} from={SAME_GAP_S} />
        </span>
        <span title={`À la sortie, jusqu’au bout de la ligne droite : ${formatGap(gaps.exit)}`}>
          <GapText seconds={gaps.exit} from={SAME_GAP_S} />
        </span>
      </div>
    </div>
  );
}

function Row({ name, driving, before, now, mine }: { name: string; driving: DuelDriving; before: number; now: number | null; mine: boolean }) {
  const { brake_m: brake, braking_known: known, min_speed_kmh: slowest, exit_speed_kmh: exit } = driving;
  const speed = (value: number | null) => (value === null ? 'inconnue' : `${formatNumber(value)} km/h`);
  const sentence = `${name} : ${!known ? 'freinage inconnu' : brake === null ? 'pas de vrai freinage' : `freinage ${formatNumber(brake)} m avant le point le plus lent`}, vitesse la plus basse ${speed(slowest)}, vitesse de sortie ${speed(exit)}`;
  return (
    <>
      <span className={styles.name} title={name}>
        {name}
      </span>
      <div className={styles.line} data-mine={mine} role="img" aria-label={sentence} title={sentence}>
        {brake !== null && (
          <span className={styles.brake} data-late={APEX_AT - beforeApex(brake, before) < LATE_BRAKING} style={{ left: percent(beforeApex(brake, before)) }}>
            <span>{formatNumber(brake)} m</span>
          </span>
        )}
        {slowest !== null && <span className={styles.slowest}>{formatNumber(slowest)} km/h</span>}
        {exit !== null && <span className={styles.exit}>{formatNumber(exit)} km/h</span>}
        {now !== null && (
          <span className={styles.now} style={{ left: percent(now) }}>
            {mine && <Icon name="car" size={28} />}
          </span>
        )}
      </div>
    </>
  );
}
