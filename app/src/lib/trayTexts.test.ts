// L'icône près de l'horloge et les notifications (electron/texts.ts) emploient les mots de la page Analyses.
import { expect, it } from 'vitest';
// eslint-disable-next-line no-restricted-imports -- hors de src/ : c'est justement l'écart entre les deux qui est vérifié
import { REASONS, STEPS, trackName } from '../../electron/texts';
import { formatStep, REASONS as PAGE_REASONS } from './analyses';
import { trackLabel } from './format';

it('mêmes étapes, mêmes raisons, même nom de circuit', () => {
  for (const [id, label] of Object.entries(STEPS)) expect(formatStep({ id, index: 1, count: 6 } as Parameters<typeof formatStep>[0])).toBe(label);
  expect(REASONS).toEqual(PAGE_REASONS);
  expect(trackName('Oulton Park Circuit')).toBe(trackLabel('Oulton Park Circuit'));
});
