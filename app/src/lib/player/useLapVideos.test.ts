import { describe, expect, it } from 'vitest';
import { catchUp, placeIn } from './useLapVideos';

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

  it('attend sur la dernière image tant que le jeu y était figé', () => {
    const film = { src: 'a.mp4', videoStart: 100, from: 100, to: 160, jumps: [{ from: 120, to: 123 }] };
    expect(placeIn(film, 160, 110)).toEqual({ target: 110, rolling: true });
    expect([120.1, 122.9].map((t) => placeIn(film, 160, t))).toEqual([{ target: 120, rolling: false }, { target: 120, rolling: false }]);
    expect(placeIn(film, 160, 123)).toEqual({ target: 123, rolling: true });
    expect(placeIn(film, 160, 90)).toEqual({ target: 100, rolling: false });
    expect(placeIn(film, 160, 170).rolling).toBe(false);
  });
});
