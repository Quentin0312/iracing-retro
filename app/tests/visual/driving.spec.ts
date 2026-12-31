import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { inventedDriving } from '../../src/catalogue/driving';
import { expectCapture, layoutProblems, loadFonts } from './layout';
import { fulfillVideo } from './media';

// La carte « Mon meilleur tour » de la page « Une course ». La course est celle de race.spec.ts ; les deux tours sont inventés
// autour du tracé d'Oulton Park : la vraie télémétrie n'est pas publique.
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

interface TestRace {
  map: { points: number[][] };
  corners: { id: string; apex_pct: number }[];
  videos: { summary: object[] };
}

const SLOWEST_KMH: Record<string, number> = { V1: 138, V2: 124, V3: 86, V4: 96, V5: 92, V6: 118, V7: 88 };
const race = JSON.parse(read('race.json').toString()) as TestRace;
const driving = inventedDriving(race.map.points, race.corners.map(({ id, apex_pct }) => ({ apex: apex_pct, kmh: SLOWEST_KMH[id] ?? 100 })), 4286);
const [mine, faster] = driving.laps;
/** Le mien, tel qu'un replay montre n'importe quelle voiture. */
const seen = { ...mine, data: 'any_car' as const, throttle: null, brake: null };

/** Le circuit vu d'au-dessus, dessiné d'après son tracé : la vraie photo n'est pas publique. La même image à trois finesses. */
const GROUND = { left_m: -720, top_m: 460, width_m: 1000, height_m: 1680 }; // autour du tracé
const photo = [0.8, 0.2, 0.1].map((m_per_px) => ({ path: `circuits/180/photo/${m_per_px * 100}.webp`, ...GROUND, m_per_px }));
const road = `M${race.map.points.map(([, x = 0, y = 0]) => `${x} ${-y}`).join('L')}Z`;
const layers = [
  [70, '#5c6b3a'], // l'herbe
  [15, '#c8c4bc'], // les vibreurs
  [15, '#a8322c', '3 3'],
  [12.6, '#d8d6d0'], // les lignes blanches
  [12, '#4a4845'],
].map(([width, colour, dash = '']) => `<path d="${road}" fill="none" stroke="${colour}" stroke-width="${width}" stroke-linejoin="round" stroke-dasharray="${dash}"/>`);
const drawn = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${GROUND.left_m} ${-GROUND.top_m} ${GROUND.width_m} ${GROUND.height_m}">${layers.join('')}</svg>`;

async function openLap(page: Page, laps = [mine, faster, seen], more: object = {}, videos: object = {}): Promise<void> {
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body: read('races.json') }));
  await page.route('**/api/races/*', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...race, videos: { ...race.videos, summary: [], ...videos }, driving: { ...driving, ...more, laps } }) }));
  await page.goto('/#/course');
  await loadFonts(page);
  await expect(map(page)).toBeVisible();
}

const map = (page: Page) => page.getByRole('group', { name: /^Ma trajectoire au tour/ });
const card = (page: Page) => page.locator('section', { has: page.getByRole('heading', { name: 'Mon meilleur tour', exact: true }) }).last();
const steps = (page: Page) => page.getByRole('group', { name: 'Virage montré' });
const tip = (page: Page) => card(page).locator('[class*="tip"]').filter({ hasText: 'km/h' });

async function compareWith(page: Page, name: string): Promise<void> {
  await card(page).getByRole('button', { name: 'Comparer' }).click();
  await page.locator('[popover]:popover-open').getByRole('button', { name }).click();
}

/** Pose la souris sur un freinage montré par la carte. */
async function readBraking(page: Page): Promise<void> {
  const room = await map(page).boundingBox();
  const boxes = await Promise.all((await map(page).locator('path[data-kind="braking"]').all()).map((braking) => braking.boundingBox()));
  const middles = boxes.flatMap((box) => (box ? [{ x: box.x + box.width / 2, y: box.y + box.height / 2 }] : []));
  const at = middles.find(({ x, y }) => room && x > room.x && x < room.x + room.width && y > room.y && y < room.y + room.height);
  if (!at) throw new Error('aucun freinage montré');
  await page.mouse.move(at.x, at.y);
}

