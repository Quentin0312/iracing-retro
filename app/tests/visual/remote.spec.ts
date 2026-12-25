import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';
import { fulfillVideo } from './media';

// Page web privée (docs/acces-distance.md) : la même interface, repérée par `data-remote`, avec une connexion, et
// toutes les vidéos qui se lisent sur le PC fixe une fois allumé. Le serveur du VPS est imité ici ; l'échange
// complet avec le vrai est essayé par tests/test_remote_sync.py.
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));
const RACE_ID = (JSON.parse(read('race.json').toString()) as { id: string }).id;

type Pc = { state: string; relay_online: boolean; eta_s: number | null };

interface Remote {
  /** Ce que répond /api/pc ; à changer pendant le test. */
  pc: Pc;
  signedIn: boolean;
  /** Les actions reçues, dans l'ordre. */
  posted: string[];
}

async function openRemote(page: Page, hash: string, options: Partial<Remote> = {}): Promise<Remote> {
  const remote: Remote = { pc: { state: 'off', relay_online: true, eta_s: null }, signedIn: true, posted: [], ...options };
  const json = (body: unknown, status = 200) => ({ status, contentType: 'application/json', body: Buffer.isBuffer(body) ? body : JSON.stringify(body) });
  await page.route(/127\.0\.0\.1:\d+\/$/, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace('<html', '<html data-remote') });
  });
  await page.route('**/api/**', (route) => {
    const { pathname } = new URL(route.request().url());
    if (route.request().method() === 'POST') remote.posted.push(pathname);
    if (pathname === '/api/session') {
      if (route.request().method() === 'GET') return route.fulfill(json({ signed_in: remote.signedIn }));
      remote.signedIn = (route.request().postDataJSON() as { password: string }).password === 'le bon';
      return route.fulfill(remote.signedIn ? json({ signed_in: true }) : json({ error: 'Mauvais mot de passe.' }, 401));
    }
    if (!remote.signedIn) return route.fulfill(json({ error: 'Appareil pas connecté.' }, 401));
    if (pathname === '/api/pc/wake') remote.pc = { state: 'waking', relay_online: true, eta_s: 50 };
    if (pathname.startsWith('/api/pc')) return route.fulfill(json({ since: null, ...remote.pc }));
    if (pathname === '/api/moments') {
      const view = JSON.parse(read('moments.json').toString()) as { moments: { id: string }[] };
      return route.fulfill(json({ ...view, moments: view.moments.map((m) => ({ ...m, image: `posters/${m.id}.jpg` })) }));
    }
    if (pathname === '/api/moments/favorite') return route.fulfill(json({}));
    if (pathname === '/api/races') return route.fulfill(json(read('races.json')));
    if (pathname.startsWith('/api/races/')) {
      const race = JSON.parse(read('race.json').toString()) as { videos: { summary: object[]; full: object[] } };
      race.videos = { ...race.videos, summary: [], full: [{ path: 'courses/test/course_entiere.webm', video_start_s: 30, video_end_s: null }] };
      return route.fulfill(json(race));
    }
    return route.fulfill(json({ error: 'adresse inconnue' }, 404));
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.route('**/media/posters/**', (route) => route.fulfill({ contentType: 'image/jpeg', body: read('poster.jpg') }));
  await page.goto(`/#/${hash}`);
  await loadFonts(page);
  return remote;
}

const RACE = `course/${encodeURIComponent(RACE_ID)}`;
const gate = (page: Page, name: string) => page.locator('[data-video-player]').getByRole('button', { name, exact: true });
const video = (page: Page) => page.getByLabel('Vidéo de la course');
const current = (page: Page) => page.locator('article[data-offset="0"]');
const freeze = async (page: Page) => {
  // la suivante montre le début de sa vidéo, plus l'image qui l'attendait
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2 && !v.seeking));
  await current(page).locator('video').evaluate(
    (v: HTMLVideoElement) =>
      new Promise<void>((done) => {
        v.pause();
        v.addEventListener('seeked', () => requestAnimationFrame(() => requestAnimationFrame(() => done())), { once: true });
        v.currentTime = 8;
      }),
  );
};

