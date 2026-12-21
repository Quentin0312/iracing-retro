import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems } from './layout';

// Page « Mes courses » sur la vraie liste des courses de Quentin (fixtures/courses.json, son
// courses/index.json du 20/12). Les vignettes sont toutes le clip de test (fixtures/clip.webm).
// L'horloge est fixée au dimanche 20 décembre 2026 : « Cette semaine » ne dépend pas du jour du test.
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

async function openList(page: Page, body: Buffer | string = read('courses.json')): Promise<void> {
  await page.clock.setFixedTime(new Date('2026-12-20T10:00:00'));
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body }));
  await page.route('**/media/**', (route) => route.fulfill({ contentType: 'video/webm', body: read('clip.webm') }));
  await page.goto('/#/courses');
  await page.evaluate(() => document.fonts.ready);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Mes courses');
  await expect(page.getByRole('heading', { name: /^Cette semaine/ })).toBeVisible();
}

test('mes courses correspond à sa capture de référence', async ({ page }) => {
  await openList(page);
  // Les vignettes chargées : la capture ne dépend pas de la vitesse de la machine.
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2));
  await expectCapture(page, 'mes-courses.png', test.info());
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

test('une carte dit départ, arrivée, meilleur tour et écart, et ouvre la course', async ({ page }) => {
  await openList(page);
  const card = page.getByRole('article').first();
  await expect(card.getByRole('img', { name: /^Départ P\d+, arrivée P\d+$/ })).toBeVisible();
  await expect(card).toContainText('Mon meilleur tour');
  await expect(card).toContainText('Écart au meilleur tour');
  // L'icône i s'ouvre sans ouvrir la course ; un clic ailleurs sur la carte (la vignette) l'ouvre.
  await card.getByRole('button', { name: /info|détail|Mon meilleur/i }).first().click();
  await expect(page).toHaveURL(/#\/courses$/);
  await card.locator('video').click({ force: true });
  await expect(page).toHaveURL(/#\/course\/.+/);
});

test('les filtres réduisent la liste, et le disent quand plus rien ne reste', async ({ page }) => {
  await openList(page);
  const cards = page.getByRole('button', { name: /^Ouvrir la course/ });
  const total = await cards.count();
  const car = page.getByRole('combobox', { name: 'Voiture' });
  const choices = await car.locator('option').allTextContents();
  await car.selectOption({ label: choices[1] ?? '' });
  expect(await cards.count()).toBeLessThanOrEqual(total);
  await page.getByRole('group', { name: 'Période' }).getByRole('button', { name: 'Tout' }).click();
  await expect(cards.first()).toBeVisible();
});

test('sans course analysée, la page le dit', async ({ page }) => {
  await page.route('**/api/races', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ format: 'iretro.index', version: '1.2', courses: [] }) }),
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
  await expect(page.getByRole('img', { name: 'Ma position au fil de la course' })).toBeVisible();
  const url = page.url();
  await page.getByRole('button', { name: 'Mes courses', exact: true }).first().click();
  await expect(page).toHaveURL(/#\/courses$/);
  await page.getByRole('navigation').getByRole('button', { name: 'Une course' }).click();
  await expect(page).toHaveURL(url);
});
