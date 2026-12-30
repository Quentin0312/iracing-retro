import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- données de test, hors de src/
import fixture from '../../tests/visual/fixtures/race.json';
import { lapShown, raceCarsAt, raceChapters, raceHighlights, raceMoments, racePlaceAt, racePlaces, raceSegments } from './racePlayer';

/** La course d'Oulton Park des tests visuels (noms inventés), sans vidéo. */
const race = fixture as unknown as RaceViewDoc;
const withVideos = (videos: Partial<RaceViewDoc['videos']>): RaceViewDoc => ({ ...race, videos: { ...race.videos, full: [], summary: [], ...videos } });
const src = (path: string) => `/media/${path}`;
const part = { path: 'a.mp4', video_start_s: 0, video_end_s: null };
const clip = { path: 'c01.mp4', video_start_s: 100, start_s: 104, end_s: 130 } as RaceViewDoc['videos']['summary'][number];

describe('ce que lit le lecteur', () => {
  it('commence juste avant le départ, pas à l’attente sur la grille', () => {
    const [segment] = raceSegments(withVideos({ full: [part] }), src);
    const start = race.race.start_s ?? 0;
    expect(segment?.src).toBe('/media/a.mp4');
    expect(segment?.from).toBeLessThan(start);
    expect(segment?.from).toBeGreaterThan(start - 15);
  });

  it('prend les clips quand la course entière n’a pas été filmée, sans moments forts à part', () => {
    const clips = withVideos({ summary: [clip] });
    expect(raceSegments(clips, src)).toEqual([{ src: '/media/c01.mp4', videoStart: 100, from: 104, to: 130 }]);
    expect(raceHighlights(clips, raceSegments(clips, src))).toEqual([]);
    const full = withVideos({ full: [part] });
    expect(raceHighlights(full, raceSegments(full, src))).toHaveLength(race.videos.highlights.length);
  });

  it('oublie un moment fort tombé dans un trou de la capture', () => {
    const cut = withVideos({ full: [{ ...part, video_end_s: 380 }, { path: 'b.mp4', video_start_s: 500, video_end_s: null }] });
    // 378–386 s coupé à 380 s, et 487–504 s ramené à ce que montre le second fichier.
    expect(raceHighlights(cut, raceSegments(cut, src)).slice(1, 3)).toEqual([
      { from: expect.closeTo(378.1, 1) as number, to: 380 },
      { from: 500, to: expect.closeTo(504.5, 0) as number },
    ]);
  });

  it('sait où le jeu s’est figé pendant la course', () => {
    const [segment] = raceSegments(withVideos({ full: [part], time_jumps: [{ from_s: 55, to_s: 57 }] }), src);
    expect(segment?.jumps).toEqual([{ from: 55, to: 57 }]);
    expect(raceSegments(withVideos({ full: [part] }), src)[0]).not.toHaveProperty('jumps');
  });

  it('ne lance un tour que si la vidéo en montre quelque chose', () => {
    const clips = raceSegments(withVideos({ summary: [clip] }), src);
    expect([{ start_s: 20, end_s: 110 }, { start_s: 110, end_s: 200 }, { start_s: 130, end_s: 240 }, { start_s: null, end_s: null }].map((lap) => lapShown(lap, clips))).toEqual([true, true, false, false]);
    expect(race.laps.every((lap) => lapShown(lap, raceSegments(withVideos({}), src)))).toBe(true);
  });

  it('parcourt la course sans image quand il n’y a aucune vidéo', () => {
    const segments = raceSegments(withVideos({}), src);
    expect(segments).toHaveLength(1);
    expect(segments[0]?.src).toBeNull();
  });
});

describe('ce que montrent les calques', () => {
  it('nomme chaque tour', () => {
    expect(raceChapters(race.laps)[0]?.label).toBe('Tour 1');
  });

  it('range mes moments dans l’ordre, sans les conséquences d’un autre', () => {
    const moments = raceMoments(race.moments, race.laps);
    const consequences = race.moments.filter((m) => m.part_of != null).map((m) => m.id);
    expect(moments.some((m) => consequences.includes(m.id))).toBe(false);
    expect(moments.map((m) => m.at)).toEqual([...moments.map((m) => m.at)].sort((a, b) => a - b));
    expect(moments.find((m) => m.kind === 'overtake')?.label).toMatch(/, tour \d+$/);
  });

  it('pose un dépassement entre deux places, un départ ou une erreur sur la courbe', () => {
    const moments = raceMoments(race.moments, race.laps);
    expect(moments.find((m) => m.kind === 'overtake')?.place).toBe(2.5);
    expect(moments.filter((m) => m.kind === 'start' || m.kind === 'mistake').every((m) => m.place === undefined)).toBe(true);
  });

  it('donne ma place, mes voisins et le tour en cours', () => {
    const start = race.race.start_s ?? 0;
    const before = racePlaceAt(race, start - 3);
    expect(before.lap).toBeNull(); // pas encore parti
    const now = racePlaceAt(race, start + 20);
    expect(now.lap).toBe(1);
    expect(now.ahead?.position).toBe((now.me ?? 0) - 1);
    expect(now.behind?.position).toBe((now.me ?? 0) + 1);
    expect(racePlaces(race).values).toHaveLength(race.timeline.position.length);
  });

  it('compte mon dernier tour, même inachevé', () => {
    const last = race.laps.at(-1);
    expect(last?.n).toBe(6);   // accidenté dans le septième
    expect(racePlaceAt(race, (last?.end_s ?? 0) + 20).lap).toBe(7);
  });

  it('donne sa vraie place à un voisin quand une voiture entre nous a quitté la course', () => {
    const { timeline } = race;
    const left = { ...race, timeline: { ...timeline, ahead_position: timeline.position.map((p) => (p == null ? null : p - 2)) } };
    const now = racePlaceAt(left, (race.race.start_s ?? 0) + 20);
    expect(now.ahead?.position).toBe((now.me ?? 0) - 2);
    expect(now.behind?.position).toBe((now.me ?? 0) + 1);
  });

  it('pose ma voiture sur la carte, une seule fois', () => {
    const cars = raceCarsAt(race, (race.race.start_s ?? 0) + 20);
    expect(cars.filter((c) => c.me).map((c) => c.name)).toEqual(['Moi']);
  });
});
