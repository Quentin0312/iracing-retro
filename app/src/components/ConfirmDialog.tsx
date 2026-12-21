import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Button, Checkbox, TextField } from './Controls';
import styles from './ConfirmDialog.module.css';

export interface ConfirmDialogProps {
  /** Ce que l'on va faire, à l'affirmatif (« Analyser cette course »). */
  title: string;
  /** Ce qui va se passer, en une phrase courte au plus (jamais de pavé) ; rien si le titre suffit. */
  children?: ReactNode;
  /** Libellé du bouton qui confirme (« Analyser »). */
  confirmLabel: string;
  /** Case de choix proposée dans la fenêtre (« Éteindre le PC à la fin ») ; décochée à chaque ouverture. Absente : pas de case. */
  option?: string;
  /**
   * Question à laquelle il faut répondre avant de confirmer, pour une action qu'on ne peut pas défaire
   * (comme sur GitHub, où l'on tape le nom du dépôt) : le bouton reste grisé tant que `accepts` refuse la réponse.
   */
  challenge?: { question: string; accepts: (answer: string) => boolean };
  /** `answer` : la réponse tapée à `challenge` (vide sans question). */
  onConfirm: (option: boolean, answer: string) => void;
  onCancel: () => void;
}

/** Fenêtre de confirmation, avec un choix ou une question au besoin : Échap ou « Annuler » la ferme sans rien faire. */
export function ConfirmDialog({ title, children, confirmLabel, option, challenge, onConfirm, onCancel }: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [checked, setChecked] = useState(false);
  const [answer, setAnswer] = useState('');
  const allowed = !challenge || challenge.accepts(answer);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog ref={ref} className={styles.dialog} aria-labelledby="confirm-title" onCancel={onCancel}>
      <h2 id="confirm-title" className={styles.title}>
        {title}
      </h2>
      {children && <p className={styles.text}>{children}</p>}
      {option && <Checkbox label={option} checked={checked} onChange={setChecked} />}
      {challenge && <TextField label={challenge.question} value={answer} onChange={setAnswer} />}
      <div className={styles.actions}>
        <Button onClick={onCancel}>Annuler</Button>
        <Button variant="primary" disabled={!allowed} onClick={() => onConfirm(checked, answer)}>
          {confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}
