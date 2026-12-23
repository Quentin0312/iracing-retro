import { describe, expect, it } from 'vitest';
import { layoutBand, MARK_SIZE, markWidth, momentAt, placeAt, spreadApart, type BandMoment, type BandPlaces } from './momentsBand';
import type { VideoSegment } from './playlist';

const moment = (over: Partial<BandMoment>): BandMoment => ({ id: 'e1', kind: 'overtake', at: 50, start: 45, end: 55, title: 'Je dépasse Keller', label: 'Je dépasse Keller, tour 1', ...over });
const whole: VideoSegment[] = [{ src: 'a.mp4', videoStart: 0, from: 0, to: 100 }];
/** P3 pendant 50 s, puis P5. */
const places: BandPlaces = { start: 0, step: 1, values: Array.from({ length: 101 }, (_, t) => (t < 50 ? 3 : 5)) };

describe('calque Mes moments', () => {
  it('pose chaque moment à l’aplomb de la barre de lecture, à la hauteur de ma place', () => {
    const band = layoutBand([moment({ at: 80 })], places, whole, 1000);
    const lowest = band.rows.find((r) => r.place === 5);
    expect(band.marks).toHaveLength(1);
    expect(band.marks[0]).toMatchObject({ x: 800, y: lowest?.y });
  });

  it('pose un dépassement entre les deux places', () => {
    const band = layoutBand([moment({ place: 4 })], places, whole, 1000);
    expect(band.marks[0]?.y).toBe(band.rows.find((r) => r.place === 4)?.y);
  });

  it('ne garde que mes places de cette course, la dernière toujours écrite', () => {
    const { rows } = layoutBand([], places, whole, 1000);
    expect(rows.map((r) => r.place)).toEqual([3, 4, 5]);
    const long = { ...places, values: Array.from({ length: 20 }, (_, i) => i + 1) };
    const labelled = layoutBand([], long, whole, 1000).rows.filter((r) => r.label);
    expect(labelled.at(-1)?.place).toBe(20);
    labelled.slice(1).forEach((row, i) => expect(row.y - (labelled[i]?.y ?? 0)).toBeGreaterThanOrEqual(11));
  });

  it('réunit les moments du même genre au même instant, et montre côte à côte deux genres différents', () => {
    const same = layoutBand([moment({ id: 'a' }), moment({ id: 'b', at: 50.5 })], places, whole, 1000);
    expect(same.marks.map((m) => m.members.map((x) => x.id))).toEqual([['a', 'b']]);
    const { marks } = layoutBand([moment({ id: 'a' }), moment({ id: 'b', kind: 'mistake' })], places, whole, 1000);
    expect(marks).toHaveLength(2);
    expect((marks[1]?.x ?? 0) - (marks[0]?.x ?? 0)).toBeGreaterThanOrEqual(MARK_SIZE);
  });

  it('empile les batailles qui se chevauchent, et n’écrit un nom que s’il tient', () => {
    const band = layoutBand(
      [
        moment({ id: 'a', kind: 'battle', start: 10, end: 40, opponent: 'Keller' }),
        moment({ id: 'b', kind: 'battle', start: 30, end: 33, opponent: 'Lindqvist' }),
      ],
      places,
      whole,
      1000,
    );
    expect(band.battles.map((b) => b.named)).toEqual([true, false]);
    expect(band.battles[1]?.y).toBeGreaterThan(band.battles[0]?.y ?? 0);
    expect(band.height).toBeGreaterThan(band.graphHeight);
  });

  it('ne montre que ce que montrent les clips', () => {
    const clips: VideoSegment[] = [
      { src: 'a.mp4', videoStart: 0, from: 0, to: 20 },
      { src: 'b.mp4', videoStart: 60, from: 60, to: 80 },
    ];
    const band = layoutBand([moment({ id: 'hors', at: 40 }), moment({ id: 'dedans', at: 70 }), moment({ id: 'duel', kind: 'battle', start: 10, end: 70 })], places, clips, 400);
    expect(band.marks.map((m) => [m.id, m.x])).toEqual([['dedans', 300]]);
    expect(band.battles.map((b) => [b.x, b.width])).toEqual([[100, 100], [200, 100]]);
  });

  it('tient sans aucune place connue', () => {
    const band = layoutBand([moment({})], { start: 0, step: 1, values: [] }, whole, 500);
    expect(band.path).toBe('');
    expect(band.marks).toHaveLength(1);
  });
});

describe('spreadApart', () => {
  it('ne touche pas à ce qui a la place', () => {
    expect(spreadApart([10, 50, 90], [20, 20, 20], 0, 100)).toEqual([10, 50, 90]);
  });

  it('écarte de chaque côté, dans l’ordre et sans sortir', () => {
    expect(spreadApart([50, 50], [20, 20], 0, 100)).toEqual([40, 60]);
    expect(spreadApart([95, 100, 100], [20, 20, 20], 0, 100)).toEqual([60, 80, 100]);
    expect(spreadApart([], [], 0, 100)).toEqual([]);
  });
});

describe('à un instant', () => {
  it('donne ma place, la première ou la dernière connue en dehors', () => {
    expect([-5, 10, 60, 500].map((t) => placeAt(places, t))).toEqual([3, 3, 5, 5]);
    expect(placeAt({ start: 0, step: 1, values: [] }, 3)).toBeNull();
  });

  it('annonce l’action, pas la bataille qui l’entoure : sa barre la montre déjà', () => {
    const battle = moment({ id: 'duel', kind: 'battle', start: 0, end: 90 });
    const pass = moment({ id: 'passe' });
    expect(momentAt([battle, pass], 50)?.id).toBe('passe');
    expect(momentAt([battle, pass], 80)).toBeNull();
  });

  it('élargit une marque qui en réunit plusieurs', () => {
    expect(markWidth(1)).toBe(MARK_SIZE);
    expect(markWidth(4)).toBeGreaterThan(MARK_SIZE);
  });
});
