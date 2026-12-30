import { describe, expect, it } from 'vitest';
import {
  formatWindTo,
  formatTemperature,
  formatWindSpeed,
  formatDate,
  formatDateTime,
  trackLabel,
  formatGap,
  formatGapNumber,
  formatLapTime,
  formatNumber,
  formatPosition,
  formatSeconds,
  formatSectorTime,
  formatTime,
  gapTone,
  MISSING,
} from './format';

describe('formatLapTime', () => {
  it('écrit un chrono en minutes:secondes.millièmes', () => {
    expect(formatLapTime(91.842)).toBe('1:31.842');
    expect(formatLapTime(59.9996)).toBe('1:00.000');
    expect(formatLapTime(125.04, 2)).toBe('2:05.04');
    expect(formatLapTime(9.5, 1)).toBe('0:09.5');
    expect(formatLapTime(105, 0)).toBe('1:45');
    expect(formatLapTime(64.6, 0)).toBe('1:05');
  });
  it('rend un tiret quand la valeur manque', () => {
    expect(formatLapTime(null)).toBe(MISSING);
    expect(formatLapTime(Number.NaN)).toBe(MISSING);
  });
});

describe('formatGap', () => {
  it('dit le sens en mots, jamais avec un signe', () => {
    expect(formatGap(0.372)).toBe('+0,37\u00a0s');
    expect(formatGap(-0.2)).toBe('\u22120,20\u00a0s');
    expect(formatGap(1)).toBe('+1,00\u00a0s');
    expect(formatGap(-2.5, 1)).toBe('\u22122,5\u00a0s');
    expect(formatGap(0.004)).toBe('0,00\u00a0s');
    expect(formatGap(undefined)).toBe(MISSING);
  });
  it('s’écrit aussi sans unité, au dixième, sur un graphique déjà gradué en temps', () => {
    expect(formatGapNumber(3.62)).toBe('+3,6');
    expect(formatGapNumber(-3.12)).toBe('\u22123,1');
    expect(formatGapNumber(-0.04)).toBe('0,0');
    expect(formatGapNumber(null)).toBe(MISSING);
  });
  it('donne la couleur qui va avec', () => {
    expect(gapTone(0.37)).toBe('loss');
    expect(gapTone(-0.2)).toBe('gain');
    expect(gapTone(0.001)).toBe('neutral');
    expect(gapTone(null)).toBe('neutral');
  });
});

describe('autres formats', () => {
  it('écrit les nombres à la française', () => {
    expect(formatNumber(1843)).toBe('1\u202f843');
    expect(formatNumber(3.456, 2)).toBe('3,46');
    expect(formatSeconds(-0.6, 1)).toBe('0,6\u00a0s');
    expect(formatPosition(5)).toBe('P5');
    expect(formatPosition(null)).toBe(MISSING);
  });
  it('écrit les dates et heures courtes', () => {
    const date = new Date(2026, 11, 14, 21, 40);
    expect(formatDate(date)).toBe('14 déc.');
    expect(formatDate(date, 'weekday-day')).toBe('lun. 14');
    expect(formatDate(date, 'month-year')).toBe('déc. 26');
    expect(formatTime(date)).toBe('21\u00a0h\u00a040');
    expect(formatDate(new Date(2026, 11, 1), 'day-month-year-long')).toBe('1er décembre 2026');
    expect(formatDate(null)).toBe(MISSING);
  });
});

describe('formatSectorTime', () => {
  it('écrit un secteur en secondes, avec un point comme dans iRacing', () => {
    expect(formatSectorTime(35.078)).toBe('35.078');
    expect(formatSectorTime(9.5)).toBe('9.500');
    expect(formatSectorTime(62.31)).toBe('1:02.310');
    expect(formatSectorTime(null)).toBe(MISSING);
  });
});

describe('formatDateTime', () => {
  it('écrit le jour et l’heure d’une course', () => {
    expect(formatDateTime('2026-12-19T20:41:07')).toBe('sam. 19 déc., 20\u00a0h\u00a041');
  });
});

describe('météo', () => {
  it('écrit la température, le vent et sa provenance', () => {
    expect(formatTemperature(20.6)).toBe('21°');
    expect(formatWindSpeed(18.4)).toBe('18\u00a0km/h');
    expect(formatWindTo(303.7)).toBe('vers le sud-est');
    expect(formatWindTo(350)).toBe('vers le sud');
    expect(formatWindTo(null)).toBe('–');
  });
});

describe('nom affiché d’un circuit', () => {
  it('se passe du mot « Circuit » à la fin', () => {
    expect([trackLabel('Oulton Park Circuit'), trackLabel('Circuit de Spa'), trackLabel(null)]).toEqual(['Oulton Park', 'Circuit de Spa', null]);
  });
});
