import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';
import { fulfillVideo, playedFrames, recordPlayback } from './media';

// Page « Une course » sur la vraie course d'Oulton Park des tests Python (tests/donnees/oulton_park),
// telle que le serveur local la sert (fixtures/race.json, produit par iretro.race_view). Le tracé du
// circuit est celui d'Oulton Park, comme dans week.json (cette trace ne donne pas le cap) et la vidéo est un clip de test qui écrit
// le temps de session sur l'image (fixtures/clip.webm, de 370 à 394 s).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

interface Passage {
  file: string;
  from: number;
  to: number;
}

interface TestRace {
  id: string;
  videos: { summary: object[]; full: object[]; highlights: { start_s: number; end_s: number }[] };
  map: { sectors: number[] };
  weather: { wind_from_deg: number };
  moments: { id: string; kind: string; part_of: string | null; counted: boolean | null; lap: number | null; peak_s: number }[];
  laps: { n: number; time_s: number | null; pit: boolean; clean: boolean; sectors_s: number[]; best_sectors: boolean[] }[];
  winner: { laps: { n: number; time_s: number | null; stance: string | null; pit: boolean; clean: boolean }[] };
}

async function openRace(page: Page, options: { video?: boolean; full?: boolean | 'from-start'; passages?: Passage[]; highlights?: [number, number][]; windFromDeg?: number; sectors?: number[]; winnerPressed?: boolean; pitLap?: number; winnerPitLap?: number; busyLap?: boolean } = {}): Promise<void> {
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body: read('races.json') }));
  await page.route('**/api/races/*', (route) => {
    const race = JSON.parse(read('race.json').toString()) as TestRace;
    race.id = decodeURIComponent(route.request().url().split('/').pop() ?? race.id);
    if (options.windFromDeg !== undefined) race.weather.wind_from_deg = options.windFromDeg;
    if (options.sectors) race.map.sectors = options.sectors;
    if (options.winnerPressed) race.winner.laps = race.winner.laps.map((lap) => ({ ...lap, time_s: lap.n === 3 ? 100 : lap.time_s, stance: 'pressed' })); // le tour 3 au ras de l'axe
    if (options.busyLap) {
      // Un tour de bagarre : douze places gagnées et perdues dans le tour 3, sur un circuit à sept secteurs.
      const pass = race.moments.find((m) => m.kind === 'overtaken');
      race.moments.push(...Array.from({ length: 12 }, (_, i) => ({ ...pass, id: `b${i}`, kind: i % 2 ? 'overtake' : 'overtaken', tags: [], part_of: null, counted: true, lap: 3, peak_s: 265 + 8 * i }) as TestRace['moments'][number]));
      race.laps = race.laps.map((lap) => ({ ...lap, sectors_s: [15.24, 13.972, 18.703, 13.278, 20.676, 13.342, 13.458], best_sectors: Array.from({ length: 7 }, () => false) }));
    }
    if (options.pitLap) race.laps = race.laps.map((lap) => (lap.n === options.pitLap ? { ...lap, time_s: 231.195, pit: true, clean: false } : lap));
    if (options.winnerPitLap) race.winner.laps = race.winner.laps.map((lap) => (lap.n === options.winnerPitLap ? { ...lap, time_s: 200.3, pit: true, clean: false } : lap));
    if (!options.video) race.videos.summary = [];
    // Passages du résumé choisis par le test ; chaque fichier est le clip de test, posé à 370 s de session.
    if (options.passages) {
      race.videos.summary = options.passages.map(({ file, from, to }, i) => ({
        id: `p${i}`,
        path: `courses/test/${file}`,
        moments: [],
        start_s: from,
        end_s: to,
        video_start_s: 370,
      }));
    }
    // Course entière de test : le même clip (24 s), posé à 370 s de session, ou au départ pour montrer toute la course.
    if (options.full) race.videos.full = [{ path: 'courses/test/course_entiere.webm', video_start_s: options.full === 'from-start' ? 30 : 370, video_end_s: null }];
    if (options.highlights) race.videos.highlights = options.highlights.map(([start_s, end_s]) => ({ start_s, end_s }));
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(race) });
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.goto('/#/course');
  await loadFonts(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Oulton Park · Ray Formula 1600');
  await expect(page.getByRole('img', { name: /^Carte du circuit/ })).toBeVisible();
}

const winnerChart = (page: Page) => page.getByRole('group', { name: /Mon chrono face au vainqueur/ });
/** Mes moments, posés sur la vidéo. */
const strip = (page: Page) => page.getByRole('group', { name: 'Mes moments sur la vidéo' });
const AVOIDED = /^J’évite l’incident de Gonçalo Ferreira Costa/;

test('une course sans vidéo correspond à sa capture de référence', async ({ page }) => {
  await openRace(page);
  await expectCapture(page, 'une-course.png', test.info());
});

test('une course avec sa vidéo correspond à sa capture de référence', async ({ page }) => {
  await openRace(page, { full: 'from-start' });
  await page.getByRole('slider', { name: 'Avancer dans la vidéo' }).fill('14');
  await expect(page.locator('video')).toHaveJSProperty('seeking', false);
  await expect(page.locator('[data-video-player]')).toContainText('0:14 /'); // l'instant demandé, pas la seconde d'avant
  await expect(page.locator('[data-video-player]')).toContainText('Départ en P3');
  // La vignette de mon passage, en bas de page, ne se charge qu'à l'approche de l'écran.
  await page.getByRole('button', { name: /^Voir mon passage/ }).scrollIntoViewIfNeeded();
  await expect.poll(() => page.getByRole('button', { name: /^Voir mon passage/ }).locator('video').evaluate((v: HTMLVideoElement) => v.readyState)).toBeGreaterThan(1);
  await page.evaluate(() => scrollTo(0, 0));
  await expectCapture(page, 'une-course-lecteur.png', test.info());
});

test('le lecteur réduit aux moments forts correspond à sa capture de référence', async ({ page }) => {
  await openRace(page, { full: 'from-start' });
  await highlightsOnly(page);
  await expect(page.locator('video')).toHaveJSProperty('seeking', false);
  await page.mouse.move(2, 2);
  await expectCapture(page, 'une-course-moments-forts.png', test.info(), { fullPage: false });
});