test('le mot de passe se tape une fois, un mauvais est refusé', async ({ page }) => {
  await openRemote(page, 'courses', { signedIn: false });
  const password = page.getByLabel('Mot de passe');
  await expect(password).toBeFocused();
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'distance-connexion.png', test.info());
  await password.fill('un mauvais');
  await password.press('Enter');
  await expect(page.getByRole('alert')).toHaveText('Mauvais mot de passe.');
  await password.fill('le bon');
  await password.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Mes courses' })).toBeVisible();
});

test('un appareil retiré revient à l’écran de connexion', async ({ page }) => {
  const remote = await openRemote(page, 'courses');
  await expect(page.getByRole('heading', { level: 1, name: 'Mes courses' })).toBeVisible();
  remote.signedIn = false;
  await page.getByRole('button', { name: 'Mes moments' }).click();
  await expect(page.getByLabel('Mot de passe')).toBeVisible();
});

test('sur un ordinateur : les pages de consultation, sans Analyses ni Réglages', async ({ page }) => {
  await openRemote(page, 'reglages');
  await expect(page.getByRole('navigation').getByRole('button')).toHaveText(['Mes courses', 'Une course', 'La semaine', 'Mes moments']);
  await expect(page.getByRole('heading', { level: 1, name: 'Mes courses' })).toBeVisible();
});

test('PC éteint : un bouton l’allume, l’anneau avance, puis la vidéo part toute seule', async ({ page }) => {
  await page.clock.install();
  const remote = await openRemote(page, RACE);
  await expect(gate(page, 'Allumer le PC')).toBeEnabled();
  await expect(video(page)).toHaveCount(0);
  // le reste de la course se parcourt sans lui, et rien ne lui est demandé
  await expect(page.locator('video')).toHaveCount(0);
  await expect(page.getByRole('img', { name: /^Carte du circuit/ })).toBeVisible();
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'distance-pc-eteint.png', test.info());
  await gate(page, 'Allumer le PC').click();
  await expect(gate(page, 'Le PC s’allume')).toBeDisabled();
  await expect(page.getByRole('status')).toHaveText('50 s');
  remote.pc = { state: 'waking', relay_online: true, eta_s: 20 };
  await page.clock.runFor(2_000);
  await expect(page.getByRole('status')).toHaveText('20 s');
  await expectCapture(page, 'distance-pc-s-allume.png', test.info());
  remote.pc = { state: 'on', relay_online: true, eta_s: null };
  await page.clock.runFor(2_000);
  await expect(video(page)).toHaveJSProperty('paused', false);
  await expect.poll(() => remote.posted).toContain('/api/pc/watching');
  // en pause depuis longtemps : le PC a le droit de s'éteindre
  await video(page).evaluate((v: HTMLVideoElement) => v.pause());
  await expect(page.locator('[data-video-player]').getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  await page.clock.runFor(31 * 60_000);
  const told = remote.posted.length;
  await page.clock.runFor(5 * 60_000);
  expect(remote.posted).toHaveLength(told);
});

test('la vignette de mon passage attend le PC, puis montre son image', async ({ page }) => {
  await page.clock.install();
  const remote = await openRemote(page, RACE);
  const thumb = page.getByRole('button', { name: /^Voir mon passage/ });
  await thumb.scrollIntoViewIfNeeded();
  await expect(thumb.locator('svg')).toBeVisible();
  await expect(thumb.locator('video')).toHaveCount(0);
  remote.pc = { state: 'on', relay_online: true, eta_s: null };
  await page.clock.runFor(16_000);
  await expect(thumb.locator('video')).toHaveCount(1);
});

test('le bouton Lecture allume aussi le PC éteint', async ({ page }) => {
  const remote = await openRemote(page, RACE);
  await expect(gate(page, 'Allumer le PC')).toBeEnabled();
  await page.locator('[data-video-player]').getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect(gate(page, 'Le PC s’allume')).toBeVisible();
  expect(remote.posted).toEqual(['/api/pc/wake']);
});