test('mon meilleur tour correspond à sa capture de référence', async ({ page }) => {
  await openLap(page, [mine]);
  await expect(card(page)).toContainText('1:'); // le temps au tour
  await expect(card(page).getByRole('button', { name: 'Comparer' })).toHaveCount(0); // rien à comparer
  await expectCapture(page, 'une-course-meilleur-tour.png', test.info());
});

test('un virage de près, puis face à un autre pilote, correspondent à leurs captures de référence', async ({ page }) => {
  await openLap(page);
  await map(page).getByRole('button', { name: 'Shell Oils' }).click();
  await expect(steps(page)).toContainText('Shell Oils');
  await map(page).scrollIntoViewIfNeeded();
  await readBraking(page);
  await expect(tip(page)).toContainText('Freinage en ligne');
  await expectCapture(card(page), 'meilleur-tour-virage.png', test.info());
  await compareWith(page, 'Søren Holm');
  await readBraking(page);
  await expect(tip(page).getByRole('img', { name: /^Volant/ })).toHaveCount(2); // une ligne chacun
  await expect(card(page)).toContainText(/\+0,\d\d\ss/); // mon écart dans ce virage
  await expectCapture(card(page), 'meilleur-tour-compare.png', test.info());
  await steps(page).getByRole('button', { name: 'Tout le tour' }).click();
  await page.mouse.move(2, 2);
  await expect(card(page)).toContainText(/\+1,\d\d\ss/); // sur le tour
  await expect(map(page).getByRole('button', { name: /^Shell Oils ?\+0,\d\d$/ })).toBeVisible(); // et dans chaque virage
  await expectCapture(card(page), 'meilleur-tour-compare-tour.png', test.info());
});

test('de près, la photo du circuit devient plus fine', async ({ page }) => {
  const read = new Set<string>();
  await page.route('**/media/circuits/180/photo/*.webp', (route) => {
    read.add(path.basename(route.request().url(), '.webp'));
    return route.fulfill({ contentType: 'image/svg+xml', body: drawn });
  });
  await openLap(page, [mine, faster], { photo });
  await expect.poll(() => [...read]).toEqual(['80']); // de loin, la plus grossière suffit
  await map(page).getByRole('button', { name: 'Lodge' }).click();
  await expect.poll(() => [...read]).toEqual(['80', '20']);
  await compareWith(page, 'Søren Holm');
  await page.mouse.move(2, 2);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(card(page), 'meilleur-tour-photo.png', test.info());
});

const LODGE = race.corners.find(({ id }) => id === 'V7')?.apex_pct ?? 0;
/** Le film d'un tour : le clip de test (24 s), qui commence 15 s avant le point lent de Lodge. */
const filmed = (lap: typeof mine, start_s: number) => {
  const slowest = start_s + (lap.t_s?.[Math.round((LODGE * driving.length_m) / driving.step_m)] ?? 0);
  return { ...lap, start_s, video: { path: 'courses/test/tour.webm', start_s: slowest - 15, end_s: slowest + 9 } };
};
const films = (page: Page) => page.getByRole('dialog').locator('video');
const playing = (page: Page) => films(page).evaluateAll((all) => (all as HTMLVideoElement[]).map(({ currentTime, paused, muted }) => ({ currentTime, paused, muted })));

/** Lodge en vidéo : un clic sur mon freinage. */
async function watchLodge(page: Page, laps: (typeof mine)[], serve = true, videos: object = {}): Promise<void> {
  if (serve) await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await openLap(page, laps, {}, videos);
  await map(page).getByRole('button', { name: 'Lodge' }).click();
  await map(page).scrollIntoViewIfNeeded();
  await readBraking(page);
  await expect(map(page)).toHaveCSS('cursor', 'pointer');
  await page.mouse.down();
  await page.mouse.up();
  await expect(page.getByRole('dialog', { name: 'Lodge' })).toBeVisible();
}