test('un virage de la carte montre nos deux pilotages, et la vidéo de mon passage les suit', async ({ page }) => {
  await openRace(page, { full: 'from-start' });
  await expect(page.getByRole('heading', { name: 'Nos pilotages à Cascades' })).toBeVisible(); // le plus coûteux d'emblée
  await page.getByRole('button', { name: /^Shell Oils : \+0,26 s par tour/ }).click();
  await expect(page.getByRole('heading', { name: 'Nos pilotages à Shell Oils' })).toBeVisible();
  await expect(page.getByRole('img', { name: /^Moi : freinage 134 m avant/ })).toBeVisible();
  await expect(page.getByRole('img', { name: /^Mark Dawson3 : freinage 123 m avant/ })).toBeVisible();
});

/** La course, avec une vidéo qui montre mon passage à Cascades. */
async function openPassage(page: Page): Promise<void> {
  await openRace(page, { full: true }); // le clip commence dans mon tour 4
  await page.route('**/api/races/*', async (route) => {
    const race = JSON.parse(read('race.json').toString()) as TestRace & { reference: { my_lap: number } };
    race.reference.my_lap = 4;
    race.videos.full = [{ path: 'courses/test/course_entiere.webm', video_start_s: 370, video_end_s: null }];
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(race) });
  });
  await page.reload();
}

test('dans chaque virage, les mots au-dessus de nos gestes ne se touchent pas', async ({ page }) => {
  await openRace(page);
  const corners = page.getByRole('button', { name: /s par tour face à Mark Dawson3$/ });
  await expect(corners).toHaveCount(7);
  for (const corner of await corners.all()) {
    await corner.dispatchEvent('click');
    // Le mot lui-même, sans la marge de son cadre.
    const words = await page.getByText(/^(Freinage|Trail|Reprise|Point lent|Sortie)$/).evaluateAll((all) =>
      all.map((word) => {
        const text = document.createRange();
        text.selectNodeContents(word);
        const { left, right } = text.getBoundingClientRect();
        return { word: word.textContent, left, right };
      }),
    );
    expect(words.length).toBeGreaterThan(1);
    words.sort((a, b) => a.left - b.left);
    words.slice(1).forEach((word, i) => expect(word.left, `${words[i]?.word} puis ${word.word}`).toBeGreaterThan((words[i]?.right ?? Infinity) + 3));
  }
});

test('mon passage en vidéo correspond à sa capture de référence', async ({ page }) => {
  await openPassage(page);
  await page.getByRole('button', { name: 'Voir mon passage à Cascades' }).click();
  const dialog = page.getByRole('dialog');
  const video = dialog.locator('video');
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0);
  await dialog.getByRole('button', { name: 'Pause' }).click();
  await dialog.getByRole('slider', { name: 'Avancer dans la vidéo' }).fill('4');
  await expect(video).toHaveJSProperty('seeking', false);
  // Ma voiture passe sous les mots sans les couvrir (à l'interligne près).
  const word = await dialog.getByText('Reprise').boundingBox();
  const car = await dialog.getByRole('img', { name: /^Moi : freinage/ }).locator('svg path').boundingBox();
  expect(car?.y).toBeGreaterThan(word ? word.y + word.height - 2 : Infinity);
  await page.mouse.move(2, 2);
  await expectCapture(page, 'une-course-passage.png', test.info(), { fullPage: false });
});

