import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems } from './layout';
import { fulfillVideo } from './media';

// Page « Mes moments » sur les vraies actions de la semaine d'Oulton Park (fixtures/moments.json, inspiré de
// week.json ; quelques petits plus ajoutés pour les voir tous, noms inventés). Chaque vidéo est le clip de test (24 s).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

async function openMoments(page: Page, { refuse = false, grid = true } = {}): Promise<{ posted: unknown[] }> {
  const posted: unknown[] = [];
  await page.clock.setFixedTime(new Date('2026-12-20T10:00:00'));
  await page.route('**/api/settings', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ values: { video_lead_s: 5 } }) }));
  await page.route('**/api/moments', (route) => route.fulfill({ contentType: 'application/json', body: read('moments.json') }));
  await page.route('**/api/moments/favorite', (route) => {
    posted.push(route.request().postDataJSON());
    return route.fulfill({ status: refuse ? 503 : 200, contentType: 'application/json', body: JSON.stringify(refuse ? { error: 'disque plein' } : {}) });
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.goto(grid ? '/#/moments/toutes' : '/#/moments');
  await page.evaluate(() => document.fonts.ready);
  await expect(grid ? page.getByRole('heading', { name: /Cette semaine/ }) : page.getByRole('button', { name: 'Toutes les actions' })).toBeVisible();
  return { posted };
}

const cards = (page: Page) => page.getByRole('article');
const action = (page: Page, name: RegExp) => page.getByRole('group', { name: 'Action' }).getByRole('button', { name });

test('la grille correspond à sa capture de référence', async ({ page }) => {
  await openMoments(page);
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2));
  await expectCapture(page, 'mes-moments-grille.png', test.info());
});

test('la grille : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openMoments(page);
  expect(await layoutProblems(page)).toEqual([]);
});

test('le filtre par action compte et réduit la liste, sans erreur ni incident', async ({ page }) => {
  await openMoments(page);
  const total = await cards(page).count();
  await expect(action(page, /^Toutes/)).toHaveText(`Toutes${total}`);
  await action(page, /^Batailles/).click();
  await expect(cards(page)).toHaveCount(2);
  await page.getByRole('button', { name: 'Mes préférés seulement' }).click();
  await expect(cards(page)).toHaveCount(1);
  await expect(page.getByRole('button', { name: /^Voir : (Sortie de piste|Incident,|Erreur)/ })).toHaveCount(0);
});

