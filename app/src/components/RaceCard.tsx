// Carte d'une course dans « Mes courses » (maquette validée par Quentin le 20/12) : une image brute
// d'un moment fort avec le nombre de moments, le circuit, la voiture, le jour et l'heure, départ et arrivée,
// puis deux chiffres. Un clic n'importe où sur la carte ouvre la course (le bouton s'étend à toute la
// carte) ; seule l'icône i d'un chiffre reste cliquable à part.
import type { ReactNode } from 'react';
import { InfoTip } from './InfoTip';
import { PositionChange } from './Stat';
import { VideoThumb } from './VideoThumb';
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
  return (
    <article className={styles.card}>
      <VideoThumb thumbnail={thumbnail} badge={moments != null ? (moments > 1 ? `${moments} moments` : `${moments} moment`) : undefined} />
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

/** Les cartes de courses d'un groupe, en grille qui s'adapte à la largeur (au moins 320 px par carte, pour que les libellés tiennent sur une ligne). */
export function RaceCardGrid({ children }: { children: ReactNode }) {
  return <div className={styles.grid}>{children}</div>;
}
