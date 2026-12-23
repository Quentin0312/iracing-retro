// Habillage de la vidéo, dessiné par l'appli (les vidéos restent sans overlay incrusté) : le classement
// autour de moi, le tour, le moment en cours.
import { useEffect, useRef, useState } from 'react';
import styles from './VideoOverlay.module.css';

/** Une ligne du classement autour de moi : place, nom, écart au chrono (vide pour moi). */
export interface OverlayRow {
  position: string;
  name: string;
  gap?: string;
}

export interface VideoOverlayProps {
  /** En haut à gauche, comme à la télé : la voiture devant, moi, la voiture derrière. */
  ahead?: OverlayRow | null;
  me?: OverlayRow | null;
  behind?: OverlayRow | null;
  /** En haut à droite : le tour (« Tour 7 / 15 »). */
  lap?: { value: string; total?: string } | null;
  /** En bas à gauche : le moment en cours. */
  moment?: string | null;
}

export function VideoOverlay({ ahead, me, behind, lap, moment }: VideoOverlayProps) {
  const rows = [
    ahead ? { ...ahead, kind: 'other' } : null,
    me ? { ...me, kind: 'me' } : null,
    behind ? { ...behind, kind: 'other' } : null,
  ].filter((row) => row !== null);
  // Quand ma place change, les lignes coulissent (vers le bas si je gagne une place, vers le haut
  // si j'en perds) au lieu de sauter d'un coup. `turn` relance l'animation à chaque changement.
  const place = me ? Number.parseInt(me.position.replace(/\D/g, ''), 10) : Number.NaN;
  const previous = useRef(place);
  const [slide, setSlide] = useState<{ dir: 'up' | 'down'; turn: number } | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = place;
    if (Number.isNaN(before) || Number.isNaN(place) || before === place) return;
    setSlide((s) => ({ dir: place < before ? 'down' : 'up', turn: (s?.turn ?? 0) + 1 }));
  }, [place]);
  return (
    <>
      {rows.length > 0 && (
        <div key={slide?.turn ?? 0} className={`${styles.panel} ${styles.tower}`} data-slide={slide?.dir}>
          {rows.map((row) => (
            <div key={`${row.position}-${row.name}`} className={styles.towerRow} data-me={row.kind === 'me'}>
              <span className={styles.towerPos}>{row.position}</span>
              <span className={styles.towerName}>{row.name}</span>
              <span className={styles.towerGap}>{row.gap ?? ''}</span>
            </div>
          ))}
        </div>
      )}
      {lap && (
        <div className={`${styles.panel} ${styles.topRight}`}>
          <span className={styles.strong}>{lap.value}</span>
          {lap.total && <span className={styles.small}>{`\u00a0/ ${lap.total}`}</span>}
        </div>
      )}
      {moment && <div className={`${styles.panel} ${styles.bottomLeft}`}>{moment}</div>}
    </>
  );
}
