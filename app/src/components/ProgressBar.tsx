import { useId } from 'react';
import styles from './ProgressBar.module.css';

export interface ProgressBarProps {
  /** Ce que la barre suit, compréhensible seul (« Analyse en cours · course Oulton Park de 21 h 10 »). */
  label: string;
  /** Ce que l'utilisateur attend, et l'étape quand elle est connue (« Filmage dans iRacing · prête dans 6 min »). */
  detail?: string;
  /** Avancement entre 0 et 1 ; absent quand on ne sait pas l'estimer. */
  value?: number;
}

/** Barre d'avancement : dit toujours ce qu'elle suit. */
export function ProgressBar({ label, detail, value }: ProgressBarProps) {
  const id = useId();
  const known = value !== undefined && Number.isFinite(value);
  const ratio = known ? Math.min(1, Math.max(0, value)) : 0;
  return (
    <div className={styles.root}>
      <div className={styles.text}>
        <span id={id} className={styles.label}>
          {label}
        </span>
        {detail && <span className={styles.detail}>{detail}</span>}
      </div>
      <div
        className={styles.track}
        role="progressbar"
        aria-labelledby={id}
        aria-valuemin={0}
        aria-valuemax={100}
        {...(known ? { 'aria-valuenow': Math.round(ratio * 100) } : {})}
        {...(detail ? { 'aria-valuetext': detail } : {})}
      >
        <div className={styles.fill} data-indeterminate={!known} style={known ? { width: `${ratio * 100}%` } : undefined} />
      </div>
    </div>
  );
}