test('un clic devant un virage lance nos deux vidéos, au même endroit de la piste', async ({ page }) => {
  await watchLodge(page, [filmed(mine, 100), seen, filmed(faster, 500)]);
  await expect(films(page)).toHaveCount(2);
  await expect.poll(async () => (await playing(page)).map(({ paused }) => paused)).toEqual([false, false]);
  expect((await playing(page)).map(({ muted }) => muted)).toEqual([false, true]); // un seul son, le mien
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Pause' }).click();
  // Un clic sur le tour déroulé ramène les deux voitures à cet endroit : le point lent est à 15 s de chaque film.
  const unrolled = dialog.getByRole('img', { name: /^Les deux tours déroulés/ });
  const box = await unrolled.boundingBox();
  if (!box) throw new Error('tour déroulé introuvable');
  await page.mouse.click(box.x + box.width * 0.4, box.y + 30);
  await expect(films(page).first()).toHaveJSProperty('seeking', false);
  await expect(films(page).last()).toHaveJSProperty('seeking', false);
  const cursors = await unrolled.locator('[class*="cursor"]').evaluateAll((all) => all.map((line) => Number(line.getAttribute('x1'))));
  expect(cursors).toHaveLength(2);
  expect(Math.abs((cursors[0] ?? 0) - (cursors[1] ?? 99))).toBeLessThan(3);
  await page.mouse.move(2, 2);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'meilleur-tour-videos.png', test.info(), { fullPage: false });
  // Une seconde de film en arrière : les deux reculent.
  const before = await playing(page);
  await page.keyboard.press('ArrowLeft');
  await expect.poll(async () => (await playing(page)).map(({ currentTime }, i) => Math.round(((before[i]?.currentTime ?? 0) - currentTime) * 10) / 10)).toEqual([1, 1]);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
});

