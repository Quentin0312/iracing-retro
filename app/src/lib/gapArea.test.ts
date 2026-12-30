import { describe, expect, it } from 'vitest';
import { gapArea } from './gapArea';

/** Une courbe : ses hauteurs à l'écran (0 en haut), un point tous les 10 px ; `null` : pas de point. */
const curve = (...ys: (number | null)[]) => ys.flatMap((y, i) => (y === null ? [] : [{ at: i, x: i * 10, y }]));

describe('l’espace entre deux courbes', () => {
  it('est du temps perdu là où la première passe au-dessus, du temps gagné là où elle passe dessous', () => {
    expect(gapArea(curve(10, 10), curve(30, 20))).toEqual({ loss: 'M0.0 10.0L10.0 10.0L10.0 20.0L0.0 30.0Z', gain: '' });
    expect(gapArea(curve(30, 20), curve(10, 10))).toEqual({ gain: 'M0.0 30.0L10.0 20.0L10.0 10.0L0.0 10.0Z', loss: '' });
  });

  it('change de couleur au croisement', () => {
    expect(gapArea(curve(10, 30), curve(20, 20))).toEqual({ loss: 'M0.0 10.0L5.0 20.0L0.0 20.0Z', gain: 'M10.0 30.0L10.0 20.0L5.0 20.0Z' });
  });

  it('se colore jusqu’au point où les deux se rejoignent, et pas quand elles se confondent', () => {
    expect(gapArea(curve(20, 10), curve(20, 20))).toEqual({ loss: 'M0.0 20.0L10.0 10.0L10.0 20.0L0.0 20.0Z', gain: '' });
    expect(gapArea(curve(20, 20), curve(20, 20))).toEqual({ gain: '', loss: '' });
  });

  it('s’arrête là où il manque un point à l’une des deux', () => {
    expect(gapArea(curve(10, 10, 10), curve(20, null, 20))).toEqual({ gain: '', loss: '' });
    expect(gapArea(curve(10, null, 10), curve(20, 20, 20))).toEqual({ gain: '', loss: '' });
  });
});