test('en pause, un saut fait aussitôt ne relance pas la vidéo', async ({ page }) => {
  await openRace(page, { full: true });
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  const video = page.locator('[data-video-player] video');
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0);
  // Les deux gestes se suivent avant que le navigateur n'annonce la pause.
  await page.locator('[data-video-player]').evaluate(async (player) => {
    player.querySelector<HTMLButtonElement>('button[aria-label="Pause"]')?.click();
    await Promise.resolve();
    const slider = player.querySelector<HTMLInputElement>('input[type="range"][aria-label="Avancer dans la vidéo"]');
    if (!slider) throw new Error('barre de lecture absente');
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(slider, '4');
    slider.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await expect(video).toHaveJSProperty('seeking', false);
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(3.5);
  await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  await expect(video).toHaveJSProperty('paused', true);
});

test('l’en-tête, l’image et les commandes tiennent dans l’écran', async ({ page }) => {
  await openRace(page, { full: true });
  const bottom = await page.locator('[data-video-player]').evaluate((e) => e.getBoundingClientRect().bottom);
  expect(bottom).toBeLessThanOrEqual(page.viewportSize()?.height ?? 0);
});

test('l’image va d’un bord à l’autre du lecteur, en fenêtre et en plein écran : aucun calque sur du noir', async ({ page }) => {
  await openRace(page, { full: true });
  const player = page.locator('[data-video-player]');
  const problems = () =>
    player.evaluate((root) => {
      const box = (selector: string) => root.querySelector(selector)?.getBoundingClientRect() ?? new DOMRect();
      const video = box('video');
      const out: string[] = [];
      if (Math.abs(video.width / video.height - 16 / 9) > 0.01) out.push(`image de ${video.width}×${video.height}`);
      for (const layer of root.querySelectorAll('[data-layer]')) {
        const r = layer.getBoundingClientRect();
        if (r.left < video.left || r.right > video.right || r.top < video.top || r.bottom > video.bottom) out.push(`calque « ${layer.getAttribute('data-layer')} » hors de l’image`);
      }
      // Le cadre de la carte suit la forme du circuit : pas de vide qui cache des voitures.
      const map = root.querySelector<SVGSVGElement>('[data-layer="map"] svg');
      const { width: w = 0, height: h = 1 } = map?.viewBox.baseVal ?? {};
      if (Math.abs(box('[data-layer="map"] svg').width / box('[data-layer="map"] svg').height - w / h) > 0.02) out.push('du vide autour du circuit');
      const rail = box('input[type="range"]');
      if (box('[data-layer="moments"]').bottom > rail.top + 1) out.push('mes moments passent sous la barre de lecture');
      if (rail.bottom > innerHeight) out.push('barre de lecture hors de l’écran');
      return out;
    });
  await expect(player.locator('[data-layer]')).toHaveCount(3);
  expect(await problems()).toEqual([]);
  await page.getByRole('button', { name: 'Plein écran' }).click();
  await expect.poll(() => player.evaluate((e) => document.fullscreenElement === e && e.clientHeight === innerHeight)).toBe(true);
  await expect.poll(problems).toEqual([]); // l’image prend sa nouvelle taille un instant après
  const { width, height } = await player.locator('video').evaluate((v) => v.getBoundingClientRect());
  const screen = await page.evaluate(() => ({ width: innerWidth, height: innerHeight }));
  expect(Math.round(width) === screen.width || Math.round(height) === screen.height).toBe(true);
});

// Les sept secteurs d'iRacing à Oulton Park, et des vents de tous les côtés.
for (const windFromDeg of [0, 45, 90, 135, 180, 225, 270, 315]) {
  test(`un vent de ${windFromDeg} degrés ne met sa pointe ni sur un nom de secteur ni sur la flèche du sens de la course`, async ({ page }) => {
    await openRace(page, { windFromDeg, sectors: [0, 0.1373, 0.279, 0.4502, 0.5615, 0.7378, 0.8794] });
    const map = page.getByRole('img', { name: /^Carte du circuit/ });
    const gaps = await map.evaluate((svg) => {
      const onScreen = (el: SVGGraphicsElement, x: number, y: number) => new DOMPoint(x, y).matrixTransform(el.getScreenCTM() ?? undefined);
      const winds = [...svg.querySelectorAll<SVGPathElement>('linearGradient + path')].map((path) => {
        const box = path.getBBox();
        const line = Array.from({ length: 401 }, (_, k) => onScreen(path, box.x + (box.width * k) / 400, 0));
        const end = line.at(-1) ?? new DOMPoint();
        // La partie bien visible, et la pointe (le corps s'arrête 8 px avant elle).
        return { bright: line.slice(160), tip: line.filter((p) => Math.hypot(p.x - end.x, p.y - end.y) < 30) };
      });
      const arrow = [...svg.querySelectorAll<SVGPathElement>('path')].find((path) => path.querySelector('title')?.textContent === 'Sens de la course');
      if (!arrow) throw new Error('flèche du sens de la course absente');
      const length = arrow.getTotalLength();
      const parts = Array.from({ length: 41 }, (_, k) => arrow.getPointAtLength((length * k) / 40)).map((p) => {
        const at = onScreen(arrow, p.x, p.y);
        return { left: at.x, right: at.x, top: at.y, bottom: at.y };
      });
      const names = [...svg.querySelectorAll('text')].map((text) => text.getBoundingClientRect());
      const nearest = (points: DOMPoint[], boxes: { left: number; right: number; top: number; bottom: number }[]) =>
        Math.min(
          ...points.flatMap((p) => boxes.map((b) => Math.hypot(Math.max(b.left - p.x, p.x - b.right, 0), Math.max(b.top - p.y, p.y - b.bottom, 0)))),
        );
      return { winds: winds.length, names: names.length, toName: nearest(winds.flatMap((w) => w.tip), names), toDirection: nearest(winds.flatMap((w) => w.bright), parts) };
    });
    expect(gaps.names).toBe(7);
    expect(gaps.winds).toBeGreaterThanOrEqual(3);
    expect(gaps.toName, 'écart avec le nom de secteur le plus proche, en pixels').toBeGreaterThan(2);
    expect(gaps.toDirection, 'écart avec la flèche du sens de la course, en pixels').toBeGreaterThan(4);
  });
}

test('un signe au bas du graphique ne touche pas les numéros de tour', async ({ page }) => {
  await openRace(page, { winnerPressed: true });
  const { labels, ticks } = await winnerChart(page).evaluate((chart) => ({
    labels: [...chart.querySelectorAll('[data-point-label]')].map((el) => el.getBoundingClientRect().bottom),
    ticks: [...chart.querySelectorAll('[class*="xTick"]')].map((el) => el.getBoundingClientRect().top),
  }));
  expect(labels.length).toBeGreaterThan(8); // un écart à chacun de mes tours, un signe à chacun des siens
  expect(Math.max(...labels), 'le signe le plus bas reste au-dessus des graduations').toBeLessThan(Math.min(...ticks));
});

test('sur la carte, mon point est orange et au-dessus des autres voitures', async ({ page }) => {
  await openRace(page);
  const map = page.getByRole('img', { name: /^Carte du circuit/ });
  const circles = map.locator('circle:has(title)');
  const info = await circles.evaluateAll((nodes) =>
    nodes.map((n) => ({ title: n.querySelector('title')?.textContent ?? '', fill: getComputedStyle(n).fill })),
  );
  const mine = info.findIndex((c) => c.title === 'Moi');
  expect(mine, 'ma voiture est sur la carte').toBeGreaterThanOrEqual(0);
  expect(mine, 'ma voiture est dessinée en dernier, donc au-dessus').toBe(info.length - 1);
  const accent = await page.evaluate(() => {
    const probe = document.createElement('i');
    probe.style.color = 'var(--color-accent)';
    document.body.append(probe);
    const color = getComputedStyle(probe).color;
    probe.remove();
    return color;
  });
  expect(info[mine]?.fill).toBe(accent);
  // Les autres voitures restent neutres.
  for (const other of info.filter((_, i) => i !== mine)) expect(other.fill).not.toBe(accent);
});

test('une course : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openRace(page);
  expect(await layoutProblems(page)).toEqual([]);
  await openRace(page, { video: true });
  expect(await layoutProblems(page)).toEqual([]);
});

