import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';

// Page « Analyses » : l'historique vient des vraies courses d'Oulton Park du 19/12 (fixtures/courses.json) ;
// l'analyse en cours et les deux courses en attente sont inventées (aucune n'attend sur le PC de Quentin).
// L'horloge est fixée au dimanche 20 décembre 2026, 20 h 30.
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = () => JSON.parse(readFileSync(path.join(fixtures, 'analyses.json'), 'utf8')) as Record<string, unknown>;

async function openAnalyses(page: Page, view: Record<string, unknown> = read()): Promise<{ posts: { url: string; body: unknown }[] }> {
  const posts: { url: string; body: unknown }[] = [];
  await page.clock.setFixedTime(new Date('2026-12-20T20:30:00'));
  await page.route('**/api/analyses', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify(view) }));
  await page.route('**/api/analyses/*', async (route) => {
    posts.push({ url: new URL(route.request().url()).pathname, body: route.request().postDataJSON() });
    await route.fulfill({ contentType: 'application/json', body: '{"started":true}' });
  });
  await page.goto('/#/analyses');
  await loadFonts(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Analyses');
  await expect(page.getByRole('heading', { name: 'Historique' })).toBeVisible();
  // La barre d'avancement glisse de 0,3 s : la capture attend qu'elle soit posée.
  await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; }' });
  return { posts };
}

test('analyses correspond à sa capture de référence', async ({ page }) => {
  await openAnalyses(page);
  await expectCapture(page, 'analyses.png', test.info());
});

test('analyses : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openAnalyses(page);
  expect(await layoutProblems(page)).toEqual([]);
});

test('analyses sous Linux : rien ne se lance, l’historique reste lisible', async ({ page }) => {
  await openAnalyses(page, { ...read(), can_run: false });
  await expect(page.getByText('Les analyses se lancent depuis le PC Windows')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Tout analyser maintenant' })).toBeDisabled();
  await expect(page.getByRole('checkbox', { name: 'Analyser chaque nuit' })).toBeDisabled();
  expect(await layoutProblems(page)).toEqual([]);
});

test('l’analyse en cours dit ce qu’elle suit, la file l’heure de chaque course', async ({ page }) => {
  await openAnalyses(page);
  await expect(page.getByRole('progressbar', { name: /^Analyse en cours · Oulton Park · aujourd’hui 19 h 20/ })).toBeVisible();
  const rows = page.getByRole('row');
  await expect(rows.filter({ hasText: 'aujourd’hui 20 h 05' })).toContainText('0 h 35');
  await expect(rows.filter({ hasText: 'aujourd’hui 20 h 50' })).toContainText('1 h 10');
  await expect(page.getByText('Prochaine analyse automatique').locator('..')).toContainText('cette nuit à minuit');
});

test('l’historique nomme les courses de chaque nuit et dit un échec en clair', async ({ page }) => {
  await openAnalyses(page);
  await expect(page.getByRole('cell', { name: '19 au 20 déc.' })).toBeVisible();
  await expect(page.getByRole('cell', { name: /sam\. 19 déc\. 14 h 13.*, 17 h 12 et 17 h 40 : prêtes/ })).toBeVisible();
  await expect(page.getByText('iRacing n’a pas pu filmer la course (reprise la nuit suivante)')).toBeVisible();
});

test('une nuit sautée se dit, une course abandonnée se relance depuis l’historique', async ({ page }) => {
  const abandoned = { id: 'rf_1600_oulton_park9', track: 'Oulton Park', date: '2026-12-18T21:05:00', status: 'abandoned', reason: 'filming', will_retry: false, can_retry: true };
  const history = [{ night: '2026-12-19', missed: true, races: [] }, { night: '2026-12-18', missed: false, races: [abandoned] }, ...(read()['history'] as unknown[]).slice(1)];
  const { posts } = await openAnalyses(page, { ...read(), running: null, history });
  await expect(page.getByRole('row').filter({ hasText: '19 au 20 déc.' })).toContainText('PC éteint ou en veille');
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'analyses-historique.png', test.info());
  await page.getByRole('button', { name: 'Réessayer' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Analyser' }).click();
  await expect.poll(() => posts).toEqual([{ url: '/api/analyses/run', body: { id: 'rf_1600_oulton_park9', shutdown: false } }]);
});

test('pendant qu’une analyse tourne, rien ne se lance par-dessus', async ({ page }) => {
  const { posts } = await openAnalyses(page);
  await expect(page.getByRole('button', { name: 'Tout analyser maintenant' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Arrêter l’analyse' })).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Analyser', exact: true }).first()).toBeDisabled();
  expect(posts).toEqual([]);
});

test('chaque lancement demande d’abord s’il faut éteindre le PC', async ({ page }) => {
  const { posts } = await openAnalyses(page, { ...read(), running: null });
  const dialog = page.getByRole('dialog');
  await page.getByRole('button', { name: 'Tout analyser maintenant' }).click();
  await expect(dialog.getByRole('checkbox', { name: 'Éteindre le PC à la fin' })).not.toBeChecked();
  await expectCapture(page, 'analyses-confirmation.png', test.info());
  await dialog.getByRole('button', { name: 'Analyser' }).click();
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0]).toEqual({ url: '/api/analyses/run', body: { shutdown: false } });
  await page.getByRole('row').filter({ hasText: 'aujourd’hui 20 h 50' }).getByRole('button', { name: 'Analyser' }).click();
  await dialog.getByRole('checkbox', { name: 'Éteindre le PC à la fin' }).check();
  await dialog.getByRole('button', { name: 'Analyser' }).click();
  await expect.poll(() => posts.length).toBe(2);
  expect(posts[1]).toEqual({ url: '/api/analyses/run', body: { id: 'rf_1600_oulton_park11', shutdown: true } });
});

