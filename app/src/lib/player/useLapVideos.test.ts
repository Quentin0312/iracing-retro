import { describe, expect, it } from 'vitest';
import { catchUp } from './useLapVideos';

describe('le second film suit le premier', () => {
  it('accélère quand il est en retard, ralentit quand il est en avance', () => {
    expect(catchUp(0)).toBe(1);
    expect(catchUp(0.05)).toBeCloseTo(1.1);
    expect(catchUp(-0.05)).toBeCloseTo(0.9);
    expect(catchUp(0.4)).toBeCloseTo(1.3); // jamais plus : on verrait l'accéléré
  });

  it('saute quand il est trop loin', () => {
    expect([catchUp(0.6), catchUp(-3)]).toEqual([null, null]);
  });
});