test('le tableau des tours s’ouvre au clic ; un clic sur un tour le lance', async ({ page }) => {
  await openRace(page, { full: true });
  await expect(page.getByRole('table', { name: /Mes tours/ })).toHaveCount(0);
  await page.getByRole('button', { name: /^\d+ tours$/ }).click();
  const table = page.getByRole('dialog', { name: 'Mes tours' }).getByRole('table');
  await expect(table.getByRole('row').nth(4)).toContainText('+1');
  await expect(table.getByRole('row').nth(5)).toContainText('\u22125');
  await expect(table.getByRole('row').nth(4).getByRole('img', { name: AVOIDED })).toBeVisible();
  // Un tour pas propre porte le point rouge de la régularité à côté de son temps ; un tour propre, rien.
  await expect(table.getByRole('row').nth(4).getByRole('img', { name: 'Pas propre : sortie de piste' })).toBeVisible();
  await expect(table.getByRole('img', { name: /^Pas propre/ })).toHaveCount(2);
  expect(await layoutProblems(page)).toEqual([]);
  await table.getByRole('row', { name: 'Voir le tour 4' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();
  await expect(page.locator('[data-video-player]')).toContainText('Tour 4 / 7');
  // Le tour entier, pas seulement ses moments forts.
  await expect(page.getByRole('button', { name: 'Moments forts' })).toHaveAttribute('aria-pressed', 'false');
});

test('un tour de bagarre élargit le tableau des tours : aucun moment n’est coupé', async ({ page }) => {
  await openRace(page, { busyLap: true });
  await page.getByRole('button', { name: /^\d+ tours$/ }).click();
  const row = page.getByRole('dialog', { name: 'Mes tours' }).getByRole('row').nth(3);
  await expect(row.getByRole('img')).toHaveCount(12);
  expect(await layoutProblems(page)).toEqual([]);
});

test('le bas de page : régularité, virages face aux pilotes de mon niveau, chrono face au vainqueur', async ({ page }) => {
  await openRace(page);
  // Tours propres selon iRacing : le départ et les tours 4 et 5 (sorties de piste) sont en rouge.
  await expect(page.getByRole('heading', { name: 'Régularité : mes 5 tours, dont 3 propres' })).toBeVisible();
  await expect(page.getByRole('img', { name: /^Carte des virages, .* pilotes de mon niveau/ })).toContainText('4');
  await expect(page.getByText('Face au vainqueur', { exact: true })).toBeVisible();
  await expect(page.getByText('6e sur 12')).toBeVisible();
  // Tour 5 : ma perte de contrôle, nommée, et mon écart au vainqueur sur ce tour.
  await expect(winnerChart(page)).toContainText('incident');
  await expect(winnerChart(page).getByText('+9,9', { exact: true })).toBeVisible();
  // L'attaque probable n'est qu'un signe sur le graphe : elle est nommée au survol et dans la liste lue par les lecteurs d'écran.
  await expect(page.getByRole('listitem').filter({ hasText: 'Tour 2, Moi : Attaque probable à Old Hall' })).toHaveCount(1);
});

test('un tour très lent est écrit sous la régularité, et se lit au survol et au clavier', async ({ page }) => {
  await openRace(page);
  const card = page.locator('section').filter({ has: page.getByRole('heading', { name: /^Régularité/ }) }).last();
  const slow = card.locator('[data-lap="5"]');
  await expect(card.getByText('Plus lent, hors échelle :')).toBeVisible();
  await expect(slow).toContainText('1:54.098');
  await expect(card.locator('svg circle')).not.toHaveCount(0);
  // L'échelle ne va plus jusqu'au tour lent.
  await expect(card.getByRole('img', { name: /^Mes 5 tours/ })).not.toContainText('1:54');
  await slow.hover();
  await expect(card.getByRole('status')).toContainText('Tour 5 : 1:54.098 (pas propre');
  // Sa bulle est juste au-dessus de lui, pas sur le tracé où elle désignerait un autre point.
  const bubble = await card.getByRole('status').boundingBox();
  const item = await slow.boundingBox();
  expect(Math.abs((bubble?.y ?? 0) + (bubble?.height ?? 0) - (item?.y ?? 0))).toBeLessThan(10);
  await page.mouse.move(0, 0);
  // Au clavier, il vient après les points de l'échelle.
  await card.getByRole('group', { name: /^Mes 5 tours/ }).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(card.getByRole('status')).toContainText('Tour 5');
});

test('un tour au stand ne tasse pas mon chrono face au vainqueur : il est posé au-dessus de l’échelle', async ({ page }) => {
  await openRace(page, { pitLap: 3 });
  const chart = winnerChart(page);
  await expect(chart.getByText('arrêt au stand')).toBeVisible();
  const ticks = await chart.locator('[class*="yTick"]').allTextContents();
  expect(ticks.length).toBeGreaterThan(2);
  expect(ticks.every((tick) => tick.startsWith('1:'))).toBe(true);
  const above = await chart.getByText('+126,1', { exact: true }).boundingBox();
  const highest = await chart.locator('[class*="yTick"]').last().boundingBox();
  expect((above?.y ?? 0) + (above?.height ?? 0)).toBeLessThan(highest?.y ?? 0);
  expect(await layoutProblems(page)).toEqual([]);
  await chart.focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowRight');
  await expect(chart.getByRole('status')).toContainText('3:51.195');
  await expect(chart.getByRole('status')).toContainText('arrêt au stand');
});

test('le vainqueur et moi au stand au même tour : deux points distincts, le plus lent au-dessus', async ({ page }) => {
  await openRace(page, { pitLap: 3, winnerPitLap: 3 });
  const chart = winnerChart(page);
  await expect(chart.getByText('arrêt au stand')).toHaveCount(2);
  const heights = await chart.evaluate((element) => {
    const highest = (tone: string) => Math.min(...[...element.querySelectorAll(`svg > g[data-tone="${tone}"] > circle`)].map((dot) => Number(dot.getAttribute('cy'))));
    return { me: highest('main'), winner: highest('reference') };
  });
  expect(heights.winner - heights.me).toBeGreaterThan(20);
  expect(await layoutProblems(page)).toEqual([]);
});

// Un téléphone : une seule taille suffit, pas une par écran d'ordinateur.
test.describe('téléphone', () => {
  test.skip(({ viewport }) => viewport?.width === 1920, 'déjà essayé');
  test.use({ hasTouch: true });

  test('mon chrono face au vainqueur : un doigt posé montre le tour, et il reste affiché', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openRace(page);
    const chart = winnerChart(page);
    await chart.scrollIntoViewIfNeeded();
    const area = await chart.boundingBox();
    if (!area) throw new Error('graphique absent');
    await page.touchscreen.tap(area.x + area.width - 20, area.y + area.height / 2);
    await expect(chart.getByRole('status')).toContainText('Tour 7');
    const bubble = await chart.getByRole('status').boundingBox();
    expect((bubble?.x ?? 0) + (bubble?.width ?? 0), 'l’infobulle tient dans le graphique').toBeLessThanOrEqual(area.x + area.width);
    expect(bubble?.x ?? 0).toBeGreaterThanOrEqual(area.x);
    await page.getByRole('heading', { name: 'Mon chrono face au vainqueur' }).tap();
    await expect(chart.getByRole('status')).toBeHidden();
    // Un doigt qui part du graphique pour faire défiler la page n'y laisse rien d'ouvert.
    const from = await page.evaluate(() => window.scrollY);
    const [x, y] = [area.x + area.width / 2, area.y + area.height / 2];
    const finger = await page.context().newCDPSession(page);
    await finger.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
    for (let move = 20; move <= 200; move += 20) await finger.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: y + move }] });
    await finger.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(from);
    await expect(chart.getByRole('status')).toBeHidden();
  });
});

