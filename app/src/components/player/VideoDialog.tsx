// Lecteur vidéo posé par-dessus la page : un clic sur un moment, un passage ou le résumé l'ouvre, il
// démarre tout de suite, et on le ferme (croix, Échap, clic à côté) pour retrouver la page où elle était.
// C'est la boîte de dialogue native du navigateur : le reste de la page est inactif tant qu'elle est ouverte,
// le clavier reste dedans et le focus revient sur le bouton qui l'a ouverte.
import { useEffect, useRef, useState } from 'react';
import type { VideoSeek } from '@/lib/player/usePlayback';
import type { VideoSegment } from '@/lib/player/playlist';
import { Icon } from '../Icon';
import { VideoPlayer } from './VideoPlayer';
import styles from './VideoDialog.module.css';

export interface VideoDialogProps {
  /** Ce que montre la vidéo (« Je dépasse Keller, tour 6 »). */
  title: string;
  /** Une précision sous le titre (« mer. 16 déc., 21 h 40 »). */
  subtitle?: string;
  segments: readonly VideoSegment[];
  onClose: () => void;
}

export function VideoDialog({ title, subtitle, segments, onClose }: VideoDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [, setNow] = useState(0);
  // La lecture démarre à l'ouverture, au début du premier morceau (qui commence déjà avant le moment).
  const first = segments[0]?.from ?? 0;
  const seek: VideoSeek = { t: first, key: 1 };

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    if (!dialog.open) dialog.showModal();
    // Le focus va à la fenêtre, pas à la croix : la barre d'espace met la vidéo en pause au lieu de fermer.
    dialog.focus();
    return () => {
      if (dialog.open) dialog.close();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-label={title}
      onClose={() => {
        // En développement React monte, démonte puis remonte le composant : l'événement « fermé »
        // du premier montage arrive quand la boîte est déjà rouverte, et ne doit rien fermer.
        if (!dialogRef.current?.open) onClose();
      }}
      onClick={(event) => {
        // Un clic sur le fond (hors de la fenêtre) ferme.
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className={styles.window}>
        <header className={styles.header}>
          <div className={styles.heading}>
            <h2 className={styles.title}>{title}</h2>
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          <button type="button" className={styles.close} onClick={onClose} aria-label="Fermer la vidéo">
            <Icon name="close" size={18} />
          </button>
        </header>
        <VideoPlayer label={title} segments={segments} seek={seek} onTime={setNow} empty="Cette vidéo n’est pas sur le disque." />
      </div>
    </dialog>
  );
}
