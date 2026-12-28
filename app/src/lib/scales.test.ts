import { describe, expect, it } from 'vitest';
import { defaultPeriod, filterByPeriod } from './period';
import { linearAxis, nearest, placeGroups, position, positionInGroup, timeAxis, splitSlowLaps } from './scales';

const DAY = 24 * 3600 * 1000;
const end = new Date(2026, 11, 19, 12).getTime(); // samedi 19 décembre 2026, midi
const text = (value: number) => String(value);

describe('linearAxis', () => {
  it('donne des graduations rondes qui englobent les valeurs', () => {
    const axis = linearAxis([0.37, 0.82, 1.21], text);
    expect(axis.ticks.map((t) => t.value)).toEqual([0, 0.5, 1, 1.5]);
    expect(axis.domain).toEqual([0, 1.5]);
  });
  it('va toujours du plus petit au plus grand', () => {
    const axis = linearAxis([1850, 1790, 1905], text);
    expect(axis.domain[0]).toBeLessThan(axis.domain[1]);
    expect(axis.domain[0]).toBeLessThanOrEqual(1790);
    expect(axis.domain[1]).toBeGreaterThanOrEqual(1905);
  });
  it('ouvre un intervalle autour d’une valeur unique ou absente', () => {
    expect(linearAxis([5], text).domain[0]).toBeLessThan(5);
    expect(linearAxis([], text).domain).toEqual([0, 1]);
  });
  it('ne répète jamais un libellé : le pas s’élargit si l’écriture manque de décimales', () => {
    const oneDecimal = (value: number) => value.toFixed(1);
    const labels = linearAxis([92.4, 92.45, 92.52], oneDecimal).ticks.map((t) => t.label);
    expect(new Set(labels).size).toBe(labels.length);
    expect(labels).toEqual(['92.4', '92.5', '92.6']);
  });
  it('ne garde que des entiers quand on le demande', () => {
    const axis = linearAxis([1, 2, 3], text, { integer: true, tickCount: 8 });
    expect(axis.ticks.every((t) => Number.isInteger(t.value))).toBe(true);
  });
});

describe('timeAxis', () => {
  it('semaine : un repère par jour', () => {
    const axis = timeAxis([], 'week', end);
    expect(axis.ticks.map((t) => t.label)).toEqual(['dim. 13', 'lun. 14', 'mar. 15', 'mer. 16', 'jeu. 17', 'ven. 18', 'sam. 19']);
  });
  it('mois : un repère par lundi', () => {
    const axis = timeAxis([], 'month', end);
    expect(axis.ticks.map((t) => t.label)).toEqual(['23 nov.', '30 nov.', '7 déc.', '14 déc.']);
  });
  it('année : un repère par mois, éclairci si la place manque', () => {
    expect(timeAxis([], 'year', end, 12).ticks).toHaveLength(12);
    const thin = timeAxis([], 'year', end, 6).ticks.map((t) => t.label);
    expect(thin).toEqual(['févr.', 'avr.', 'juin', 'août', 'oct.', 'déc.']);
  });
  it('tout : le pas suit la durée couverte par les données', () => {
    const sixWeeks = [end - 42 * DAY, end];
    expect(timeAxis(sixWeeks, 'all', end).ticks[0]?.label).toMatch(/^\d+ (nov|déc)\.$/);
    const twoYears = [end - 700 * DAY, end];
    expect(timeAxis(twoYears, 'all', end, 6).ticks.at(-1)?.label).toBe('janv. 27');
    const domain = timeAxis(sixWeeks, 'all', end).domain;
    expect(domain[0]).toBeLessThan(end - 42 * DAY);
    expect(domain[1]).toBeGreaterThan(end);
  });
});

describe('position et nearest', () => {
  it('place le plus petit en bas : un y plus grand donne un pixel plus haut', () => {
    const bottom = 200;
    const top = 10;
    expect(position(0, [0, 2], [bottom, top])).toBe(200);
    expect(position(2, [0, 2], [bottom, top])).toBe(10);
    expect(position(1, [3, 3], [bottom, top])).toBe(105);
  });
  it('trouve l’abscisse la plus proche', () => {
    expect(nearest([1, 4, 9], 5)).toBe(4);
    expect(nearest([], 5)).toBeNull();
  });
});

