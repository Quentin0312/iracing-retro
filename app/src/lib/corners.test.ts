import { describe, expect, it } from 'vitest';
import { atCorner, cornerHeading, cornerName, cornerNumber } from './corners';

describe('virages', () => {
  it('montre le numéro seul sur une carte', () => {
    expect(cornerNumber('V7')).toBe('7');
  });

  it('écrit le vrai nom, ou le numéro quand il manque', () => {
    expect(atCorner('V7', 'Lodge')).toBe('à Lodge');
    expect(atCorner('V7', 'V7')).toBe('au virage 7');
    expect(cornerName('V7')).toBe('virage 7');
    expect(cornerHeading('V7', null)).toBe('Virage 7');
  });
});
