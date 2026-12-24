import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems } from './layout';

// Page « Mes courses » sur la vraie liste des courses de Quentin (fixtures/courses.json, son
// courses/index.json du 20/12, plus deux courses inventées une autre semaine). Les vignettes sont toutes le clip de test (fixtures/clip.webm).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

async function openList(page: Page, body: Buffer | string = read('courses.json')): Promise<void> {
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body }));
  await page.route('**/media/**', (route) => route.fulfill({ contentType: 'video/webm', body: read('clip.webm') }));
  await page.goto('/#/courses');
  await page.evaluate(() => document.fonts.ready);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Mes courses');
  await expect(page.getByRole('heading', { name: /^Saison 1, semaine 1/ })).toBeVisible();
}

/** Toutes les vignettes chargées, celles du bas comprises : la capture ne dépend pas de la vitesse de la machine. */
async function loadThumbnails(page: Page): Promise<void> {
  await page.getByRole('article').last().scrollIntoViewIfNeeded();
  await page.waitForFunction(() => {
    const videos = [...document.querySelectorAll('video')];
    return videos.length === document.querySelectorAll('article').length && videos.every((v) => v.readyState >= 2);
  });
  await page.evaluate(() => window.scrollTo(0, 0));
}

test('mes courses correspond à sa capture de référence', async ({ page }) => {
  await openList(page);
  await loadThumbnails(page);
  await expectCapture(page, 'mes-courses.png', test.info());
  await page.getByRole('button', { name: /^Saison 1, semaine 1/ }).click();
  await expectCapture(page, 'mes-courses-pliee.png', test.info());
});

test('mes courses : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openList(page);
  expect(await layoutProblems(page)).toEqual([]);
});

test('toutes les cartes ont la même taille, quel que soit le format de la vidéo', async ({ page }) => {
  await openList(page);
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 1));
  const heights = await page.getByRole('article').evaluateAll((cards) => cards.map((card) => Math.round(card.getBoundingClientRect().height)));
  expect(new Set(heights).size).toBe(1);
});

test('une carte dit départ, arrivée et meilleur tour, l’écart au survol, et ouvre la course', async ({ page }) => {
  await openList(page);
  const card = page.getByRole('article').first();
  await expect(card.getByRole('img', { name: /^Départ P\d+, arrivée P\d+$/ })).toBeVisible();
  const bestLap = card.getByTitle(/Écart au meilleur tour .* : \+1,08/);
  await expect(bestLap).toHaveText('1:44.926');
  await expect(card.getByTitle('Moments forts')).toHaveText('14');
  await bestLap.hover(); // rien ne le recouvre : le survol répond
  // Un clic ouvre la course partout sur la carte : sur la vignette comme sur le chrono.
  await card.locator('video').click({ force: true });
  await expect(page).toHaveURL(/#\/course\/.+/);
  await page.goBack();
  await bestLap.click();
  await expect(page).toHaveURL(/#\/course\/.+/);
});

test('les filtres réduisent la liste, et le disent quand plus rien ne reste', async ({ page }) => {
  await openList(page);
  const cards = page.getByRole('button', { name: /^Ouvrir la course/ });
  const total = await cards.count();
  await page.getByRole('button', { name: 'Semaine', exact: true }).click();
  await expect(page.getByRole('group', { name: 'Semaine' }).getByRole('button')).toHaveText(['Saison 1, semaine 115 décembre 2026', 'Saison 4, semaine 121er décembre 2026']);
  await page.getByRole('group', { name: 'Semaine' }).getByRole('button', { name: /^Saison 4/ }).click();
  await expect(cards).toHaveCount(2);
  await page.getByRole('button', { name: 'Voiture', exact: true }).click();
  await page.getByRole('group', { name: 'Voiture' }).getByRole('button', { name: 'Ray Formula 1600' }).click();
  await expect(page.getByText('Aucune course pour ces filtres.')).toBeVisible();
  await page.getByRole('button', { name: 'Enlever le filtre Semaine' }).click();
  await page.getByRole('button', { name: 'Enlever le filtre Voiture' }).click();
  await expect(cards).toHaveCount(total);
});

test('un clic sur une semaine la plie, et elle le reste au retour d’une course', async ({ page }) => {
  await openList(page);
  const cards = page.getByRole('button', { name: /^Ouvrir la course/ });
  const total = await cards.count();
  const week = page.getByRole('button', { name: /^Saison 1, semaine 1/ });
  await expect(week).toHaveAttribute('aria-expanded', 'true');
  await week.click();
  await expect(week).toHaveAttribute('aria-expanded', 'false');
  await expect(cards).toHaveCount(2);
  await cards.first().click();
  await expect(page).toHaveURL(/#\/course\/.+/);
  await page.goBack();
  await expect(week).toHaveAttribute('aria-expanded', 'false');
  await week.click();
  await expect(cards).toHaveCount(total);
});

test('sans course analysée, la page le dit', async ({ page }) => {
  await page.route('**/api/races', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ format: 'iretro.index', version: '1.3', courses: [] }) }),
  );
  await page.goto('/#/courses');
  await expect(page.getByText('Aucune course analysée pour l’instant.')).toBeVisible();
});

test('le menu « Une course » rouvre la dernière course ouverte', async ({ page }) => {
  await openList(page);
  // La course n'est retenue qu'une fois chargée : le serveur la sert (la vraie course d'Oulton Park).
  await page.route('**/api/races/*', (route) => {
    const race = JSON.parse(read('race.json').toString()) as { id: string; videos: { summary: unknown[] } };
    race.id = decodeURIComponent(route.request().url().split('/').pop() ?? race.id);
    race.videos.summary = [];
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(race) });
  });
  const card = page.getByRole('button', { name: /^Ouvrir la course/ }).nth(1);
  await card.click();
  await expect(page.getByRole('group', { name: 'Mes moments sur la vidéo' })).toBeVisible();
  const url = page.url();
  await page.getByRole('button', { name: 'Mes courses', exact: true }).first().click();
  await expect(page).toHaveURL(/#\/courses$/);
  await page.getByRole('navigation').getByRole('button', { name: 'Une course' }).click();
  await expect(page).toHaveURL(url);
});

test('une course analysée pendant que l’appli reste ouverte apparaît quand j’y reviens', async ({ page }) => {
  const doc = JSON.parse(read('courses.json').toString()) as { courses: { id: string }[] };
  let missing = 1;
  await page.route('**/media/**', (route) => route.fulfill({ contentType: 'video/webm', body: read('clip.webm') }));
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...doc, courses: doc.courses.slice(missing) }) }));
  await page.goto('/#/courses');
  await expect(page.getByRole('article')).toHaveCount(doc.courses.length - 1);
  missing = 0;
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('article')).toHaveCount(doc.courses.length);
  // Le serveur ne répond plus un instant : la liste déjà montrée reste.
  await page.unroute('**/api/races');
  await page.route('**/api/races', (route) => route.abort());
  const refused = page.waitForEvent('requestfailed', (request) => request.url().endsWith('/api/races'));
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await refused;
  await expect(page.getByRole('article')).toHaveCount(doc.courses.length);
});