describe('numéros en groupes', () => {
  const wide = () => 100;
  const edges = (groups: { label: string; count: number }[], width: number, labelWidth = wide) => placeGroups(groups, width, labelWidth).map((g) => [g.first, g.left, g.right]);

  it('donne à chaque numéro une colonne de même largeur, et compte depuis le début de l’axe', () => {
    expect(edges([{ label: 'a', count: 5 }, { label: 'b', count: 3 }], 800)).toEqual([[1, 0, 500], [6, 500, 800]]);
  });

  it('laisse à un groupe trop court la place de son libellé, les autres se partagent le reste', () => {
    expect(edges([{ label: 'a', count: 1 }, { label: 'b', count: 9 }], 640)).toEqual([[1, 0, 100], [2, 100, 640]]);
    // Un groupe qui tenait tout juste ne tient plus une fois la place rendue : il prend aussi celle de son libellé.
    expect(edges([{ label: 'a', count: 1 }, { label: 'b', count: 2 }, { label: 'c', count: 9 }], 620)).toEqual([[1, 0, 100], [2, 100, 200], [4, 200, 620]]);
  });

  it('garde des colonnes égales quand tous les libellés ne tiennent pas', () => {
    expect(edges([{ label: 'a', count: 1 }, { label: 'b', count: 3 }], 160)).toEqual([[1, 0, 40], [2, 40, 160]]);
    expect(edges([], 160)).toEqual([]);
  });

  it('pose un numéro au milieu de sa colonne', () => {
    const [first, second] = placeGroups([{ label: 'a', count: 5 }, { label: 'b', count: 3 }], 800, wide);
    expect(first && positionInGroup(first, 1)).toBe(50);
    expect(second && positionInGroup(second, 6)).toBe(550);
    expect(second && positionInGroup(second, 8)).toBe(750);
  });
});

describe('période', () => {
  const times = [1, 3, 10, 20, 40, 200, 500].map((d) => end - d * DAY);
  it('filtre sur la période qui se termine à la date donnée', () => {
    expect(filterByPeriod(times, (t) => t, 'week', end)).toHaveLength(2);
    expect(filterByPeriod(times, (t) => t, 'month', end)).toHaveLength(4);
    expect(filterByPeriod(times, (t) => t, 'all', end)).toHaveLength(7);
  });
  it('un mois = 30 jours, même le 31 mars', () => {
    const march31 = new Date(2027, 2, 31, 12).getTime();
    const march1 = new Date(2027, 2, 1, 18).getTime();
    expect(filterByPeriod([march1], (t) => t, 'month', march31)).toHaveLength(1);
  });
  it('choisit par défaut la plus courte période qui montre une tendance', () => {
    expect(defaultPeriod(times, end)).toBe('month');
    expect(defaultPeriod(times.slice(0, 2), end)).toBe('all');
    expect(defaultPeriod([end - DAY, end - 2 * DAY, end - 3 * DAY, end - 4 * DAY], end)).toBe('week');
  });
});

describe('splitSlowLaps', () => {
  const laps = (...times: number[]) => times.map((time) => ({ time }));
  const slowTimes = (...times: number[]) => splitSlowLaps(laps(...times)).slow.map((lap) => lap.time);

  it('sort de l’échelle un tour qui écrase les autres, sans en perdre aucun', () => {
    const { kept, slow } = splitSlowLaps(laps(105.2, 104.9, 105.4, 125.9, 105.6, 107.2));
    expect(slow.map((lap) => lap.time)).toEqual([125.9]);
    expect(kept).toHaveLength(5);
  });

  it('en sort plusieurs, même quand ils tirent la moyenne vers le haut', () => {
    expect(slowTimes(105.2, 104.9, 105.4, 125.9, 118, 111.4, 105.6, 105.3)).toEqual([125.9, 118, 111.4]);
  });

  it('garde un tour à moins de 3 s du tour médian, et des tours peu réguliers', () => {
    expect(slowTimes(105.2, 105.2, 105.3, 108.1)).toEqual([]);
    expect(slowTimes(100, 102, 104, 106, 108, 112)).toEqual([]);
  });

  it('accepte aucun, un ou deux tours', () => {
    expect(slowTimes()).toEqual([]);
    expect(slowTimes(105)).toEqual([]);
    expect(slowTimes(105, 140)).toEqual([]);
  });
});