test('un clic sur un moment lance sa vidéo, et la page suit la vidéo', async ({ page }) => {
  await openRace(page, { video: true });
  await strip(page).getByRole('button', { name: AVOIDED }).click();
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  // La vidéo dit le moment en cours et ma place, et montre le bon instant de la course.
  await page.mouse.move(2, 2); // la souris partie, le lecteur dit le moment en cours
  await expect(page.getByText('J’évite l’incident de Gonçalo Ferreira Costa, P3 à P2', { exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(page.locator('[data-video-player]')).toContainText('Tour 4');
  const shown = await page.locator('video').evaluate((video: HTMLVideoElement) => 370 + video.currentTime);
  expect(shown).toBeGreaterThan(377);
  expect(shown).toBeLessThan(389);
});

test('sans vidéo entière, les clips se lisent sans bouton « Moments forts »', async ({ page }) => {
  await openRace(page, { video: true });
  await expect(page.locator('video')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Moments forts' })).toHaveCount(0);
});

test('sans aucune vidéo, la page le dit, et mes moments déplacent les voitures sur la carte', async ({ page }) => {
  await openRace(page);
  await expect(page.getByText('Pas encore de vidéo pour cette course.')).toBeVisible();
  await expect(page.locator('video')).toHaveCount(0);
  await strip(page).getByRole('button', { name: AVOIDED }).click();
  await expect(page.locator('[data-video-player]')).toContainText('Tour 4 / 7');
  await expect(page.getByRole('img', { name: 'Carte du circuit, ma voiture en P3' })).toBeVisible();
});

test('on change de course depuis l’en-tête', async ({ page }) => {
  await openRace(page);
  await page.getByRole('combobox', { name: 'Course' }).selectOption('rf_1600_oulton_park7');
  await expect(page).toHaveURL(/#\/course\/rf_1600_oulton_park7$/);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Oulton Park · Ray Formula 1600');
});

test('un clic à côté d’un moment amène la vidéo à cet instant', async ({ page }) => {
  await openRace(page, { video: true });
  const plot = strip(page).locator(':scope > div').last();
  const box = await plot.boundingBox();
  if (!box) throw new Error('mes moments absents');
  // Le résumé de test va de 372 à 392 s : le quart de la largeur est à 377 s.
  await page.mouse.click(box.x + box.width / 4, box.y + 3);
  await expect.poll(() => page.locator('video').evaluate((video: HTMLVideoElement) => 370 + video.currentTime)).toBeCloseTo(377, 1);
});

// Deux moments forts, de 371 à 373 s et de 376 à 380 s, dans le clip de test (370 à 394 s).
/** Début de la vidéo de test, en secondes de session. */
const START = 370;
const HIGHLIGHTS: [number, number][] = [[371, 373], [376, 380]];

/** Ne garder que les moments forts : la page s'ouvre sur la course entière. */
async function highlightsOnly(page: Page): Promise<Locator> {
  const toggle = page.getByRole('button', { name: 'Moments forts' });
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await toggle.click();
  return toggle;
}

test('« Moments forts » enchaîne les moments, et la course entière se retrouve en le relâchant', async ({ page }) => {
  await openRace(page, { full: true, highlights: HIGHLIGHTS });
  const toggle = await highlightsOnly(page);
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect(toggle).toHaveAttribute('title', 'Voir uniquement les moments forts (0:06)');
  await recordPlayback(page);
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect.poll(async () => (await playedFrames(page)).some((f) => f.t > 9.5), { timeout: 15_000 }).toBe(true);
  await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  const shown = (await playedFrames(page)).map((f) => 370 + f.t);
  expect(shown.filter((t) => t < 370.9 || (t > 373.3 && t < 375.9) || t > 380.3)).toEqual([]);
  // Relâché, la lecture continue au-delà du dernier moment.
  await toggle.click();
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect.poll(() => page.locator('video').evaluate((v: HTMLVideoElement) => 370 + v.currentTime)).toBeGreaterThan(380.5);
});

test('un moment au tout début d’un passage fort se lit, même quand la vidéo tarde à venir', async ({ page }) => {
  // Une vraie vidéo met quelques images à se charger : pendant ce temps, Chromium rend l'instant demandé arrondi à
  // la microseconde du dessous, soit juste avant le passage. La lecture y ressautait sans fin (course du 22/12).
  await page.addInitScript(() => {
    const native = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
    if (!native?.get || !native.set) throw new Error('currentTime absent');
    const { get, set } = native;
    let asked = 0;
    let until = 0;
    Object.assign(window, { seeks: 0 });
    Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {
      configurable: true,
      get(this: HTMLMediaElement) {
        return performance.now() < until ? asked : (get.call(this) as number);
      },
      set(this: HTMLMediaElement, t: number) {
        asked = Math.max(0, Math.floor(t * 1e6 - 1) / 1e6);
        until = performance.now() + 300;
        (window as unknown as { seeks: number }).seeks++;
        set.call(this, t);
      },
    });
  });
  await openRace(page, { full: true, highlights: [[371, 373], [378.13, 389]] });
  await highlightsOnly(page);
  await loaded(page);
  const seeks = () => page.evaluate(() => (window as unknown as { seeks: number }).seeks);
  const before = await seeks();
  await strip(page).getByRole('button', { name: AVOIDED }).click();
  await expect.poll(() => page.locator('video').evaluate((v: HTMLVideoElement) => 370 + v.currentTime)).toBeGreaterThan(378.6);
  expect((await seeks()) - before).toBeLessThanOrEqual(1);
});

test('aller hors des moments forts les relâche, au lieu de renvoyer au suivant', async ({ page }) => {
  await openRace(page, { full: true, highlights: HIGHLIGHTS });
  await highlightsOnly(page);
  const bar = page.getByRole('slider', { name: 'Avancer dans la vidéo' });
  const session = () => page.locator('video').evaluate((v: HTMLVideoElement) => 370 + v.currentTime);
  await expect.poll(session).toBeCloseTo(371, 1);
  await bar.fill(String(388 - START));
  await expect(page.getByRole('button', { name: 'Moments forts' })).toHaveAttribute('aria-pressed', 'false');
  await expect.poll(session).toBeCloseTo(388, 1);
});

test('un tour ou une bataille se regarde en entier, même s’il commence dans un moment fort', async ({ page }) => {
  // La bataille avec Luka Novak (e06) et le tour 4 commencent avant 382 s, dans le premier passage.
  await openRace(page, { full: true, highlights: [[370.5, 378], [390, 393]] });
  const toggle = await highlightsOnly(page);
  await strip(page).getByRole('button', { name: /^Bataille.*Luka Novak/ }).last().click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: /^\d+ tours$/ }).click();
  await page.getByRole('row', { name: 'Voir le tour 4' }).click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
});

test('« Moments forts » : les passages lus s’éclairent, le reste s’efface sans bouger, et la durée est la leur', async ({ page }) => {
  await openRace(page, { full: true, highlights: [[371, 373], [376, 380]] });
  const player = page.locator('[data-video-player]');
  const boxes = () => strip(page).getByRole('button').evaluateAll((items) => items.map((e) => { const { x, y, width } = e.getBoundingClientRect(); return [x, y, width]; }));
  const skipped = strip(page).locator('button[data-skipped="true"]');
  await expect(player).toContainText('/ 6:53');
  await expect(skipped).toHaveCount(0);
  const before = await boxes();
  const toggle = await highlightsOnly(page);
  await expect(player).toContainText('/ 0:06');
  // L'incident évité (382 s) n'est pas dans ces passages ; les batailles se regardent dans la course entière.
  await expect(skipped.and(page.getByRole('button', { name: AVOIDED }))).toHaveCount(1);
  expect(await boxes()).toEqual(before);
  await toggle.click();
  await expect(player).toContainText('/ 6:53');
  await expect(skipped).toHaveCount(0);
});

test('« Moment suivant » reste dans les moments forts', async ({ page }) => {
  await openRace(page, { full: true, highlights: [[371, 373], [380, 389]] });
  await highlightsOnly(page);
  await loaded(page);
  await page.getByRole('button', { name: 'Moment suivant' }).click();
  await expect.poll(async () => 370 + (await videoState(page)).t).toBeGreaterThan(379.9);
  await expect(page.getByRole('button', { name: 'Moments forts' })).toHaveAttribute('aria-pressed', 'true');
});

test('le bandeau Mes moments du lecteur : un clic sur un moment y amène la vidéo', async ({ page }) => {
  await openRace(page, { video: true });
  // Le résumé de test n'a qu'un clip (370 à 394 s) : seuls ses moments sont sur le bandeau.
  const mark = strip(page).getByRole('button', { name: AVOIDED });
  await expect(mark).toBeVisible();
  await expect(strip(page).getByRole('button', { name: /^Départ/ })).toHaveCount(0);
  await mark.click();
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  await page.mouse.move(2, 2); // la souris partie, le lecteur dit le moment en cours
  await expect(page.getByText('J’évite l’incident de Gonçalo Ferreira Costa, P3 à P2', { exact: true })).toBeVisible({ timeout: 10_000 });
  const shown = await page.locator('video').evaluate((video: HTMLVideoElement) => 370 + video.currentTime);
  expect(shown).toBeGreaterThan(377);
  expect(shown).toBeLessThan(389);
});

test('chaque calque se coche dans un seul menu, qui reste ouvert, et le choix est retenu', async ({ page }) => {
  await openRace(page, { video: true });
  const button = page.getByRole('button', { name: 'Affichage sur la vidéo' });
  const menu = page.getByRole('group', { name: 'Affichage sur la vidéo' });
  await button.click();
  await expect(menu.getByRole('checkbox')).toHaveCount(3);
  // Il s'ouvre vers le haut, au-dessus de son bouton.
  expect(((await menu.boundingBox())?.y ?? 0) < ((await button.boundingBox())?.y ?? 0)).toBe(true);
  await menu.getByLabel('Mes moments').uncheck();
  await menu.getByLabel('Carte').uncheck();
  await expect(strip(page)).toHaveCount(0);
  await expect(page.getByRole('img', { name: /^Carte du circuit/ })).toHaveCount(0);
  await expect(page.locator('[data-video-player]')).toContainText('Moi');
  await page.reload();
  await expect(page.locator('video')).toBeVisible();
  await expect(strip(page)).toHaveCount(0);
  await button.click();
  await menu.getByLabel('Mes moments').check();
  await expect(strip(page)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(menu).toHaveCount(0);
});

// Depuis la prise unique, tous les passages du résumé sont dans le même fichier ; les anciennes courses ont un
// fichier par clip. Le lecteur se comporte pareil dans les deux cas.
for (const [name, files] of [
  ['dans le même fichier', ['prise.webm', 'prise.webm']],
  ['dans deux fichiers', ['c01.webm', 'c02.webm']],
] as const) {
  const passages: Passage[] = [
    { file: files[0], from: 371, to: 373 },
    { file: files[1], from: 376, to: 380 },
  ];
  const session = (page: Page) => page.locator('video').evaluate((video: HTMLVideoElement) => 370 + video.currentTime);
  const paused = (page: Page) => page.locator('video').evaluate((video: HTMLVideoElement) => video.paused);
  const ready = (page: Page) => expect.poll(() => session(page)).toBeCloseTo(371, 1);

  test(`deux passages ${name} : le résumé saute de l’un à l’autre, s’arrête à la fin et reprend du début`, async ({ page }) => {
    await openRace(page, { video: true, passages });
    await ready(page);
    await recordPlayback(page);
    await page.getByRole('button', { name: 'Lecture', exact: true }).click();
    await expect(page.getByText('0:06 / 0:06')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
    expect(await paused(page)).toBe(true);
    const shown = (await playedFrames(page)).map((f) => 370 + f.t);
    expect(shown.some((t) => t > 376 && t < 380)).toBe(true);
    // Ni l'entre-deux, ni la suite du fichier (quelques images de marge, le temps que le saut se fasse).
    expect(shown.filter((t) => t < 370.9 || (t > 373.3 && t < 375.9) || t > 380.3)).toEqual([]);
    await page.getByRole('button', { name: 'Lecture', exact: true }).click();
    // Le temps que le premier fichier se recharge, la vidéo est à 0 : elle n'a rien montré.
    await expect.poll(async () => { const t = await session(page); return t > 370.9 && t < 373; }).toBe(true);
    expect(await paused(page)).toBe(false);
  });

  test(`deux passages ${name} : un seul clic sur un moment de l’autre passage y va`, async ({ page }) => {
    await openRace(page, { video: true, passages: [passages[0], { file: files[1], from: 376, to: 384 }].filter((p) => p !== undefined) });
    await ready(page);
    await strip(page).getByRole('button', { name: AVOIDED }).click();
    await expect.poll(() => session(page), { timeout: 2_000 }).toBeGreaterThan(376);
    await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
    expect(await paused(page)).toBe(false);
  });

  test(`deux passages ${name} : en pause, la barre va dans l’autre passage et reste en pause`, async ({ page }) => {
    await openRace(page, { video: true, passages });
    await ready(page);
    const bar = page.getByRole('slider', { name: 'Avancer dans la vidéo' });
    await bar.fill('4');   // 2 s dans le second passage
    await expect.poll(() => session(page)).toBeCloseTo(378, 1);
    expect(await paused(page)).toBe(true);
    await bar.fill('1');
    await expect.poll(() => session(page)).toBeCloseTo(372, 1);
    expect(await paused(page)).toBe(true);
    await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  });
}

test('un passage qui dépasse la fin de son fichier laisse la place au suivant', async ({ page }) => {
  // Le fichier s'arrête à 394 s de session : le premier passage ne peut pas aller jusqu'à 395 s.
  await openRace(page, { video: true, passages: [{ file: 'c01.webm', from: 392.5, to: 395 }, { file: 'c02.webm', from: 371, to: 373 }] });
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  const video = page.locator('video');
  await expect(video).toHaveAttribute('src', /c02\.webm$/, { timeout: 10_000 });
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => (v.paused ? 0 : v.currentTime))).toBeGreaterThan(1.2);
});

test('aucun message de la politique de sécurité dans la console', async ({ page }) => {
  const refused: string[] = [];
  page.on('console', (message) => {
    if (/Content Security Policy/i.test(message.text())) refused.push(message.text());
  });
  await openRace(page, { video: true });
  // Les polices ne se chargent qu'à la demande : on les demande toutes, petites polices intégrées comprises.
  const failed = await page.evaluate(async () => {
    const results = await Promise.allSettled([...document.fonts].map((face) => face.load()));
    return results.filter((r) => r.status === 'rejected').length;
  });
  expect(failed).toBe(0);
  expect(refused).toEqual([]);
});

test('un clic sur Lecture pendant le chargement de la vidéo est gardé', async ({ page }) => {
  await openRace(page, { video: true });
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/media/**', async (route) => {
    await held;
    await fulfillVideo(route, read('clip.webm'));
  });
  await page.reload();
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  release();
  const video = page.locator('video');
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => (v.paused ? 0 : v.currentTime))).toBeGreaterThan(2.2);
});

const videoState = (page: Page) =>
  page.locator('video').evaluate((v: HTMLVideoElement) => ({ t: v.currentTime, paused: v.paused, rate: v.playbackRate, volume: v.volume, muted: v.muted }));

/** Attend que le clip de test soit chargé, en pause au début du résumé (372 s de session, 2 s du fichier). */
const loaded = (page: Page) => expect.poll(async () => (await videoState(page)).t).toBeGreaterThan(0.5);

test('clavier : espace pour lecture et pause, flèches de 5 s, depuis la page aussi', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  const start = (await videoState(page)).t;
  await page.keyboard.press('ArrowRight');
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(start + 5, 1);
  expect((await videoState(page)).paused).toBe(true);
  await page.keyboard.press('ArrowLeft');
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(start, 1);
  await page.keyboard.press(' ');
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();
  // Après un clic sur un moment de la frise, l'espace met en pause au lieu de relancer le moment.
  await strip(page).getByRole('button', { name: AVOIDED }).click();
  await expect.poll(async () => (await videoState(page)).paused).toBe(false);
  await page.keyboard.press(' ');
  await expect.poll(async () => (await videoState(page)).paused).toBe(true);
});

test('clavier : un bouton atteint avec Tab garde l’espace, et la liste des courses ses touches', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  const toggle = page.getByRole('button', { name: 'Affichage sur la vidéo' });
  await toggle.focus();
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Tab');
  await expect(toggle).toBeFocused();
  await page.keyboard.press(' ');
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  expect((await videoState(page)).paused).toBe(true);
  const before = (await videoState(page)).t;
  // La liste garde la flèche : elle passe à la course suivante, dont la vidéo se charge puis attend à son début.
  const races = page.getByRole('combobox', { name: 'Course' });
  const race = await races.inputValue();
  await races.focus();
  await page.keyboard.press('ArrowRight');
  await expect(races).not.toHaveValue(race);
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(before, 2);
  expect((await videoState(page)).paused).toBe(true);
});

test('clavier : le volume réglé à la souris rend les flèches, et une vidéo hors de l’écran ne répond pas', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  const start = (await videoState(page)).t;
  await page.getByRole('button', { name: 'Couper le son de la vidéo' }).hover();
  await page.getByRole('slider', { name: 'Volume' }).click();
  // La souris partie, le curseur se replie, même après un clic.
  await page.mouse.move(0, 0);
  await expect(page.getByRole('slider', { name: 'Volume' })).toBeHidden();
  await page.keyboard.press('ArrowRight');
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(start + 5, 1);
  await page.getByRole('heading', { name: 'Face aux autres pilotes de la course' }).click();
  await page.keyboard.press(' ');
  await page.keyboard.press('ArrowLeft');
  expect(await videoState(page)).toMatchObject({ paused: true });
  expect((await videoState(page)).t).toBeCloseTo(start + 5, 1);
});

test('vitesse et volume : appliqués à la vidéo, le volume retenu', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  // La liste des vitesses s'ouvre au clic et se referme après le choix, ou avec Échap.
  const speeds = page.getByRole('group', { name: 'Vitesse de lecture' });
  await expect(speeds).toHaveCount(0);
  await page.getByRole('button', { name: /^Vitesse de lecture/ }).click();
  await speeds.getByRole('button', { name: 'x0,5' }).click();
  await expect(speeds).toHaveCount(0);
  expect((await videoState(page)).rate).toBe(0.5);
  await page.getByRole('button', { name: /^Vitesse de lecture : x0,5/ }).click();
  await page.keyboard.press('Escape');
  await expect(speeds).toHaveCount(0);
  // Le volume ne s'affiche qu'au survol de son icône.
  await expect(page.getByRole('slider', { name: 'Volume' })).toBeHidden();
  await page.getByRole('button', { name: 'Couper le son de la vidéo' }).hover();
  await page.getByRole('slider', { name: 'Volume' }).fill('40');
  expect((await videoState(page)).volume).toBeCloseTo(0.4, 2);
  await page.getByRole('button', { name: 'Couper le son de la vidéo' }).click();
  expect((await videoState(page)).muted).toBe(true);
  await page.reload();
  await loaded(page);
  expect(await videoState(page)).toMatchObject({ rate: 1, muted: true });
  await page.getByRole('button', { name: 'Couper le son de la vidéo' }).click();
  expect((await videoState(page)).volume).toBeCloseTo(0.4, 2);
});

