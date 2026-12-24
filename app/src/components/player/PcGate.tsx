// À la place de l'image quand la vidéo est sur le PC fixe et qu'il dort : un bouton l'allume, l'anneau autour dit où
// il en est. Le reste du lecteur (carte, classement, mes moments) marche sans lui.
import { useState } from 'react';
import { canWake, type PcStatus } from '@/lib/pc';
import { Icon } from '../Icon';
import styles from './PcGate.module.css';

export interface PcGateProps {
  status: PcStatus;
  onWake: () => void;
}

const TEXTS: Record<Exclude<PcStatus['state'], 'on' | 'waking'>, string> = {
  off: 'Allumer le PC',
  failed: 'Le PC ne s’est pas allumé',
  stopping: 'Le PC s’éteint',
  unreachable: 'Pas de connexion',
};

export function PcGate({ status, onWake }: PcGateProps) {
  const waking = status.state === 'waking' || status.state === 'on';
  // L'anneau part de l'attente annoncée au début : il avance avec ce qu'il en reste.
  const [total, setTotal] = useState<number | null>(null);
  if (waking && status.etaS !== null && (total === null || status.etaS > total)) setTotal(status.etaS);
  if (!waking && total !== null) setTotal(null);
  const done = waking && total && status.etaS !== null ? 1 - status.etaS / total : null;
  const text = waking ? (status.etaS === null ? '' : `${Math.ceil(status.etaS)} s`) : !status.relayOnline && status.state !== 'unreachable' ? 'L’ESP32 ne répond pas' : TEXTS[status.state as keyof typeof TEXTS];
  return (
    <div className={styles.root} data-state={status.state}>
      <button
        type="button"
        className={styles.power}
        disabled={!canWake(status)}
        aria-label={waking ? 'Le PC s’allume' : status.state === 'failed' ? 'Réessayer' : 'Allumer le PC'}
        data-waking={waking}
        data-known={done !== null}
        style={{ '--done': `${(done ?? 0.25) * 360}deg` } as React.CSSProperties}
        onClick={onWake}
      >
        <Icon name={status.state === 'failed' ? 'retry' : 'power'} size={34} />
      </button>
      <span className={styles.text} role="status">
        {text}
      </span>
    </div>
  );
}