test('le survol d’une carte dit en toutes lettres ce que ses icônes abrègent', async ({ page }) => {
  await openMoments(page);
  await expect(cards(page).filter({ hasText: 'Peter Harding' }).getByRole('button', { name: /^Voir/ })).toHaveAttribute('title', /Dans le dernier tour\nvirage Hislop's\ntour 6\n/);
});

test('deux clics rapides sur l’étoile partent l’un après l’autre', async ({ page }) => {
  await openMoments(page);
  const sent: unknown[] = [];
  let busy = 0;
  let crossed = false;
  await page.route('**/api/moments/favorite', async (route) => {
    crossed ||= busy++ > 0;
    sent.push((route.request().postDataJSON() as { favorite: boolean }).favorite);
    await new Promise((done) => setTimeout(done, 200));
    busy--;
    await route.fulfill({ contentType: 'application/json', body: '{}' });
  });
  const star = cards(page).filter({ hasText: 'Simon Fowler' }).getByRole('button', { name: /mes préférés$/ });
  await star.click();
  await star.click();
  await expect.poll(() => sent).toEqual([true, false]);
  expect(crossed).toBe(false);
});

test('deux clics refusés laissent l’étoile comme elle était', async ({ page }) => {
  await openMoments(page, { refuse: true });
  const star = cards(page).filter({ hasText: 'Simon Fowler' }).getByRole('button', { name: /mes préférés$/ });
  await star.click();
  await star.click();
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(star).toHaveAttribute('aria-pressed', 'false');
});

test('l’étoile garde un moment sans ouvrir sa vidéo', async ({ page }) => {
  const { posted } = await openMoments(page);
  const card = cards(page).filter({ hasText: 'Simon Fowler' });
  await card.getByRole('button', { name: 'Garder dans mes préférés' }).click();
  await expect(card.getByRole('button', { name: 'Retirer de mes préférés' })).toBeVisible();
  expect(posted).toEqual([{ id: 'rf_1600_oulton_park/e02', favorite: true }]);
  await expect(page.getByRole('heading', { name: /Cette semaine/ })).toBeVisible();
});

test('une étoile que le serveur n’a pas gardée se retire et le dit', async ({ page }) => {
  await openMoments(page, { refuse: true });
  const card = cards(page).filter({ hasText: 'Simon Fowler' });
  await card.getByRole('button', { name: 'Garder dans mes préférés' }).click();
  await expect(page.getByRole('alert')).toHaveText('Étoile pas gardée : disque plein');
  await expect(card.getByRole('button', { name: 'Garder dans mes préférés' })).toBeVisible();
});

const current = (page: Page) => page.locator('article[data-offset="0"]');
const time = (page: Page) => current(page).locator('video').evaluate((v: HTMLVideoElement) => v.currentTime);
/** Attend que la nouvelle action soit en place : la glissade est finie. */
const settled = (page: Page) => current(page).evaluate((e) => Promise.all(e.getAnimations().map((a) => a.finished)).then(() => undefined));

test('mes moments s’ouvre sur ma dernière action, en grand, qui joue seule', async ({ page }) => {
  await openMoments(page, { grid: false });
  await expect(current(page)).toContainText('Gonçalo');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
  expect(await layoutProblems(page)).toEqual([]);
  // La page ne défile pas, et la vidéo garde son format entier.
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  const box = await current(page).boundingBox();
  expect((box?.width ?? 0) / (box?.height ?? 1)).toBeCloseTo(16 / 9, 1);
  await current(page).locator('video').click({ position: { x: 300, y: 200 } });
  await current(page).locator('video').evaluate(
    (v: HTMLVideoElement) =>
      new Promise((done) => {
        v.addEventListener('seeked', done, { once: true });
        v.currentTime = 8;
      }),
  );
  await page.mouse.move(2, 2);
  await expectCapture(page, 'mes-moments.png', test.info());
});

test('un geste de molette passe une seule action, dans les deux sens', async ({ page }) => {
  await openMoments(page, { grid: false });
  const names = page.locator('article[data-offset="0"] video');
  const first = await names.getAttribute('aria-label');
  await page.mouse.move(500, 500);
  // Une rafale qui démarre doucement, comme sur un pavé tactile.
  for (const step of [1, 2, 20, 90, 60, 30, 5]) await page.mouse.wheel(0, step);
  await settled(page);
  const second = await names.getAttribute('aria-label');
  expect(second).not.toBe(first);
  await expect(page.locator('article[data-offset="-1"] video')).toHaveAttribute('aria-label', first ?? '');
  await expect(page.locator('article[data-offset="-1"] video')).toHaveJSProperty('paused', true);
  await page.waitForTimeout(250);
  await page.mouse.wheel(0, -100);
  await expect(names).toHaveAttribute('aria-label', first ?? '');
  // Rien avant la première.
  await page.waitForTimeout(250);
  await page.mouse.wheel(0, -100);
  await expect(names).toHaveAttribute('aria-label', first ?? '');
});

test('au clavier : flèche du bas, espace, puis clic sur l’action qui dépasse', async ({ page }) => {
  await openMoments(page, { grid: false });
  const label = () => current(page).locator('video').getAttribute('aria-label');
  const first = await label();
  await page.keyboard.press('ArrowDown');
  await expect.poll(label).not.toBe(first);
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
  await page.keyboard.press(' ');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', true);
  await settled(page);
  await page.mouse.click(400, 80);
  await expect.poll(label).toBe(first);
});

test('l’action tourne en boucle', async ({ page }) => {
  await openMoments(page, { grid: false });
  await expect.poll(() => time(page)).toBeGreaterThan(0.5);
  const end = await current(page).locator('video').evaluate((v: HTMLVideoElement) => (v.currentTime = v.duration - 0.4));
  await expect.poll(() => time(page)).toBeLessThan(end - 2);
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
});

test('appli réduite avant la fin du chargement : la vidéo attend le retour pour partir', async ({ page }) => {
  const hide = (hidden: boolean) =>
    page.evaluate((value) => {
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => value });
      document.dispatchEvent(new Event('visibilitychange'));
    }, hidden);
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await openMoments(page, { grid: false });
  await page.route('**/media/**', async (route) => {
    await held;
    await fulfillVideo(route, read('clip.webm'));
  });
  await page.reload();
  const video = current(page).locator('video');
  await expect(video).toHaveJSProperty('readyState', 0);
  await hide(true);
  release();
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState)).toBeGreaterThan(1);
  await expect(video).toHaveJSProperty('paused', true);
  await hide(false);
  await expect(video).toHaveJSProperty('paused', false);
});

