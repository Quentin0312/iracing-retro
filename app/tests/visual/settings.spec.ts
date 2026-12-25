import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';

// Page « Réglages » : une vue inventée (fixtures/settings.json), avec les dossiers habituels de Windows.
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = () => JSON.parse(readFileSync(path.join(fixtures, 'settings.json'), 'utf8')) as Record<string, unknown>;
const CHECK = { target: 'D:\\Courses\\iRacingRetro', size_gb: 142.3, same_disk: false };

interface Options {
  view?: Record<string, unknown>;
  /** Réponse à un changement : refus du serveur avec ce message. */
  refusal?: string;
  /** La fenêtre de Windows (pont Electron) rend ce chemin. */
  native?: string | null;
  /** Ce qui manque sur le PC. */
  missing?: string[];
}

async function openSettings(page: Page, { view = read(), refusal, native, missing = [] }: Options = {}): Promise<{ posts: { url: string; body: unknown }[] }> {
  const posts: { url: string; body: unknown }[] = [];
  if (native !== undefined) {
    await page.addInitScript((chosen) => {
      (window as unknown as { iretro: unknown }).iretro = { choosePath: () => Promise.resolve(chosen) };
    }, native);
  }
  const answer = async (route: Parameters<Parameters<Page['route']>[1]>[0]) => {
    const url = new URL(route.request().url()).pathname;
    if (route.request().method() === 'GET') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(view) });
    posts.push({ url, body: route.request().postDataJSON() });
    if (refusal) return route.fulfill({ status: 422, contentType: 'application/json', body: JSON.stringify({ error: refusal }) });
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(url.endsWith('/check') ? CHECK : view) });
  };
  const items = ['iracing', 'telemetry', 'screen', 'sound', 'sound_free', 'graphics'].map((id) => ({ id, ok: !missing.includes(id) }));
  const pc = { format: 'iretro.pc-view', version: '1.0', items };
  await page.route('**/api/pc-check', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify(pc) }));
  await page.route('**/api/pc-check/telemetry', answer);
  await page.route('**/api/settings', answer);
  await page.route('**/api/settings/**', answer);
  await page.route('**/api/analyses/reset', answer);
  await page.goto('/#/reglages');
  await loadFonts(page);
  await expect(page.getByRole('heading', { name: 'Dossiers et programmes' })).toBeVisible();
  await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; }' });
  return { posts };
}

test('réglages correspond à sa capture de référence', async ({ page }) => {
  await openSettings(page);
  await expect(page.getByRole('heading', { name: 'Ce qui manque' })).toHaveCount(0);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'reglages.png', test.info());
});

test('ce qui manque sur le PC se voit, avec de quoi y remédier', async ({ page }) => {
  const { posts } = await openSettings(page, { missing: ['telemetry', 'sound'], refusal: "iRacing est ouvert : ferme-le, puis recommence." });
  const list = page.getByRole('list', { name: 'Ce qui manque sur ce PC' });
  await expect(list.getByRole('button')).toHaveText(['Activer', 'Installer']);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'reglages-pc-incomplet.png', test.info());
  await list.getByRole('button', { name: 'Activer' }).click();
  await expect.poll(() => posts).toEqual([{ url: '/api/pc-check/telemetry', body: {} }]);
  await expect(page.getByText(/^iRacing est ouvert/)).toBeVisible();
});

test('un réglage s’applique dès qu’on le change', async ({ page }) => {
  const { posts } = await openSettings(page);
  await page.getByRole('combobox', { name: 'Images par seconde' }).selectOption('30');
  await expect.poll(() => posts).toEqual([{ url: '/api/settings', body: { id: 'frame_rate', value: 30 } }]);
  await page.getByRole('combobox', { name: 'Son d’iRacing pendant le filmage' }).selectOption('speakers');
  await expect.poll(() => posts[1]?.body).toEqual({ id: 'sound', value: 'speakers' });
});