test('les deux vidéos partent ensemble, même quand l’une met du temps à arriver', async ({ page }) => {
  // Relevé à chaque image, dès l'ouverture : l'une ne doit jamais avancer pendant que l'autre attend.
  await page.addInitScript(() => {
    const alone: number[] = [];
    Object.assign(window, { alone });
    const look = () => {
      const [one, two] = document.querySelectorAll<HTMLVideoElement>('dialog video');
      if (one && two && one.paused !== two.paused) alone.push(performance.now());
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
  const slow = filmed(faster, 500);
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.route('**/media/courses/test/lent.webm', async (route) => {
    await new Promise((done) => setTimeout(done, 800));
    await fulfillVideo(route, read('clip.webm'));
  });
  await watchLodge(page, [filmed(mine, 100), { ...slow, video: { ...slow.video, path: 'courses/test/lent.webm' } }], false);
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Pause' })).toBeVisible(); // la lecture est demandée
  expect((await playing(page)).map(({ paused }) => paused)).toEqual([true, true]);
  await expect.poll(async () => (await playing(page)).map(({ paused }) => paused)).toEqual([false, false]);
  expect(await page.evaluate(() => (window as unknown as { alone: number[] }).alone.length)).toBeLessThanOrEqual(1);
});

test('mon tour filmé à part passe avant la course entière, qui le remplace quand il manque', async ({ page }) => {
  const own = filmed(mine, 100);
  const full = [{ path: 'courses/test/course.webm', video_start_s: own.video.start_s, video_end_s: own.video.end_s }];
  await watchLodge(page, [own, filmed(faster, 500)], true, { full });
  await expect(films(page).first()).toHaveAttribute('src', /tour\.webm/);
  await page.goto('about:blank');
  await watchLodge(page, [{ ...own, video: null } as unknown as typeof mine, filmed(faster, 500)], true, { full });
  await expect(films(page).first()).toHaveAttribute('src', /course\.webm/);
});

test('son tour pas filmé : ses gestes suivent quand même ma vidéo', async ({ page }) => {
  await watchLodge(page, [filmed(mine, 100), faster]);
  await expect(films(page)).toHaveCount(1);
  await expect(page.getByRole('dialog')).toContainText('Tour pas filmé');
  const his = page.getByRole('dialog').getByRole('figure', { name: 'Søren Holm' });
  const first = await his.textContent();
  await expect.poll(() => his.textContent()).not.toBe(first);
});

test('sans aucun film, un clic devant un virage ne fait rien', async ({ page }) => {
  await openLap(page, [mine, faster]);
  await map(page).getByRole('button', { name: 'Lodge' }).click();
  await map(page).scrollIntoViewIfNeeded();
  await readBraking(page);
  await expect(map(page)).toHaveCSS('cursor', 'auto');
  await page.mouse.down();
  await page.mouse.up();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(steps(page)).toContainText('Lodge');
});

/** Tout le tour, puis chaque virage face à un autre pilote. */
async function everyCorner(page: Page, check: (shown: string) => Promise<void>): Promise<void> {
  await openLap(page);
  await expect(map(page).getByRole('button')).toHaveCount(race.corners.length); // chaque virage a son nom sur la carte
  await check('tour entier');
  await compareWith(page, 'Søren Holm');
  await map(page).getByRole('button', { name: 'Old Hall' }).locator('text').click(); // au téléphone, le nom peut être loin de son virage
  for (const { id } of race.corners) {
    await check(id);
    await steps(page).getByRole('button', { name: 'Virage suivant' }).click();
  }
  await expect(steps(page)).toContainText('Old Hall'); // le tour est fait
}

test('rien ne déborde ni ne se coupe, du tour entier à chaque virage', async ({ page }) => {
  await everyCorner(page, async (shown) => expect(await layoutProblems(page), shown).toEqual([]));
});

test('sur un écran de téléphone, la carte et ce qu’on y lit tiennent en largeur', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await everyCorner(page, async (shown) => {
    if (shown !== 'tour entier') {
      await map(page).scrollIntoViewIfNeeded();
      await readBraking(page);
      const [room, box] = await Promise.all([map(page).boundingBox(), tip(page).boundingBox()]);
      expect(room && box && box.x >= room.x - 1 && box.x + box.width <= room.x + room.width + 1, `${shown} : l'aide dépasse de la carte`).toBe(true);
    }
    const wide = await card(page).evaluate((element) => [...element.querySelectorAll('*')].filter((inner) => !inner.closest('svg svg, svg > *') && inner.checkVisibility() && inner.getBoundingClientRect().right > element.getBoundingClientRect().right + 1).map((inner) => inner.outerHTML.slice(0, 80)));
    expect(wide, shown).toEqual([]);
  });
});

test('la carte suit la fenêtre, plus étroite comme plus large', async ({ page }) => {
  await openLap(page);
  await compareWith(page, 'Søren Holm');
  for (const width of [900, 1500]) {
    await page.setViewportSize({ width, height: 900 });
    const room = async () => (await card(page).evaluate((element) => element.clientWidth)) - ((await map(page).boundingBox())?.width ?? 0);
    await expect.poll(room).toBeGreaterThanOrEqual(0);
    await expect.poll(room).toBeLessThan(60); // les marges de la carte
    expect(await layoutProblems(page)).toEqual([]);
  }
});

test('au clavier : les flèches parcourent le tour, Échap quitte le virage', async ({ page }) => {
  await openLap(page);
  await map(page).getByRole('button', { name: 'Lodge' }).press('Enter');
  await expect(steps(page)).toContainText('Lodge');
  await page.keyboard.press('ArrowRight'); // sans revenir à la carte : le nom pressé a disparu, elle a pris sa place
  const speed = async () => Number(/(\d+)\s*km\/h/.exec((await tip(page).textContent()) ?? '')?.[1]);
  const before = await speed();
  for (let i = 0; i < 40; i++) await page.keyboard.press('ArrowRight');
  expect(await speed()).toBeLessThan(before); // au freinage
  await page.keyboard.press('Escape');
  await expect(steps(page)).toHaveCount(0);
  await expect(tip(page)).toHaveCount(0);
  await map(page).getByRole('button', { name: 'Lodge' }).press('Enter');
  await steps(page).getByRole('button', { name: 'Tout le tour' }).press('Enter');
  await expect(map(page)).toBeFocused();
});

test('un clic sur le tour ouvre le virage qu’on y prend, sur la carte comme sur le tour déroulé', async ({ page }) => {
  await openLap(page);
  await compareWith(page, 'Moi, sans mes données');
  const unrolled = page.getByRole('img', { name: /^Les deux tours déroulés/ });
  await unrolled.scrollIntoViewIfNeeded();
  const box = await unrolled.boundingBox();
  if (!box) throw new Error('tour déroulé introuvable');
  await page.mouse.click(box.x + box.width * (race.corners.find(({ id }) => id === 'V6')?.apex_pct ?? 0), box.y + 30);
  await expect(steps(page)).toContainText('Druids');
  await steps(page).getByRole('button', { name: 'Tout le tour' }).click();
  await map(page).scrollIntoViewIfNeeded();
  await readBraking(page);
  await page.mouse.down();
  await page.mouse.up();
  await expect(steps(page)).toBeVisible();
});
