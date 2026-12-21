// Carte d'une course dans « Mes courses » (maquette validée par Quentin le 20/12) : une image brute
// d'un moment fort avec le nombre de moments, le circuit, la voiture, le jour et l'heure, départ et arrivée,
// puis deux chiffres. Un clic n'importe où sur la carte ouvre la course (le bouton s'étend à toute la
// carte) ; seule l'icône i d'un chiffre reste cliquable à part.
import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { Icon } from './Icon';
import { InfoTip } from './InfoTip';
import { PositionChange } from './Stat';
import styles from './RaceCard.module.css';

export interface RaceCardProps {
  track: string;
  car: string;
  /** Jour et heure, déjà écrits par lib/format (formatDateTime). */
  when: string;
  start: number | null | undefined;
  finish: number | null | undefined;
  /** Nombre de moments du Résumé ; inconnu : pas de badge. */
  moments: number | null | undefined;
  /** Vidéo brute (sans overlay) et instant dont l'image sert de vignette ; `null` : pas encore de vidéo. */
  thumbnail: { src: string; at: number } | null;
  /** Les deux chiffres sous l'en-tête : libellé sur une ligne et valeur déjà mise en forme. */
  figures: readonly { label: string; value: ReactNode; info?: string }[];
  onOpen: () => void;
}

/** Une course, en carte cliquable. */
export function RaceCard({ track, car, when, start, finish, moments, thumbnail, figures, onOpen }: RaceCardProps) {
  const thumbRef = useRef<HTMLSpanElement>(null);
  const near = useNearViewport(thumbRef);
  return (
    <article className={styles.card}>
      <span className={styles.thumb} ref={thumbRef}>
        {thumbnail && near ? (
          <>
            {/* Une image de la vidéo, sans la lire : le navigateur n'en charge que quelques morceaux. */}
            <video className={styles.video} src={`${thumbnail.src}#t=${thumbnail.at}`} preload="metadata" muted playsInline tabIndex={-1} aria-hidden="true" />
            <span className={styles.play} aria-hidden="true">
              <Icon name="play" size={14} />
            </span>
          </>
        ) : thumbnail ? null : (
          <span className={styles.noVideo}>Pas encore de vidéo</span>
        )}
        {moments != null && <span className={styles.moments}>{moments > 1 ? `${moments} moments` : `${moments} moment`}</span>}
      </span>
      <span className={styles.body}>
        <span className={styles.head}>
          <span className={styles.titles}>
            <button type="button" className={styles.open} onClick={onOpen} aria-label={`Ouvrir la course ${track}, ${when}`}>
              <span className={styles.track}>{track}</span>
            </button>
            <span className={styles.car}>{car}</span>
            <span className={styles.when}>{when}</span>
          </span>
          <span className={styles.positions}>
            <PositionChange start={start} finish={finish} />
          </span>
        </span>
        <span className={styles.figures}>
          {figures.map((figure) => (
            <span key={figure.label} className={styles.figure}>
              <span className={styles.figureLabel}>{figure.label}</span>
              <span className={styles.figureValue}>
                {figure.value}
                {/* À côté de la valeur : le libellé garde toute la largeur pour tenir sur une ligne. */}
                {figure.info && (
                  <span className={styles.info}>
                    <InfoTip text={figure.info} />
                  </span>
                )}
              </span>
            </span>
          ))}
        </span>
      </span>
    </article>
  );
}

/**
 * Vrai dès que l'élément approche de l'écran, et le reste : avec des dizaines de courses, seules les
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

/** Les cartes de courses d'un groupe, en grille qui s'adapte à la largeur (au moins 320 px par carte, pour que les libellés tiennent sur une ligne). */
export function RaceCardGrid({ children }: { children: ReactNode }) {
  return <div className={styles.grid}>{children}</div>;
}
