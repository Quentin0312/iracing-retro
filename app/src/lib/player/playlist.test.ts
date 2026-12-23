import { describe, expect, it } from 'vitest';
import {
  adjacentMoment,
  formatClock,
  locatePlaylist,
  neighbourFrame,
  playlistDuration,
  playlistPosition,
  playlistTime,
  segmentFor,
  type VideoSegment,
} from './playlist';

describe('vidéo', () => {
  const segments: VideoSegment[] = [
    { src: 'a.mp4', videoStart: 38, from: 40, to: 100 },
    { src: 'b.mp4', videoStart: 370, from: 374, to: 404 },
  ];

  it('enchaîne les clips du résumé sur une seule ligne de temps', () => {
    expect(playlistDuration(segments)).toBe(90);
    expect(playlistTime(segments, 1, 384)).toBe(70);
    expect(locatePlaylist(segments, 70)).toEqual({ index: 1, t: 384 });
    expect(locatePlaylist(segments, 10)).toEqual({ index: 0, t: 50 });
  });

  it('place un instant de la course sur la ligne de temps de la vidéo, s’il y est montré', () => {
    expect(playlistPosition(segments, 50)).toBe(10);
    expect(playlistPosition(segments, 384)).toBe(70);
    expect(playlistPosition(segments, 200)).toBeNull();
  });

  it('trouve le clip qui montre un instant, sinon le suivant', () => {
    expect(segmentFor(segments, 50)).toBe(0);
    expect(segmentFor(segments, 200)).toBe(1);
    expect(segmentFor(segments, 900)).toBe(1);
    expect(segmentFor([], 10)).toBeNull();
  });

  it('écrit l’heure de la vidéo', () => {
    expect(formatClock(65.4)).toBe('1:05');
    expect(formatClock(760)).toBe('12:40');
  });
});

describe('lecteur : image par image et moments voisins', () => {
  it('avance et recule d’une image à 60 i/s, sans dériver', () => {
    let t = 2;
    for (let k = 0; k < 120; k++) t = neighbourFrame(t, 1);
    expect(Math.floor(t * 60)).toBe(240);
    for (let k = 0; k < 120; k++) t = neighbourFrame(t, -1);
    expect(Math.floor(t * 60)).toBe(120);
  });

  const segments = [
    { src: 'a', videoStart: 0, from: 10, to: 30 },
    { src: 'a', videoStart: 0, from: 100, to: 130 },
  ];
  const items = [
    { id: 'c', at: 120, start: 118 },
    { id: 'hors', at: 60, start: 58 },
    { id: 'a', at: 16, start: 15 },
    { id: 'b', at: 105, start: 104 },
  ];
  const go = (position: number, direction: -1 | 1) => adjacentMoment(items, segments, position, direction)?.id ?? null;

  it('saute les moments que la vidéo ne montre pas', () => {
    expect(go(0, 1)).toBe('a');
    expect(go(4, 1)).toBe('b');   // une seconde avant « a », où son clic a mené
    expect(go(23, 1)).toBe('c');
    expect(go(37, 1)).toBeNull();
  });

  it('« précédent » relance le moment dépassé, puis remonte au précédent', () => {
    expect(go(30, -1)).toBe('b');
    expect(go(23, -1)).toBe('a');
    expect(go(4, -1)).toBeNull();
  });
});