test('étoile et son se règlent sur la vidéo ; le son vaut pour la suivante', async ({ page }) => {
  const { posted } = await openMoments(page, { grid: false });
  const star = page.getByRole('button', { name: /mes préférés$/ });
  const before = await star.getAttribute('aria-pressed');
  await star.click();
  await expect(star).toHaveAttribute('aria-pressed', before === 'true' ? 'false' : 'true');
  expect(posted).toHaveLength(1);
  await page.getByRole('button', { name: /le son$/ }).click();
  const muted = await current(page).locator('video').evaluate((v: HTMLVideoElement) => v.muted);
  await page.keyboard.press('PageDown');
  await expect(current(page).locator('video')).toHaveJSProperty('muted', muted);
});

test('plein écran : l’action seule, sans ses voisines', async ({ page }) => {
  await openMoments(page, { grid: false });
  await page.getByRole('button', { name: 'Plein écran' }).click();
  await expect.poll(() => page.evaluate(() => document.fullscreenElement !== null)).toBe(true);
  await expect(page.locator('article[data-offset="1"]')).toBeHidden();
  await page.keyboard.press('ArrowDown');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
  await expect(page.locator('article[data-offset="-1"]')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Plein écran' })).toBeFocused();
});

test('le carré ouvre la grille ; une carte revient en grand, dans la liste filtrée', async ({ page }) => {
  await openMoments(page, { grid: false });
  await page.getByRole('button', { name: 'Toutes les actions' }).click();
  await action(page, /^Batailles/).click();
  await cards(page).nth(1).getByRole('button', { name: /^Voir/ }).click();
  await expect(page.locator('article')).toHaveCount(2);
  await expect(current(page).locator('video')).toHaveAttribute('aria-label', /^Bataille/);
  await page.getByRole('button', { name: 'Toutes les actions' }).click();
  await action(page, /^Toutes/).click();
  await cards(page).last().getByRole('button', { name: /^Voir/ }).click();
  await expect(current(page)).toBeVisible();
  await page.getByRole('button', { name: 'Toutes les actions' }).click();
  // La grille revient où je l'ai quittée, et ses filtres aussi.
  await expect(cards(page).last()).toBeInViewport();
  await action(page, /^Batailles/).click();
  await cards(page).first().getByRole('button', { name: /^Voir/ }).click();
  // Le filtre est resté en place, et « Tout lire » part de la première.
  await page.getByRole('button', { name: 'Toutes les actions' }).click();
  await expect(cards(page)).toHaveCount(2);
  await page.getByRole('button', { name: 'Tout lire' }).click();
  await expect(page.locator('article[data-offset="1"]')).toHaveCount(1);
  await expect(page.locator('article[data-offset="-1"]')).toHaveCount(0);
});

test('sans action filmée, la page le dit', async ({ page }) => {
  await page.route('**/api/moments', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ format: 'iretro.moments-view', version: '1.0', moments: [] }) }),
  );
  await page.goto('/#/moments');
  await expect(page.getByText('Aucune belle action filmée pour l’instant.')).toBeVisible();
});

test('une vidéo absente du disque reste en pause au lieu de sembler se lire', async ({ page }) => {
  await openMoments(page);
  await page.route('**/media/**', (route) => route.fulfill({ status: 404 }));
  await page.getByRole('button', { name: /^Voir : / }).first().click();
  await expect(page.locator('article[data-offset="0"] [class*="paused"]')).toBeVisible();
});
