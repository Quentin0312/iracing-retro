import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Button, Checkbox } from './Controls';
import styles from './ConfirmDialog.module.css';

export interface ConfirmDialogProps {
  /** Ce que l'on va faire, à l'affirmatif (« Analyser cette course »). */
  title: string;
  /** Ce qui va se passer, en une phrase. */
  children: ReactNode;
  /** Libellé du bouton qui confirme (« Analyser »). */
  confirmLabel: string;
  /** Case de choix proposée dans la fenêtre (« Éteindre le PC à la fin ») ; décochée à chaque ouverture. Absente : pas de case. */
  option?: string;
  onConfirm: (option: boolean) => void;
  onCancel: () => void;
}

/** Fenêtre de confirmation, avec un choix au besoin : Échap ou « Annuler » la ferme sans rien faire. */
export function ConfirmDialog({ title, children, confirmLabel, option, onConfirm, onCancel }: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [checked, setChecked] = useState(false);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog ref={ref} className={styles.dialog} aria-labelledby="confirm-title" onCancel={onCancel}>
      <h2 id="confirm-title" className={styles.title}>
        {title}
      </h2>
      <p className={styles.text}>{children}</p>
      {option && <Checkbox label={option} checked={checked} onChange={setChecked} />}
      <div className={styles.actions}>
        <Button onClick={onCancel}>Annuler</Button>
        <Button variant="primary" onClick={() => onConfirm(checked)}>
          {confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}