test('image par image en pause, et d’un passage à l’autre', async ({ page }) => {
  await openRace(page, { video: true, passages: [{ file: 'prise.webm', from: 371, to: 373 }, { file: 'prise.webm', from: 376, to: 380 }] });
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(1, 1);
  const next = page.getByRole('button', { name: 'Image suivante' });
  const previous = page.getByRole('button', { name: 'Image précédente' });
  const start = (await videoState(page)).t;
  await next.click();
  await next.click();
  await expect.poll(async () => Math.floor((await videoState(page)).t * 60)).toBe(Math.floor(start * 60 + 0.01) + 2);
  // Avant la première image du second passage, on revient à la fin du premier.
  await page.getByRole('slider', { name: 'Avancer dans la vidéo' }).fill('2');
  await expect.poll(async () => (await videoState(page)).t).toBeCloseTo(6, 1);
  await previous.click();
  await expect.poll(async () => (await videoState(page)).t).toBeLessThan(3);
  expect((await videoState(page)).paused).toBe(true);
  // Pendant la lecture, un pas d'une image met en pause.
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await next.click();
  await expect.poll(async () => (await videoState(page)).paused).toBe(true);
});

test('une seule rangée ; les moments et les images autour de Lecture', async ({ page }) => {
  await openRace(page, { video: true });
  const middles = await page.locator('[data-video-player] > div:last-child > div:last-child').locator(':scope > :not([popover])').evaluateAll((nodes) =>
    nodes.map((n) => Math.round(n.getBoundingClientRect().y + n.getBoundingClientRect().height / 2)),
  );
  expect(Math.max(...middles) - Math.min(...middles)).toBeLessThanOrEqual(2);
  const around = await page.locator('[data-video-player] > div:last-child > div:last-child').locator(':scope > :first-child button').evaluateAll((nodes) =>
    nodes.map((n) => n.getAttribute('aria-label')),
  );
  expect(around).toEqual(['Moment précédent', 'Image précédente', 'Lecture', 'Image suivante', 'Moment suivant']);
});

