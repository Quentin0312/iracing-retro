// Le classement autour de moi, posé sur la vidéo comme à la télé : le tour, la voiture devant, moi, la voiture
// derrière, chacune avec son écart au chrono, en secondes.
import { useEffect, useRef, useState } from 'react';
import { formatNumber, formatPosition } from '@/lib/format';
import styles from './RaceTower.module.css';

/** Une ligne du classement autour de moi ; l'écart est vide pour moi. */
export interface TowerRow {
  position: number;
  name: string;
  gap?: number | null;
}

export interface RaceTowerProps {
  me: TowerRow | null;
  ahead?: TowerRow | null;
  behind?: TowerRow | null;
  /** Le tour en cours et le nombre de tours de la course. */
  lap?: { n: number; total: number } | null;
}

export function RaceTower({ me, ahead = null, behind = null, lap = null }: RaceTowerProps) {
  // Quand ma place change, les lignes coulissent (vers le bas si je gagne une place, vers le haut
  // si j'en perds) au lieu de sauter d'un coup. `turn` relance l'animation à chaque changement.
  const place = me?.position ?? null;
  const previous = useRef(place);
  const [slide, setSlide] = useState<{ dir: 'up' | 'down'; turn: number } | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = place;
    if (before === null || place === null || before === place) return;
    setSlide((s) => ({ dir: place < before ? 'down' : 'up', turn: (s?.turn ?? 0) + 1 }));
  }, [place]);
  if (!me && !lap) return null;
  return (
    <div className={styles.tower}>
      {lap && (
        <div className={styles.lap}>
          Tour {lap.n} / {lap.total}
        </div>
      )}
      <div key={slide?.turn ?? 0} className={styles.rows} data-slide={slide?.dir}>
        {[ahead, me, behind].map((row) =>
          row ? (
            <div key={`${row.position}-${row.name}`} className={styles.row} data-me={row === me}>
              <span className={styles.position}>{formatPosition(row.position)}</span>
              <span className={styles.name}>{row.name}</span>
              <span className={styles.gap}>{row.gap != null ? formatNumber(row.gap, 2) : ''}</span>
            </div>
          ) : null,
        )}
      </div>
    </div>
  );
}
