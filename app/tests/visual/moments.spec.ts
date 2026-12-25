import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';
import { fulfillVideo } from './media';

// Page « Mes moments » sur les vraies actions de la semaine d'Oulton Park (fixtures/moments.json, inspiré de
// week.json ; quelques petits plus ajoutés pour les voir tous, noms inventés). Chaque vidéo est le clip de test (24 s).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

async function openMoments(page: Page, { refuse = false } = {}): Promise<{ posted: unknown[] }> {
  const posted: unknown[] = [];
  await page.route('**/api/moments', (route) => route.fulfill({ contentType: 'application/json', body: read('moments.json') }));
  await page.route('**/api/moments/favorite', (route) => {
    posted.push(route.request().postDataJSON());
    return route.fulfill({ status: refuse ? 503 : 200, contentType: 'application/json', body: JSON.stringify(refuse ? { error: 'disque plein' } : {}) });
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.goto('/#/moments');
  await loadFonts(page);
  await expect(action(page, /^Toutes/)).toBeVisible();
  return { posted };
}

const action = (page: Page, name: RegExp) => page.getByRole('group', { name: 'Action' }).getByRole('button', { name });
const onlyFavorites = (page: Page) => page.getByRole('button', { name: 'Mes favoris seulement' });
const star = (page: Page) => page.getByRole('button', { name: /(dans|de) mes favoris$/ });
const menu = (page: Page, name: string) => page.getByRole('button', { name: new RegExp(`^${name}( :|$)`) });
const choose = async (page: Page, name: string, choice: RegExp) => {
  await menu(page, name).click();
  await page.getByRole('group', { name, exact: true }).getByRole('button', { name: choice }).click();
};
/** Une image toujours la même pour la capture : en pause, à un instant fixe. */
const freeze = (page: Page) =>
  current(page).locator('video').evaluate(
    (v: HTMLVideoElement) =>
      new Promise<void>((done) => {
        v.pause();
        v.addEventListener('seeked', () => requestAnimationFrame(() => requestAnimationFrame(() => done())), { once: true });
        v.currentTime = 8;
      }),
  );
const count = async (page: Page) => Number((await action(page, /^Toutes/).textContent())?.replace(/\D/g, ''));

test('le filtre par action réduit la liste et repart de la première', async ({ page }) => {
  await openMoments(page);
  await page.keyboard.press('ArrowDown');
  await action(page, /^Batailles/).click();
  await expect(current(page).locator('video')).toHaveAttribute('aria-label', /^Bataille/);
  await expect(page.locator('article[data-offset="-1"]')).toHaveCount(0);
});

test('mes favoris se retrouvent d’un clic ; une étoile retirée ne fait pas partir l’action', async ({ page }) => {
  await openMoments(page);
  const before = Number(await onlyFavorites(page).textContent());
  await onlyFavorites(page).click();
  await expect(action(page, /^Toutes/)).toHaveText(`Toutes${before}`);
  await expect(star(page)).toHaveAttribute('aria-pressed', 'true');
  await freeze(page);
  await expectCapture(page, 'mes-moments-favoris.png', test.info());
  const label = await current(page).locator('video').getAttribute('aria-label');
  await star(page).click();
  await expect(onlyFavorites(page)).toHaveText(String(before - 1));
  await expect(current(page).locator('video')).toHaveAttribute('aria-label', label ?? '');
});

test('la semaine se choisit par saison, avec sa date en gris, et s’enlève', async ({ page }) => {
  await openMoments(page);
  const total = await count(page);
  await menu(page, 'Semaine').click();
  await expect(page.getByRole('group', { name: 'Semaine' }).getByRole('button').first()).toBeFocused();
  expect(await layoutProblems(page)).toEqual([]);
  await freeze(page);
  await expectCapture(page, 'mes-moments-semaine.png', test.info());
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('group', { name: 'Semaine' })).toBeHidden();
  expect(await count(page)).toBe(3);
  await expect(current(page)).toContainText('Red Bull Ring');
  await page.getByRole('button', { name: 'Enlever le filtre Semaine' }).click();
  expect(await count(page)).toBe(total);
});

test('un choix qui contredit un autre filtre l’efface : jamais de page vide', async ({ page }) => {
  await openMoments(page);
  await choose(page, 'Circuit', /Red Bull Ring/);
  await choose(page, 'Voiture', /Formula 1600/);
  await expect(menu(page, 'Circuit')).toHaveText('Circuit');
  await choose(page, 'Course', /16 déc/);
  expect(await count(page)).toBe(3);
  expect(await layoutProblems(page)).toEqual([]);
  await choose(page, 'Semaine', /semaine 1(?!3)/);
  await choose(page, 'Circuit', /Oulton/);
  // Les quatre filtres posés à la fois tiennent dans la page.
  expect(await layoutProblems(page)).toEqual([]);
  await freeze(page);
  await expectCapture(page, 'mes-moments-filtres.png', test.info());
  await action(page, /^Batailles/).click();
  await expect(page.getByText('Aucune action ici.')).toBeVisible();
  // Plus de vidéo à l'écran : espace ne relance pas le son de la précédente.
  const offscreen = await page.evaluateHandle(() => {
    const played = { count: 0 };
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
      if (!this.isConnected) played.count += 1;
      return play.call(this);
    };
    return played;
  });
  await page.mouse.click(640, 900);
  await page.keyboard.press(' ');
  expect(await offscreen.evaluate((played) => played.count)).toBe(0);
  await page.getByRole('button', { name: 'Enlever les filtres' }).click();
  await expect(menu(page, 'Circuit')).toHaveText('Circuit');
  await expect(current(page)).toBeVisible();
});