test('moment suivant, parmi ceux de la vidéo', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  await expect(page.getByRole('button', { name: 'Moment précédent' })).toBeDisabled();
  await page.getByRole('button', { name: 'Moment suivant' }).click();
  await expect.poll(async () => (await videoState(page)).paused).toBe(false);
  await expect(page.getByText('J’évite l’incident de Gonçalo Ferreira Costa, P3 à P2', { exact: true })).toBeVisible({ timeout: 10_000 });
});

test('clavier : les touches image par image', async ({ page }) => {
  await openRace(page, { video: true });
  await loaded(page);
  const frame = async () => Math.floor((await videoState(page)).t * 60);
  const start = await frame();
  await page.keyboard.press(';');
  await expect.poll(frame).toBe(start + 1);
  await page.keyboard.press(',');
  await expect.poll(frame).toBe(start);
});


test('un abandon avant le premier tour chronométré : ni compte à zéro, ni graphique vide', async ({ page }) => {
  await openRace(page);
  await page.route('**/api/races/*', (route) => {
    const race = JSON.parse(read('race.json').toString()) as TestRace;
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...race, id: 'abandon', laps: race.laps.slice(0, 1) }) });
  });
  await page.goto('/#/course/abandon');
  await expect(page.getByRole('heading', { name: 'Régularité', exact: true })).toBeVisible();
  await expect(page.getByText('Aucun tour chronométré sur cette course.')).toHaveCount(2);
  await expect(page.getByRole('group', { name: /Mon chrono face au vainqueur/ })).toHaveCount(0);
});