test('Annuler ne lance rien', async ({ page }) => {
  const { posts } = await openAnalyses(page, { ...read(), running: null });
  await page.getByRole('button', { name: 'Tout analyser maintenant' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Annuler' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  expect(posts).toEqual([]);
});

test('un réglage s’applique dès qu’on le change, sans bouton Enregistrer', async ({ page }) => {
  const { posts } = await openAnalyses(page);
  await page.getByRole('checkbox', { name: 'Analyser chaque nuit' }).click();
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0]).toEqual({ url: '/api/analyses/settings', body: { nightly: false, time: '00:00', shutdown: true } });
  await page.getByRole('combobox', { name: 'Heure de lancement' }).selectOption('01:00');
  await expect.poll(() => posts.length).toBe(2);
  expect(posts[1]?.body).toEqual({ nightly: true, time: '01:00', shutdown: true });
});

test('sans analyse ni historique, la page le dit', async ({ page }) => {
  await openAnalyses(page, { ...read(), running: null, queue: [], history: [] });
  await expect(page.getByText('Aucune course n’attend d’analyse.')).toBeVisible();
  await expect(page.getByText('Aucune analyse n’a encore eu lieu.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Tout analyser maintenant' })).toBeDisabled();
});

test('pendant que le plus rapide se filme, la course est déjà prête', async ({ page }) => {
  const view = read();
  const running = { ...(view['running'] as Record<string, unknown>), progress: 0.4, step: { id: 'plus_rapide', index: 1, count: 1 }, ready_at: null };
  await openAnalyses(page, { ...view, running });
  await expect(page.getByRole('progressbar', { name: 'Filmage du pilote le plus rapide · Oulton Park · aujourd’hui 19 h 20', exact: true })).toBeVisible();
  await expect(page.getByText(/· prête /)).toHaveCount(0);
  await expect(page.getByText(/^2 courses prêtes vers/)).toBeVisible(); // celles qui attendent, pas elle
  expect(await layoutProblems(page)).toEqual([]);
  await page.getByRole('button', { name: 'Arrêter le filmage' }).click();
  await expect(page.getByRole('dialog', { name: 'Arrêter le filmage' })).toBeVisible();
  await expect(page.getByText('La course revient dans')).toHaveCount(0); // elle ne revient nulle part
  expect(await layoutProblems(page)).toEqual([]);
});

test('Arrêter demande confirmation, puis la barre dit que l’arrêt est en cours', async ({ page }) => {
  const { posts } = await openAnalyses(page);
  await page.getByRole('button', { name: 'Arrêter l’analyse' }).click();
  const dialog = page.getByRole('dialog', { name: 'Arrêter l’analyse' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('checkbox')).toHaveCount(0);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'analyses-arret.png', test.info());
  await dialog.getByRole('button', { name: 'Arrêter' }).click();
  await expect.poll(() => posts).toEqual([{ url: '/api/analyses/stop', body: {} }]);
});

test('pendant l’arrêt, le bouton attend et la barre le dit', async ({ page }) => {
  const view = read();
  await openAnalyses(page, { ...view, running: { ...(view['running'] as Record<string, unknown>), stopping: true } });
  await expect(page.getByRole('button', { name: 'Arrêt en cours' })).toBeDisabled();
  await expect(page.getByText('arrêt en cours, iRacing se referme')).toBeVisible();
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'analyses-arret-en-cours.png', test.info());
});

test('pendant le déplacement de mes données, la page le dit et rien ne se lance', async ({ page }) => {
  await openAnalyses(page, { ...read(), running: null, can_run: false, moving: true });
  await expect(page.getByText('Tes données sont en cours de déplacement')).toBeVisible();
  await expect(page.getByText('Les analyses se lancent depuis le PC Windows')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Tout analyser maintenant' })).toBeDisabled();
});