test('dans l’appli, un dossier se choisit dans la fenêtre de Windows', async ({ page }) => {
  const { posts } = await openSettings(page, { native: 'E:\\Replays' });
  const row = page.getByRole('row').filter({ hasText: 'Replays d’iRacing' });
  await row.getByRole('button', { name: 'Modifier' }).click();
  await expect.poll(() => posts).toEqual([{ url: '/api/settings', body: { id: 'replays', value: 'E:\\Replays' } }]);
  await row.getByRole('button', { name: 'Remettre par défaut' }).click();
  await expect.poll(() => posts[1]?.body).toEqual({ id: 'replays', value: null });
  await expect(page.getByRole('button', { name: 'Remettre par défaut' })).toHaveCount(1);
});

test('dans un navigateur, le chemin s’écrit ; un refus du serveur se lit en clair', async ({ page }) => {
  const { posts } = await openSettings(page, { refusal: "Ce dossier n'existe pas : E:\\Replays" });
  await page.getByRole('row').filter({ hasText: 'Télémétrie' }).getByRole('button', { name: 'Modifier' }).click();
  await page.getByRole('textbox', { name: 'Chemin complet du dossier' }).fill('E:\\Replays');
  await page.getByRole('button', { name: 'Choisir' }).click();
  await expect.poll(() => posts.length).toBe(1);
  await expect(page.getByText("Ce dossier n'existe pas : E:\\Replays")).toBeInViewport();
  expect(await layoutProblems(page)).toEqual([]);
});

test('déplacer mes données : vérifié, confirmé, puis lancé', async ({ page }) => {
  const { posts } = await openSettings(page, { native: 'D:\\Courses' });
  await page.getByRole('button', { name: 'Déplacer', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Déplacer mes données' });
  await expect(dialog).toContainText('D:\\Courses\\iRacingRetro');
  expect(posts).toEqual([{ url: '/api/settings/move/check', body: { folder: 'D:\\Courses' } }]);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'reglages-deplacer.png', test.info());
  await dialog.getByRole('button', { name: 'Déplacer' }).click();
  await expect.poll(() => posts[1]).toEqual({ url: '/api/settings/move', body: { folder: 'D:\\Courses' } });
});

test('pendant le déplacement, la barre avance, tout attend et on peut annuler', async ({ page }) => {
  const move = { target: CHECK.target, phase: 'copy', progress: 0.21, can_cancel: true };
  const { posts } = await openSettings(page, { view: { ...read(), move } });
  await expect(page.getByRole('progressbar', { name: /^Déplacement vers D:/ })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Images par seconde' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Supprimer toutes les données' })).toBeDisabled();
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'reglages-deplacement.png', test.info());
  await page.getByRole('button', { name: 'Annuler le déplacement' }).click();
  await expect.poll(() => posts).toEqual([{ url: '/api/settings/move/cancel', body: {} }]);
});

test('pendant une analyse, seul le délai de la vidéo se change', async ({ page }) => {
  await openSettings(page, { view: { ...read(), analysis_running: true } });
  await expect(page.getByText(/^Analyse en cours/)).toBeVisible();
  await expect(page.getByRole('combobox', { name: /^Vidéo de La semaine/ })).toBeEnabled();
  await expect(page.getByRole('combobox', { name: 'Essais avant d’abandonner une course' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Déplacer', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Supprimer toutes les données' })).toBeDisabled();
  expect(await layoutProblems(page)).toEqual([]);
});

test('Supprimer toutes les données demande la bonne réponse, puis l’envoie', async ({ page }) => {
  const { posts } = await openSettings(page);
  await page.getByRole('button', { name: 'Supprimer toutes les données' }).click();
  const dialog = page.getByRole('dialog', { name: 'Supprimer toutes les données' });
  const answer = dialog.getByRole('textbox', { name: /Qui a gagné le championnat du monde de F1 2021/ });
  await expect(answer).toBeFocused();
  const confirm = dialog.getByRole('button', { name: 'Tout supprimer' });
  await expect(confirm).toBeDisabled();
  await answer.fill('Verstappen');
  await expect(confirm).toBeDisabled();
  await answer.fill(' hamilton ');
  await expect(confirm).toBeEnabled();
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'reglages-supprimer.png', test.info());
  await confirm.click();
  await expect.poll(() => posts).toEqual([{ url: '/api/analyses/reset', body: { answer: ' hamilton ' } }]);
});