test('Échap ferme la liste, et ses flèches ne changent pas d’action', async ({ page }) => {
  await openMoments(page);
  const label = await current(page).locator('video').getAttribute('aria-label');
  await menu(page, 'Course').click();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('PageDown');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('group', { name: 'Course' })).toBeHidden();
  await expect(current(page).locator('video')).toHaveAttribute('aria-label', label ?? '');
});

test('choisir des filtres ne déplace pas la vidéo, qui garde toute la largeur en 5:4', async ({ page }) => {
  await openMoments(page);
  const before = await current(page).boundingBox();
  if (page.viewportSize()?.width === 1280) expect(before?.width).toBe(1280);
  await choose(page, 'Semaine', /semaine 13/);
  expect(await current(page).boundingBox()).toEqual(before);
  await choose(page, 'Circuit', /Red Bull Ring/);
  await choose(page, 'Voiture', /Toyota GR86/);
  await choose(page, 'Course', /10 déc/);
  expect(await current(page).boundingBox()).toEqual(before);
  expect(await layoutProblems(page)).toEqual([]);
});

test('espace choisit dans la liste ouverte, sans mettre la vidéo en pause', async ({ page }) => {
  await openMoments(page);
  await menu(page, 'Circuit').click();
  await expect(page.getByRole('group', { name: 'Circuit' }).getByRole('button').first()).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press(' ');
  await expect(menu(page, 'Circuit')).toHaveText('Red Bull Ring');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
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
  await star(page).click();
  await star(page).click();
  await expect.poll(() => sent).toEqual([true, false]);
  expect(crossed).toBe(false);
});

test('une étoile que le serveur n’a pas gardée se retire et le dit, même après deux clics', async ({ page }) => {
  await openMoments(page, { refuse: true });
  await star(page).click();
  await expect(page.getByRole('alert')).toHaveText('Étoile pas gardée : disque plein');
  await expect(star(page)).toHaveAttribute('aria-pressed', 'false');
  await star(page).click();
  await star(page).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(star(page)).toHaveAttribute('aria-pressed', 'false');
});

const copyButton = (page: Page) => page.getByRole('button', { name: /^(Copier la vidéo|Copie de la vidéo|Vidéo copiée)$/ });

test('la vidéo d’une action se copie, et le bouton le dit', async ({ page }) => {
  await openMoments(page);
  const sent: unknown[] = [];
  let finish: () => void = () => undefined;
  await page.route('**/api/moments/share', async (route) => {
    sent.push(route.request().postDataJSON());
    await new Promise<void>((done) => (finish = done));
    await route.fulfill({ contentType: 'application/json', body: '{}' });
  });
  await copyButton(page).click();
  await expect(copyButton(page)).toBeDisabled();
  await expect.poll(() => sent.length).toBe(1);
  finish();
  await expect(page.getByRole('status')).toHaveText('Vidéo copiée');
  expect(sent).toEqual([{ id: (JSON.parse(read('moments.json').toString()) as { moments: { id: string }[] }).moments[0]?.id }]);
  expect(await layoutProblems(page)).toEqual([]);
  await freeze(page);
  await page.screenshot({ path: test.info().outputPath('copiee.png') });
  // L'action d'après n'est pas copiée.
  await page.keyboard.press('ArrowDown');
  await expect(copyButton(page)).toHaveAccessibleName('Copier la vidéo');
  await expect(page.getByRole('status')).toHaveText('');
});

