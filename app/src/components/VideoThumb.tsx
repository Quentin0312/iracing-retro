// Vignette d'une carte : une image brute d'une vidéo, sans la lire, et ce qu'on pose dessus. Partagée par les
// cartes de Mes courses et de Mes moments.
import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { Icon } from './Icon';
import styles from './VideoThumb.module.css';

export interface VideoThumbProps {
  /** Vidéo brute (sans overlay) et instant dont l'image sert de vignette, ou une image toute faite (page web) ;
   * `null` : pas encore de vidéo. */
  thumbnail: { src: string; at: number } | null;
  /** En bas à gauche : ce qu'on dit sur l'image (le nombre de moments). */
  badge?: ReactNode;
}

export function VideoThumb({ thumbnail, badge }: VideoThumbProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const near = useNearViewport(ref);
  return (
    <span className={styles.thumb} ref={ref}>
      {thumbnail && near ? (
        <>
          {thumbnail.src.endsWith('.jpg') ? (
            <img className={styles.video} src={thumbnail.src} alt="" />
          ) : (
            // Une image de la vidéo, sans la lire : le navigateur n'en charge que quelques morceaux.
            <video className={styles.video} src={`${thumbnail.src}#t=${thumbnail.at}`} preload="metadata" muted playsInline tabIndex={-1} aria-hidden="true" />
          )}
          <span className={styles.play} aria-hidden="true">
            <Icon name="play" size={14} />
          </span>
        </>
      ) : thumbnail ? null : (
        <span className={styles.noVideo}>Pas encore de vidéo</span>
      )}
      {badge != null && <span className={styles.badge}>{badge}</span>}
    </span>
  );
}

/** La vignette seule, en grand : un clic lance la vidéo. */
export function VideoThumbButton({ thumbnail, badge, label, onPlay }: VideoThumbProps & { thumbnail: NonNullable<VideoThumbProps['thumbnail']>; label: string; onPlay: () => void }) {
  return (
    <button type="button" className={styles.button} aria-label={label} title={label} onClick={onPlay}>
      <VideoThumb thumbnail={thumbnail} badge={badge} />
    </button>
  );
}

/**
 * Vrai dès que l'élément approche de l'écran, et le reste : avec des dizaines de cartes, seules les
 * vignettes visibles chargent leur vidéo, au lieu de toutes à l'ouverture de la page.
 */
function useNearViewport(ref: RefObject<HTMLElement | null>): boolean {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (near || !element) return undefined;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) setNear(true);
    }, { rootMargin: '400px' });
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref, near]);
  return near;
}
