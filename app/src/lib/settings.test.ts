import { describe, expect, it } from 'vitest';
import { moveDetail, moveSentence, numberOptions } from './settings';

const plain = (text: string) => text.replace(/\u00a0/g, ' ');

describe('numberOptions', () => {
  it('écrit chaque choix avec son unité', () => {
    expect(numberOptions('resolution', 1080).map((o) => o.label)).toEqual(['1080p', '1440p', '4K']);
    expect(numberOptions('video_lead_s', 5).map((o) => plain(o.label))).toEqual(['0 s', '2 s', '3 s', '5 s', '8 s', '10 s', '15 s']);
    expect(numberOptions('max_wait_hours', 2).map((o) => plain(o.label)).slice(0, 3)).toEqual(['ne pas attendre', '30 min', '1 h']);
  });

  it('garde une valeur écrite à la main dans le fichier de réglages, à sa place', () => {
    const options = numberOptions('max_race_hours', 2.5);
    expect(options.map((o) => o.id)).toEqual(['1', '2', '2.5', '3', '4', '6', '8', '12']);
    expect(plain(options[2]?.label ?? '')).toBe('2 h 30');
  });
});

describe('moveSentence', () => {
  it('dit où vont les données, et si une copie est nécessaire', () => {
    expect(plain(moveSentence({ target: 'D:\\iRacingRetro', size_gb: 42.3, same_disk: false }))).toBe('42 Go à copier vers D:\\iRacingRetro : laisse l’appli ouverte jusqu’à la fin.');
    expect(moveSentence({ target: 'C:\\iRacingRetro', size_gb: 42.3, same_disk: true })).toBe('Vers C:\\iRacingRetro, sur le même disque : c’est immédiat.');
  });
});

describe('moveDetail', () => {
  it('donne l’avancement de chaque étape, de 0 à 100 %', () => {
    expect(plain(moveDetail({ phase: 'copy', progress: 0.21 }))).toBe('Copie · 42 % · laisser l’appli ouverte');
    expect(plain(moveDetail({ phase: 'check', progress: 0.75 }))).toBe('Vérification de la copie · 50 % · laisser l’appli ouverte');
    expect(moveDetail({ phase: 'finish', progress: 1 })).toBe('Fin du déplacement · laisser l’appli ouverte');
  });
});