test('un trou de réseau ne coupe pas la vidéo en cours', async ({ page }) => {
  await page.clock.install();
  await openRemote(page, RACE, { pc: { state: 'on', relay_online: true, eta_s: null } });
  await expect(video(page)).toBeVisible();
  let asked = 0;
  await page.route('**/api/pc', (route) => {
    asked += 1;
    return route.abort();
  });
  await page.clock.runFor(30_000);
  await expect.poll(() => asked).toBe(1);
  await expect(video(page)).toBeVisible();
  // toujours rien : là, il est injoignable
  for (const n of [2, 3]) {
    await page.clock.runFor(5_000);
    await expect.poll(() => asked).toBe(n);
  }
  await expect(page.getByRole('status')).toHaveText('Pas de connexion');
});

test('PC déjà allumé : la vidéo est là, sans se lancer', async ({ page }) => {
  await openRemote(page, RACE, { pc: { state: 'on', relay_online: true, eta_s: null } });
  await expect(video(page)).toHaveJSProperty('paused', true);
});

for (const [name, pc, text, button] of [
  ['raté', { state: 'failed', relay_online: true, eta_s: null }, 'Le PC ne s’est pas allumé', 'Réessayer'],
  ['sans ESP32', { state: 'off', relay_online: false, eta_s: null }, 'L’ESP32 ne répond pas', null],
] as const) {
  test(`PC pas allumé, ${name} : l’écran le dit`, async ({ page }) => {
    await openRemote(page, RACE, { pc });
    await expect(page.getByRole('status')).toHaveText(text);
    if (button) await expect(gate(page, button)).toBeEnabled();
    else await expect(gate(page, 'Allumer le PC')).toBeDisabled();
    await expectCapture(page.locator('[data-video-player]'), `distance-pc-${name === 'raté' ? 'rate' : 'sans-esp32'}.png`, test.info());
  });
}

