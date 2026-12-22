// Forme et couleur d'un moment, les mêmes partout où il est marqué (frise Mes moments, bandeau du
// lecteur) : triangle vert, je dépasse ; triangle rouge pointe en bas, je suis dépassé ; losange
// rouge, erreur ; triangle gris, place gagnée sur une voiture en difficulté ; carré, départ et arrivée ; losange gris, moment rare ; barre,
// bataille (dans la frise, une barre à la longueur de la bataille).
import type { MomentKind } from '@/lib/race';
import styles from './MomentShape.module.css';

const SHAPE: Record<MomentKind, string> = {
  overtake: 'up',
  passed: 'up',
  overtaken: 'down',
  mistake: 'diamond',
  start: 'square',
  finish: 'square',
  other: 'diamond',
  battle: 'bar',
};

export function MomentShape({ kind }: { kind: MomentKind }) {
  return <span className={styles.shape} data-kind={kind} data-shape={SHAPE[kind]} />;
}