test('une vidéo pas copiée le dit', async ({ page }) => {
  await openMoments(page);
  await page.route('**/api/moments/share', (route) => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: 'le presse-papiers est occupé, réessaie' }) }));
  await copyButton(page).click();
  await expect(page.getByRole('alert')).toHaveText('Vidéo pas copiée : le presse-papiers est occupé, réessaie');
  await expect(copyButton(page)).toBeEnabled();
});

const current = (page: Page) => page.locator('article[data-offset="0"]');
const time = (page: Page) => current(page).locator('video').evaluate((v: HTMLVideoElement) => v.currentTime);
/** Attend que la nouvelle action soit en place : la glissade est finie. */
const settled = (page: Page) => current(page).evaluate((e) => Promise.all(e.getAnimations().map((a) => a.finished)).then(() => undefined));

test('mes moments s’ouvre sur ma dernière action, en grand, qui joue seule', async ({ page }) => {
  await openMoments(page);
  await expect(current(page)).toContainText('Gonçalo');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
  expect(await layoutProblems(page)).toEqual([]);
  // La page ne défile pas, et la vidéo garde son format entier.
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  const box = await current(page).boundingBox();
  expect((box?.width ?? 0) / (box?.height ?? 1)).toBeCloseTo(16 / 9, 1);
  await freeze(page);
  await page.mouse.move(2, 2);
  await expectCapture(page, 'mes-moments.png', test.info());
});

test('un geste de molette passe une seule action, dans les deux sens', async ({ page }) => {
  await openMoments(page);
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
  await openMoments(page);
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
  await openMoments(page);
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
  await openMoments(page);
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
  const { posted } = await openMoments(page);
  const before = await star(page).getAttribute('aria-pressed');
  await star(page).click();
  await expect(star(page)).toHaveAttribute('aria-pressed', before === 'true' ? 'false' : 'true');
  expect(posted).toHaveLength(1);
  await page.getByRole('button', { name: /le son$/ }).click();
  const muted = await current(page).locator('video').evaluate((v: HTMLVideoElement) => v.muted);
  await page.keyboard.press('PageDown');
  await expect(current(page).locator('video')).toHaveJSProperty('muted', muted);
});

test('plein écran : l’action seule, sans ses voisines', async ({ page }) => {
  await openMoments(page);
  await page.getByRole('button', { name: 'Plein écran' }).click();
  await expect.poll(() => page.evaluate(() => document.fullscreenElement !== null)).toBe(true);
  await expect(page.locator('article[data-offset="1"]')).toBeHidden();
  await page.keyboard.press('ArrowDown');
  await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
  await expect(page.locator('article[data-offset="-1"]')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Plein écran' })).toBeFocused();
});

test('sans action filmée, la page le dit', async ({ page }) => {
  await page.route('**/api/moments', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ format: 'iretro.moments-view', version: '1.1', moments: [] }) }),
  );
  await page.goto('/#/moments');
  await expect(page.getByText('Aucune belle action filmée pour l’instant.')).toBeVisible();
});

test('une vidéo absente du disque le dit au lieu de rester noire', async ({ page }) => {
  await openMoments(page);
  await page.route('**/media/**', (route) => route.fulfill({ status: 404 }));
  await page.reload();
  await expect(current(page).getByText('Cette vidéo ne se lit pas.')).toBeVisible();
});

test('une action ajoutée par une analyse ne change pas celle que je regarde', async ({ page }) => {
  await openMoments(page);
  const total = await count(page);
  const watched = await current(page).getAttribute('aria-label');
  const doc = JSON.parse(read('moments.json').toString()) as { moments: { id: string }[] };
  const added = { ...doc.moments[2], id: 'nouvelle' };
  await page.unroute('**/api/moments');
  await page.route('**/api/moments', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...doc, moments: [added, ...doc.moments] }) }));
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(action(page, /^Toutes/)).toHaveText(`Toutes${total + 1}`);
  await expect(current(page)).toHaveAttribute('aria-label', watched ?? '');
  await page.keyboard.press('ArrowUp');
  await expect(page.locator('article[data-offset="-1"]')).toHaveCount(0);
});
