// Forme et couleur d'un moment, les mêmes partout où il est marqué (frise Mes moments, bandeau du
// lecteur) : triangle vert, je dépasse ; triangle rouge pointe en bas, je suis dépassé ; losange
// rouge, erreur ; triangle gris, place gagnée sur une voiture en difficulté ; carré, départ et arrivée ; losange gris, moment rare.
import type { MomentKind } from '@/lib/race';
import styles from './MomentShape.module.css';

const SHAPE: Record<Exclude<MomentKind, 'battle'>, string> = {
  overtake: 'up',
  passed: 'up',
  overtaken: 'down',
  mistake: 'diamond',
  start: 'square',
  finish: 'square',
  other: 'diamond',
};

export function MomentShape({ kind }: { kind: MomentKind }) {
  if (kind === 'battle') return null;
  return <span className={styles.shape} data-kind={kind} data-shape={SHAPE[kind]} />;
}
