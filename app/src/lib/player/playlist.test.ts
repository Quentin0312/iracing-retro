import { describe, expect, it } from 'vitest';
import {
  adjacentMoment,
  clipSegments,
  elapsedInRanges,
  formatClock,
  inRanges,
  locatePlaylist,
  momentsInRanges,
  neighbourFrame,
  nextRange,
  playlistDuration,
  playlistPosition,
  playlistTime,
  rangesPlaced,
  segmentFor,
  sessionAfter,
  sessionTime,
  skipInRanges,
  videoSeconds,
  type VideoSegment,
} from './playlist';

describe('vidéo', () => {
  const segments: VideoSegment[] = [
    { src: 'a.mp4', videoStart: 38, from: 40, to: 100 },
    { src: 'b.mp4', videoStart: 370, from: 374, to: 404 },
  ];

  it('un saut au début d’un passage se relit dans ce passage, malgré l’arrondi du navigateur', () => {
    // Ce que rend Chromium après `video.currentTime = x` : la microseconde du dessous.
    const readBack = (x: number) => Math.floor(x * 1e6 - 1e-3) / 1e6;
    const segment: VideoSegment = { src: 'a.mp4', videoStart: 1.258, from: 1.258, to: 1302.258 };
    for (let from = 5; from < 1300; from += 0.37) {
      const range = { from, to: from + 10 };
      expect(inRanges([range], sessionTime(segment, readBack(from - segment.videoStart)))).toBe(true);
    }
  });

  it('avec les moments forts seuls, le temps ne compte que les passages', () => {
    const ranges = [{ from: 10, to: 20 }, { from: 50, to: 55 }];
    expect(elapsedInRanges(ranges, 12)).toBe(2);
    expect(elapsedInRanges(ranges, 30)).toBe(10);
    expect(elapsedInRanges(ranges, Infinity)).toBe(15);
  });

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

describe('le jeu s’est figé pendant la course', () => {
  // La vidéo passe d'une image à la suivante de 55 à 57 s, puis de 380 à 381,5 s.
  const segment: VideoSegment = { src: 'a.mp4', videoStart: 3, from: 10, to: 500, jumps: [{ from: 55, to: 57 }, { from: 380, to: 381.5 }] };
  const segments: VideoSegment[] = [segment, { src: 'b.mp4', videoStart: 500, from: 500, to: 520 }];

  it('chaque instant tombe sur son image, avant et après', () => {
    for (const [t, video] of [[10, 7], [54, 51], [58, 53], [300, 295], [400, 393.5]] as const) {
      expect(videoSeconds(segment, segment.videoStart, t)).toBeCloseTo(video);
      expect(sessionAfter(segment, segment.videoStart, video)).toBeCloseTo(t);
      expect(sessionTime(segment, video)).toBeCloseTo(t, 2);
    }
  });

  it('un instant que la vidéo n’a pas mène à l’image d’après', () => {
    expect(sessionTime(segment, videoSeconds(segment, segment.videoStart, 56))).toBeCloseTo(57, 2);
    expect(sessionAfter(segment, 56, 10)).toBe(67);
  });

  it('la barre de lecture compte les secondes de la vidéo', () => {
    expect(playlistDuration(segments)).toBe(506.5);
    expect(playlistTime(segments, 0, 400)).toBe(386.5);
    expect(locatePlaylist(segments, 386.5)).toEqual({ index: 0, t: 400 });
    expect(locatePlaylist(segments, 490)).toEqual({ index: 1, t: 503.5 });
    expect(rangesPlaced([{ from: 50, to: 60 }], segments)).toEqual([{ start: 40, length: 8 }]);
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

describe('uniquement les moments forts', () => {
  const ranges = [
    { from: 10, to: 40 },
    { from: 100, to: 130 },
  ];

  it('ne garde d’une longue bataille que son passage fort, et oublie les moments sans passage', () => {
    const battle = { id: 'duel', start: 5, at: 110 };
    const pass = { id: 'passe', start: 20, at: 25 };
    const quiet = { id: 'calme', start: 50, at: 60 };
    // La bataille se lance au début de son passage : « précédent » sait où elle est.
    expect(momentsInRanges([battle, pass, quiet], ranges)).toEqual([{ ...battle, start: 100 }, pass]);
  });

  it('dit si un instant en fait partie, et le passage suivant', () => {
    expect(inRanges(ranges, 10)).toBe(true);
    expect(inRanges(ranges, 40)).toBe(false);
    expect(nextRange(ranges, 40)?.from).toBe(100);
    expect(nextRange(ranges, 110)).toBeNull();
  });

  it('recule et avance en ne comptant que les passages', () => {
    expect(skipInRanges(ranges, 20, 5)).toBe(25);
    expect(skipInRanges(ranges, 38, 5)).toBe(103);
    expect(skipInRanges(ranges, 102, -5)).toBe(37);
    expect(skipInRanges(ranges, 12, -5)).toBe(10);
    expect(skipInRanges(ranges, 128, 5)).toBeCloseTo(130, 0);
    expect(skipInRanges(ranges, 128, 5)).toBeLessThan(130);
  });

  it('coupe les morceaux à ce qui se regarde', () => {
    const parts = [
      { src: 'a', videoStart: 0, from: 0, to: 50 },
      { src: 'b', videoStart: 50, from: 50, to: 100 },
      { src: 'c', videoStart: 100, from: 100, to: 120 },
    ];
    expect(clipSegments(parts, { from: 40, to: 90 }).map((s) => [s.src, s.from, s.to])).toEqual([
      ['a', 40, 50],
      ['b', 50, 90],
    ]);
  });
});
