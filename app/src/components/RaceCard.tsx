// Carte d'une course dans « Mes courses » (maquette validée par Quentin le 20/12) : une image brute
// d'un moment fort avec le nombre de moments, le circuit, la voiture, le jour et l'heure, départ et arrivée,
// et mon meilleur tour, avec le même logo que dans Une course et La semaine. Un clic n'importe où sur la
// carte ouvre la course (le bouton s'étend à toute la carte).
import type { ReactNode } from 'react';
import { Fact, Facts } from './Facts';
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
  /** Mon meilleur tour, déjà écrit par lib/format, et ce qui se lit au survol (l'écart) ; `null` : aucun tour chronométré. */
  bestLap: { time: string; detail: string } | null;
  onOpen: () => void;
}

/** Une course, en carte cliquable. */
export function RaceCard({ track, car, when, start, finish, moments, thumbnail, bestLap, onOpen }: RaceCardProps) {
  return (
    <article className={styles.card}>
      <VideoThumb thumbnail={thumbnail} badge={moments != null ? (moments > 1 ? `${moments} moments` : `${moments} moment`) : undefined} />
      <div className={styles.body}>
        <div className={styles.titles}>
          <button type="button" className={styles.open} onClick={onOpen} aria-label={`Ouvrir la course ${track}, ${when}`}>
            <span className={styles.track}>{track}</span>
          </button>
          <span className={styles.car}>{car}</span>
          <span className={styles.when}>{when}</span>
        </div>
        <div className={styles.results}>
          <span className={styles.positions}>
            <PositionChange start={start} finish={finish} />
          </span>
          {bestLap && (
            // Au-dessus du bouton pour que le survol réponde ; le clic ouvre la course, comme partout sur la carte.
            <div className={styles.bestLap} onClick={onOpen}>
              <Facts label="Ma course">
                <Fact icon="clock" tone="best-lap" name="Mon meilleur tour" detail={bestLap.detail}>
                  {bestLap.time}
                </Fact>
              </Facts>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}

/** Les cartes de courses d'un groupe, en grille qui s'adapte à la largeur (au moins 320 px par carte). */
export function RaceCardGrid({ children }: { children: ReactNode }) {
  return <div className={styles.grid}>{children}</div>;
}