// Un téléphone : une seule taille suffit, pas une par écran d'ordinateur.
test.describe('téléphone', () => {
  test.skip(({ viewport }) => viewport?.width === 1920, 'déjà essayé');
  test.use({ hasTouch: true, isMobile: true });

  const upright = { width: 412, height: 915 };
  const sideways = { width: 915, height: 412 };

  const on: Pc = { state: 'on', relay_online: true, eta_s: null };

  test('PC éteint : mes moments en images, le bouton l’allume, puis la vidéo part toute seule', async ({ page }) => {
    await page.clock.install();
    await page.setViewportSize(upright);
    const remote = await openRemote(page, 'courses');
    await expect(gate(page, 'Allumer le PC')).toBeEnabled();
    await expect(page.locator('video')).toHaveCount(0);
    expect(await layoutProblems(page)).toEqual([]);
    await expectCapture(page, 'distance-telephone-pc-eteint.png', test.info(), { fullPage: false });
    // tout se parcourt et se garde sans lui
    await page.locator('article[data-offset="2"]').tap();
    await expect(page.locator('article[data-offset="-1"]')).toHaveCount(1);
    await page.getByRole('button', { name: /(dans|de) mes favoris$/ }).tap();
    await expect.poll(() => remote.posted).toEqual(['/api/moments/favorite']);
    await gate(page, 'Allumer le PC').tap();
    await expect(page.getByRole('status')).toHaveText('50 s');
    remote.pc = on;
    await page.clock.runFor(2_000);
    await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
    await expect(page.getByRole('status')).toHaveCount(0);
    await expect.poll(() => remote.posted).toContain('/api/pc/watching');
    // la suivante se prépare, les autres ne chargent rien
    await expect(page.locator('video')).toHaveCount(2);
    // la même en boucle depuis longtemps, sans un geste : elle s'arrête, le PC a le droit de s'éteindre
    await page.clock.fastForward(31 * 60_000);
    await expect(current(page).locator('video')).toHaveJSProperty('paused', true);
    const told = remote.posted.length;
    await page.clock.runFor(3 * 60_000);
    expect(remote.posted).toHaveLength(told);
    // un appui la relance, et le PC reste allumé
    await current(page).locator('video').tap();
    await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
    await expect.poll(() => remote.posted.length).toBeGreaterThan(told);
  });

  test('Mes moments seulement, tenu en hauteur : celui qui joue, les suivants dessous', async ({ page }) => {
    await page.setViewportSize(upright);
    const remote = await openRemote(page, 'courses', { pc: on });
    await expect(current(page).locator('video')).toHaveJSProperty('paused', false);
    await expect(page.getByRole('navigation')).toHaveCount(0);
    expect(await layoutProblems(page)).toEqual([]);
    await freeze(page);
    await expectCapture(page, 'distance-telephone.png', test.info(), { fullPage: false });
    await page.locator('article[data-offset="2"]').tap();
    await expect(page.locator('article[data-offset="-1"]')).toHaveCount(1);
    await page.getByRole('button', { name: /(dans|de) mes favoris$/ }).tap();
    await expect.poll(() => remote.posted).toContain('/api/moments/favorite');
  });

  test('mes favoris d’un appui ; rien à copier, le presse-papiers est celui du PC', async ({ page }) => {
    await page.setViewportSize(upright);
    await openRemote(page, 'moments', { pc: on });
    const star = page.getByRole('button', { name: 'Mes favoris seulement' });
    await star.tap();
    await expect(star).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('button', { name: 'Copier la vidéo' })).toHaveCount(0);
    expect(await layoutProblems(page)).toEqual([]);
    await freeze(page);
    await expectCapture(page, 'distance-telephone-favoris.png', test.info(), { fullPage: false });
  });

  test('les filtres : les actions défilent, le reste est dans un volet', async ({ page }) => {
    await page.setViewportSize(upright);
    await openRemote(page, 'moments', { pc: on });
    await page.getByRole('button', { name: 'Filtres' }).tap();
    await expect(page.getByRole('group', { name: 'Filtres' })).toBeVisible();
    expect(await layoutProblems(page)).toEqual([]);
    await freeze(page);
    await expectCapture(page, 'distance-telephone-filtres.png', test.info(), { fullPage: false });
  });

  test('à l’horizontale : la vidéo seule, sur toute la hauteur', async ({ page }) => {
    await page.setViewportSize(sideways);
    await openRemote(page, 'moments');
    await expect(gate(page, 'Allumer le PC')).toBeEnabled();
    await expectCapture(page, 'distance-telephone-horizontal-pc-eteint.png', test.info(), { fullPage: false });
    await openRemote(page, 'moments', { pc: on });
    await page.reload();
    await expect(page.getByRole('group', { name: 'Action' })).toBeHidden();
    const box = await current(page).boundingBox();
    expect(box?.height).toBeGreaterThan(400);
    await freeze(page);
    await expectCapture(page, 'distance-telephone-horizontal.png', test.info(), { fullPage: false });
  });

  test('un glissement du doigt passe à la suivante, puis revient, dans les deux sens du téléphone', async ({ page, context }) => {
    const touch = await context.newCDPSession(page);
    const swipe = async (from: number, to: number) => {
      await touch.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: 200, y: from }] });
      for (const y of [from + (to - from) / 2, to]) await touch.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: 200, y }] });
      await touch.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    };
    const shown = () => current(page).getAttribute('aria-label');
    for (const size of [upright, sideways]) {
      await page.setViewportSize(size);
      await openRemote(page, 'moments');
      await expect(current(page)).toHaveCount(1);
      const first = await shown();
      await swipe(300, 150);
      await expect(page.locator('article[data-offset="-1"]')).toHaveCount(1);
      expect(await shown()).not.toBe(first);
      await swipe(150, 300);
      await expect(page.locator('article[data-offset="-1"]')).toHaveCount(0);
      expect(await shown()).toBe(first);
    }
  });

  test('connexion', async ({ page }) => {
    await page.setViewportSize(upright);
    await openRemote(page, 'moments', { signedIn: false });
    await expect(page.getByLabel('Mot de passe')).toBeVisible();
    expect(await layoutProblems(page)).toEqual([]);
    await expectCapture(page, 'distance-telephone-connexion.png', test.info(), { fullPage: false });
  });
});
