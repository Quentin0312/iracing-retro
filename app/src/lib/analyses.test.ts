import { describe, expect, it } from 'vitest';
import { formatCapacity, formatClock, formatDisk, formatLaunchTime, formatNextRun, formatNight, formatReadyIn, formatStep, isResetAnswer, nightLines, raceLabel } from './analyses';

const NOW = new Date('2026-12-20T21:00:00');
const plain = (text: string) => text.replaceAll('\u00a0', ' ');

describe('formatDisk et formatCapacity', () => {
  it('dit les To au-delà de 1000 Go', () => {
    expect(plain(formatDisk(1700))).toBe('1,7 To');
    expect(plain(formatDisk(420))).toBe('420 Go');
  });
  it('arrondit la place restante, c’est une estimation', () => {
    expect(plain(formatCapacity(812))).toBe('environ 800 courses');
    expect(plain(formatCapacity(47))).toBe('environ 50 courses');
    expect(formatCapacity(1)).toBe('1 course');
    expect(formatCapacity(null)).toBe('–');
  });
});

describe('heures', () => {
  it('dit minuit et les heures rondes', () => {
    expect(formatClock('2026-12-21T00:00:00')).toBe('minuit');
    expect(plain(formatClock('2026-12-21T01:45:00'))).toBe('1 h 45');
    expect(formatLaunchTime('00:00')).toBe('minuit');
    expect(plain(formatLaunchTime('01:00'))).toBe('1 h');
    expect(plain(formatLaunchTime('23:30'))).toBe('23 h 30');
  });
  it('situe la prochaine analyse', () => {
    expect(plain(formatNextRun('2026-12-21T00:00:00', NOW))).toBe('cette nuit à minuit');
    expect(plain(formatNextRun('2026-12-20T23:00:00', NOW))).toBe('ce soir à 23 h 00');
    expect(plain(formatNextRun('2026-12-21T22:00:00', NOW))).toBe('demain à 22 h 00');
    expect(formatNextRun(null, NOW)).toBe('–');
  });
  it('dit « dans 6 min » pour ce qui tourne, « vers » pour la suite', () => {
    expect(plain(formatReadyIn('2026-12-20T21:06:00', NOW))).toBe('dans 6 min');
    expect(plain(formatReadyIn('2026-12-21T01:45:00', NOW))).toBe('vers 1 h 45');
  });
});

describe('raceLabel et formatNight', () => {
  it('nomme la course avec son jour et son heure', () => {
    expect(plain(raceLabel({ track: 'Oulton Park', date: '2026-12-20T19:20:00' }, NOW))).toBe('Oulton Park · aujourd’hui 19 h 20');
    expect(plain(raceLabel({ track: 'Oulton Park Circuit', date: '2026-12-19T19:20:00' }, NOW))).toBe('Oulton Park · hier 19 h 20');
    expect(plain(raceLabel({ track: null, date: null }, NOW))).toBe('Course');
  });
  it('écrit la nuit sur deux jours, le mois redit quand il change', () => {
    expect(formatNight('2026-12-18')).toBe('18 au 19 déc.');
    expect(formatNight('2026-11-30')).toBe('30 nov. au 1 déc.');
  });
});

describe('nightLines', () => {
  const race = (date: string, status: 'ready' | 'failed' | 'abandoned', extra = {}) => ({ id: date, track: 'Oulton Park Circuit', date, status, ...extra });
  it('groupe les courses prêtes d’un même jour', () => {
    const lines = nightLines({ races: [race('2026-12-18T19:00:00', 'ready'), race('2026-12-18T21:40:00', 'ready')] });
    expect(lines.map((l) => plain(l.text))).toEqual(['Oulton Park · ven. 18 déc. 19 h 00 et 21 h 40 : prêtes']);
  });
  it('sépare par des virgules quand il y en a plus de deux', () => {
    const lines = nightLines({ races: [race('2026-12-18T19:00:00', 'ready'), race('2026-12-18T20:15:00', 'ready'), race('2026-12-18T21:40:00', 'ready')] });
    expect(plain(lines[0]?.text ?? '')).toBe('Oulton Park · ven. 18 déc. 19 h 00, 20 h 15 et 21 h 40 : prêtes');
  });
  it('dit un échec en clair avec sa reprise, après les courses prêtes', () => {
    const lines = nightLines({ races: [
      race('2026-12-16T20:15:00', 'failed', { reason: 'filming', will_retry: true }),
      race('2026-12-15T21:05:00', 'ready'),
    ] });
    expect(lines.map((l) => plain(l.text))).toEqual([
      'Oulton Park · mar. 15 déc. 21 h 05 : prête',
      'Oulton Park · mer. 16 déc. 20 h 15 : échec, iRacing n’a pas pu filmer la course (reprise la nuit suivante)',
    ]);
  });
  it('dit quand une course est abandonnée', () => {
    const [line] = nightLines({ races: [race('2026-12-16T20:15:00', 'abandoned', { reason: 'data', will_retry: false })] });
    expect(plain(line?.text ?? '')).toContain('abandonnée après plusieurs essais');
    expect(line?.retry).toBeNull();
  });
  it('propose de réessayer une course abandonnée dont iRacing a encore le fichier', () => {
    const [line] = nightLines({ races: [race('2026-12-16T20:15:00', 'abandoned', { reason: 'data', will_retry: false, can_retry: true })] });
    expect(line?.retry).toBe('2026-12-16T20:15:00');
    expect(plain(line?.text ?? '')).toBe('Oulton Park · mer. 16 déc. 20 h 15 : échec, les données n’ont pas pu être calculées');
  });
  it('dit d’abord qu’une nuit a été sautée', () => {
    expect(nightLines({ missed: true, races: [] })).toEqual([{ text: 'PC éteint ou en veille', retry: null }]);
  });
});

describe('formatStep', () => {
  it('dit l’étape réelle avec les mots du pilote', () => {
    expect(formatStep({ id: 'capture', index: 2, count: 6 })).toBe('Filmage dans iRacing');
    expect(formatStep({ id: 'telemetrie', index: 6, count: 6 })).toBe('Lecture de la télémétrie');
    expect(formatStep({ id: 'plus_rapide', index: 1, count: 1 })).toBe('Filmage du pilote le plus rapide');
    expect(formatStep(null)).toBeNull();
    expect(formatStep(undefined)).toBeNull();
  });
});

describe('Supprimer toutes les données', () => {
  it('accepte Hamilton sans tenir compte de la casse ni des espaces', () => {
    for (const answer of ['Hamilton', ' hamilton ', 'HAMILTON', 'Ham ilton', 'Lewis Hamilton']) expect(isResetAnswer(answer)).toBe(true);
    for (const answer of ['Verstappen', '', 'Hamiltonn', 'Hamil']) expect(isResetAnswer(answer)).toBe(false);
  });
});