test('une page qui plante laisse le menu, et la suivante s’affiche', async ({ page }) => {
  await openRace(page);
  await page.route('**/api/races/*', (route) => route.fulfill({ contentType: 'application/json', body: '{"id":"abimee"}' }));
  await page.goto('/#/course/abimee');
  await expect(page.getByText('Cette page ne s’affiche pas.')).toBeVisible();
  await page.getByRole('button', { name: 'Mes courses' }).first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Mes courses');
  // Une adresse abîmée se lit, sans rien arrêter.
  await page.goto('/#/course/%E0%A4%A');
  await expect(page.getByText('Une course').first()).toBeVisible();
});

test('une vidéo illisible le dit au lieu de rester noire', async ({ page }) => {
  await openRace(page, { full: true });
  await expect(page.getByText('Cette vidéo ne se lit pas.')).toHaveCount(0);
  await page.unroute('**/media/**');
  await page.route('**/media/**', (route) => route.fulfill({ contentType: 'video/mp4', body: 'fichier coupé' }));
  await page.reload();
  await expect(page.getByText('Cette vidéo ne se lit pas.')).toBeVisible();
  expect(await layoutProblems(page)).toEqual([]);
  await page.screenshot({ path: test.info().outputPath('illisible.png') });
});

test('ouvrir mon passage arrête la vidéo de la course', async ({ page }) => {
  await openPassage(page);
  const main = page.locator('video').first();
  await page.getByRole('button', { name: 'Lecture', exact: true }).first().click();
  await expect(main).toHaveJSProperty('paused', false);
  await page.getByRole('button', { name: 'Voir mon passage à Cascades' }).click();
  await expect(page.getByRole('dialog').locator('video')).toHaveJSProperty('paused', false);
  await expect(main).toHaveJSProperty('paused', true);
});
