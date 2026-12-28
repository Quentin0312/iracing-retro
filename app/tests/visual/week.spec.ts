import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';
import { fulfillVideo, playedFrames, recordPlayback } from './media';

// Page « La semaine » sur le vrai bilan de la semaine d'Oulton Park (8 courses du 16 au 19 décembre),
// tel que le serveur local le sert (fixtures/week.json, de iretro.week_view) ; le tracé est le vrai
// circuit.json. Toutes les vidéos sont le même clip de test (fixtures/clip.webm, 24 s).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

interface WeekMontage {
  weather?: unknown;
  places?: Record<string, { finish: number | null; pace: number | null } | null>;
  map: { points: number[][] };
  week: {
    depassements: { liste: { gagne: boolean; avoided_incident?: boolean; position_avant: number | null; position_apres: number | null }[] };
    evolution: { courses: { course: string; date: string; arrivee: number | null; meilleur_tour_s: number | null; tour_moyen_s: number | null; best_lap_n?: number; best_lap_videos?: object[] }[] };
    montage: { moments: { ordre: number; video: { fichier: string; debut_video_s: number; fin_video_s: number } }[] };
  };
}

/** La vidéo du meilleur tour d'une course, que le bilan de la fixture n'a pas encore. */
const bestLapVideo = (course: string) => ({ best_lap_n: 3, best_lap_videos: [{ source: 'course_entiere', id: null, fichier: `courses/${course}/course_entiere.webm`, debut_video_s: 6, fin_video_s: 20 }] });

/** Ma place au rythme, inventée : mieux, moins bien et autant que mes arrivées. */
const PACE = [9, 6, 5, 8, 4, 7, 11, 9];

async function openWeek(page: Page, { montage, lead = 5, edit }: { montage?: { file: string; from: number; to: number }[]; lead?: number; edit?: (week: WeekMontage['week'], view: WeekMontage) => void } = {}): Promise<void> {
  await page.route('**/api/settings', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ values: { video_lead_s: lead } }) }));
  await page.route('**/api/weeks', (route) => route.fulfill({ contentType: 'application/json', body: read('weeks.json') }));
  await page.route('**/api/weeks/*', (route) => {
    const week = JSON.parse(read('week.json').toString()) as WeekMontage;
    week.weather = JSON.parse(read('week-weather.json').toString()) as unknown;
    // Ce bilan date d'avant les vidéos des meilleurs tours ; la première course n'en a pas.
    for (const race of week.week.evolution.courses.slice(1)) {
      Object.assign(race, bestLapVideo(race.course));
    }
    week.places = Object.fromEntries(week.week.evolution.courses.map((race, i) => [race.course, { finish: race.arrivee, pace: PACE[i] ?? null }]));
    edit?.(week.week, week);
    if (montage) {
      week.week.montage.moments = montage.flatMap(({ file, from, to }, i) => {
        const moment = week.week.montage.moments[i];
        return moment ? [{ ...moment, ordre: i + 1, video: { ...moment.video, fichier: `courses/test/${file}`, debut_video_s: from, fin_video_s: to } }] : [];
      });
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(week) });
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.goto('/#/semaine');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Oulton Park · Ray Formula 1600');
  await expect(page.getByRole('img', { name: /^Carte du circuit/ })).toBeVisible();
  await loadFonts(page);
}

test('la semaine correspond à sa capture de référence', async ({ page }) => {
  await openWeek(page);
  await expectCapture(page, 'la-semaine.png', test.info());
});

/**
 * La carte d'une vraie semaine au Red Bull Ring (positions seules) : un circuit replié sur lui-même et 71 repères,
 * là où les libellés des virages ont le moins de place.
 */
function onRedBullRing(week: WeekMontage['week'], view: WeekMontage): void {
  const map = JSON.parse(read('red-bull-ring-map.json').toString()) as Record<'points' | 'gained' | 'lost' | 'avoided' | 'mistakes', number[][]> & { corners: object[] };
  const videos = [{ source: 'course_entiere', id: null, fichier: 'courses/test/course_entiere.webm', debut_video_s: 6, fin_video_s: 20 }];
  const at = (points: number[][], fields: object) => points.map(([x, y], i) => ({ ...fields, id: `${JSON.stringify(fields)}${i}`, adversaire: 'Peter Harding', videos, carte: { x, y }, map: { x, y } }));
  view.map.points = map.points;
  Object.assign(week, {
    carte: { virages: map.corners },
    depassements: { liste: [...at(map.gained, { gagne: true }), ...at(map.lost, { gagne: false }), ...at(map.avoided, { gagne: true, avoided_incident: true })] },
    mistakes: { list: at(map.mistakes, { kind: 'incident' }) },
  });
}

test('au Red Bull Ring, aucun trait de virage ne coupe la piste', async ({ page }) => {
  await openWeek(page, { edit: onRedBullRing });
  await expect(page.locator('line[class*="cornerLink"]')).not.toHaveCount(0);
  expect(await layoutProblems(page)).toEqual([]);
  // De même sur la petite carte du lecteur, où les virages ne sont que des numéros.
  await page.getByRole('button', { name: /^Je dépasse .* : voir la vidéo$/ }).first().click();
  await expect(page.getByRole('dialog').getByRole('img', { name: /^Carte de la semaine/ })).toBeVisible();
  expect(await layoutProblems(page)).toEqual([]);
});

test('la semaine : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openWeek(page);
  expect(await layoutProblems(page)).toEqual([]);
});

test('la semaine en chiffres, avec sa saison et sa semaine', async ({ page }) => {
  await openWeek(page);
  await expect(page.getByRole('button', { name: 'Semaine : Saison 1, semaine 1' })).toHaveText('Saison 1, semaine 115 décembre 2026');
  await expect(page.getByText('Monoplaces', { exact: true })).toBeVisible();
  // Une icône et une valeur par chiffre, sans libellé (demande de Quentin du 23/12).
  const facts = page.getByRole('list', { name: 'Ma semaine' }).getByRole('listitem');
  await expect(facts).toHaveText(['8', '55', '236 km', '1:44.496']);
  await expect(facts.last()).toHaveAttribute('title', /\+0,04\s?s$/);
});

test('une course sans chrono garde sa colonne, avec sa météo', async ({ page }) => {
  await openWeek(page, { edit: (week) => Object.assign(week.evolution.courses[0] ?? {}, { meilleur_tour_s: null, tour_moyen_s: null }) });
  const row = page.getByRole('table', { name: 'Mes chronos, course par course' }).getByRole('row').nth(1);
  await expect(row).toContainText('19°');
  expect(await layoutProblems(page)).toEqual([]);
  const chart = await page.getByRole('group', { name: /^Mes chronos/ }).first().boundingBox();
  const icons = await page.locator('[data-tone="track"] svg[class*="xRowIcon"]').first().boundingBox();
  const sky = await page.locator('[data-tone="sky"] svg').first().boundingBox();
  const value = await page.getByRole('group', { name: /^Mes chronos/ }).first().getByText('19°', { exact: true }).first().boundingBox();
  expect(chart && icons && sky && value).toBeTruthy();
  const left = (icons?.x ?? 0) + (icons?.width ?? 0);
  expect(value?.x ?? 0).toBeGreaterThan(left);
  expect(sky?.x ?? 0).toBeGreaterThan(left);
});

test('ma place au rythme face à l’arrivée, même avec un grand peloton ou une course sans rythme', async ({ page }) => {
  await openWeek(page, {
    edit: (week, view) => {
      week.evolution.courses.splice(4);
      const places = [{ finish: 8, pace: 17 }, { finish: 7, pace: 7 }, { finish: 14, pace: 4 }, { finish: 19, pace: null }];
      view.places = Object.fromEntries(week.evolution.courses.map((race, i) => [race.course, places[i] ?? null]));
    },
  });
  const rows = page.getByRole('table', { name: 'Ma place, course par course' }).getByRole('row');
  await expect(rows.nth(1)).toHaveText('1P17P8');
  await expect(rows.nth(4)).toHaveText('4—P19');
  expect(await layoutProblems(page)).toEqual([]);
  await page.screenshot({ path: test.info().outputPath('places.png'), fullPage: true });
});

test('sans rythme connu, la carte de mes places ne s’affiche pas', async ({ page }) => {
  await openWeek(page, { edit: (_, view) => delete view.places });
  await expect(page.getByRole('heading', { name: 'Mes chronos, course par course' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Ma place, course par course' })).toHaveCount(0);
});

test('meilleur tour et tour moyen presque égaux : les deux points et les deux valeurs se voient', async ({ page }) => {
  await openWeek(page, { edit: (week) => Object.assign(week.evolution.courses.at(-1) ?? {}, { meilleur_tour_s: 105.349, tour_moyen_s: 105.349 }) });
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  const apart = async (items: ReturnType<typeof chart.locator>) => {
    const boxes = await items.evaluateAll((all) => all.map((item) => item.getBoundingClientRect().toJSON() as { x: number; y: number; width: number; height: number }));
    const [a, b] = boxes.sort((m, n) => m.x + m.width / 2 - n.x - n.width / 2).slice(-2);
    return a && b ? Math.max(Math.abs(a.x - b.x) - (a.width + b.width) / 2, Math.abs(a.y - b.y) - (a.height + b.height) / 2) : -1;
  };
  expect(await apart(chart.locator('[class*="_point_"]'))).toBeGreaterThanOrEqual(0);
  expect(await apart(chart.locator('[class*="_pointValue_"]').filter({ hasText: '1:45.35' }))).toBeGreaterThanOrEqual(0);
});

test('la légende de la carte montre ce qui s’y voit, rien d’autre', async ({ page }) => {
  await openWeek(page);
  const legend = page.getByRole('list', { name: 'Légende de la carte' });
  await expect(legend).toBeVisible();
  await expect(legend.getByText('incident évité')).toHaveCount(0);
  await page.unrouteAll();
  await openWeek(page, { edit: (week) => Object.assign(week.depassements.liste.find((o) => o.avoided_incident) ?? {}, { position_avant: 10, position_apres: 11 }) });
  await page.reload();
  await expect(legend.getByText('incident évité')).toBeVisible();
});

test('les barres de mes passages se comparent malgré un tête-à-queue', async ({ page }) => {
  await openWeek(page);
  const rows = page.getByRole('list', { name: /^Mes passages/ }).getByRole('listitem');
  const bars = await rows.evaluateAll((items) => items.map((item) => (item.querySelector('[class*="bar"]') as HTMLElement).style.width));
  expect(bars.slice(0, 3)).toEqual(['0%', '9.1%', '14.5%']);
  expect(bars.at(-1)).toBe('100%'); // 5,42 s perdues : barre pleine, son écart est écrit à côté
});

test('le choix de la semaine dit la saison, la semaine et le circuit, sans croix', async ({ page }) => {
  await openWeek(page);
  await expect(page.getByRole('button', { name: /^Enlever le filtre/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'Semaine : Saison 1, semaine 1' }).click();
  const list = page.getByRole('group', { name: 'Semaine' });
  await expect(list.getByRole('button')).toHaveText(['Saison 1, semaine 1Oulton Park · 15 décembre 2026', 'Saison 1, semaine 1Red Bull Ring · 15 décembre 2026']);
  await expectCapture(page, 'la-semaine-choix.png', test.info(), { fullPage: false });
  await list.getByRole('button').nth(1).click();
  await expect(page).toHaveURL(/6680-0_444-160/);
});

test('mes chronos : la météo de chaque course dessous, rien ne s’ouvre au survol', async ({ page }) => {
  await openWeek(page);
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  await expect(chart.getByRole('row').nth(1).getByRole('cell')).toHaveText([/^1:/, /^1:/, 'Quelques nuages', '7', '19°', '19°']);
  const plot = chart.getByRole('group').first();
  await plot.hover();
  await expect(plot.locator('svg').first()).toHaveCSS('cursor', 'auto');
  await expect(chart.getByText('Course 4', { exact: true })).toHaveCount(1); // le tableau des lecteurs d'écran, pas d'infobulle
});

test('la semaine se remet à jour quand je reviens sur l’appli après une nouvelle analyse', async ({ page }) => {
  await openWeek(page);
  await page.route('**/api/weeks/*', (route) => {
    const week = JSON.parse(read('week.json').toString()) as { weather: unknown; week: { action_de_la_semaine: { adversaire: string } } };
    week.weather = {};
    week.week.action_de_la_semaine.adversaire = 'Simon Fowler';
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(week) });
  });
  await expect(page.getByRole('img', { name: 'Je dépasse Tomáš Dvořák, tour 1' })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('img', { name: 'Je dépasse Simon Fowler, tour 1' })).toBeVisible();
});

test('au retour sur l’appli, un serveur muet ou une semaine plus récente ne ferment pas la vidéo', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Voir la vidéo du passage/ }).first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  const list = JSON.parse(read('weeks.json').toString()) as { weeks: { key: string }[] };
  await page.route('**/api/weeks', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...list, weeks: [{ ...list.weeks[0], key: 'plus-recente' }, ...list.weeks] }) }));
  await page.route('**/api/weeks/*', (route) => route.abort());
  const answers = Promise.all([page.waitForResponse('**/api/weeks'), page.waitForEvent('requestfailed', (r) => r.url().includes('/api/weeks/'))]);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await answers;
  await expect(page.locator('[popover][aria-label="Semaine"] button')).toHaveCount(list.weeks.length + 1);
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Oulton Park · Ray Formula 1600');
});

test('les virages arrivés après une analyse choisissent d’eux-mêmes le plus lent', async ({ page }) => {
  await page.route('**/api/settings', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ values: { video_lead_s: 5 } }) }));
  await page.route('**/api/weeks', (route) => route.fulfill({ contentType: 'application/json', body: read('weeks.json') }));
  let analysed = false;
  await page.route('**/api/weeks/*', (route) => {
    const week = JSON.parse(read('week.json').toString()) as { weather: unknown; week: { carte: { virages: unknown[] } } };
    week.weather = {};
    if (!analysed) week.week.carte.virages = [];
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(week) });
  });
  await page.goto('/#/semaine');
  await expect(page.getByText('Aucun passage à montrer.')).toBeVisible();
  analysed = true;
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('heading', { name: "Mes passages à Hislop's, du meilleur au pire" })).toBeVisible();
});

test('un clic sur un virage montre mes passages dans ce virage', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Britten's :/ }).locator('rect').click();
  await expect(page.getByRole('heading', { name: "Mes passages à Britten's, du meilleur au pire" })).toBeVisible();
  await expect(page.getByRole('list', { name: "Mes passages à Britten's" }).getByRole('listitem')).toHaveCount(55);
});

test('un clic sur un dépassement ouvre sa vidéo par-dessus la page, qui démarre avant le moment', async ({ page }) => {
  await openWeek(page, { lead: 2 });
  await page.getByRole('button', { name: /^Je dépasse Simon Fowler.*voir la vidéo$/ }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  // Le premier dépassement de Simon Fowler dans le bilan : son clip commence à `debut_video_s`, la lecture part avant, du délai choisi dans Réglages (ici 2 s, pas les 5 s par défaut).
  const week = JSON.parse(read('week.json').toString()) as { week: { depassements: { liste: { adversaire: string; videos: { source: string; debut_video_s: number }[] }[] } } };
  const video = week.week.depassements.liste.find((o) => o.adversaire === 'Simon Fowler')?.videos.find((v) => v.source === 'clip');
  const expected = Math.max(0, (video?.debut_video_s ?? 0) - 2);
  const shown = await dialog.locator('video').evaluate((v: HTMLVideoElement) => v.currentTime);
  expect(shown).toBeGreaterThanOrEqual(expected - 0.1);
  expect(shown).toBeLessThan(expected + 1.5);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
});

test('le moment de la semaine se joue tel que le bilan l’a cadré, sans le délai de Réglages', async ({ page }) => {
  await openWeek(page, {
    lead: 0,
    edit: (week) => Object.assign(week, { action_de_la_semaine: { ...week.montage.moments[0], video: { source: 'course_entiere', id: null, fichier: 'courses/test/course_entiere.webm', debut_video_s: 5, peak_video_s: 15, fin_video_s: 20 } } }),
  });
  await page.getByRole('button', { name: 'Voir le moment' }).click();
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  const shown = await page.getByRole('dialog').locator('video').evaluate((v: HTMLVideoElement) => v.currentTime);
  expect(shown).toBeGreaterThanOrEqual(4.9);
  expect(shown).toBeLessThan(6.5);
});

test('sur la carte, chaque dépassement se vise à la souris : rien ne le recouvre, aucun autre repère ne le touche', async ({ page }) => {
  await openWeek(page);
  const blocked = await page.evaluate(() => {
    const marks = [...document.querySelectorAll<SVGGElement>('svg[role="img"] g[role="button"][aria-label$="voir la vidéo"]')];
    return marks.flatMap((mark) => {
      const box = mark.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return hit && mark.contains(hit) ? [] : [mark.getAttribute('aria-label') ?? '?'];
    });
  });
  expect(blocked).toEqual([]);
  // Les libellés des virages ne passent jamais sur un repère ni sur un autre libellé.
  const overlaps = await page.evaluate(() => {
    const svg = document.querySelector('svg[role="img"][aria-label^="Carte du circuit"]');
    if (!svg) return ['carte absente'];
    const marks = [...svg.querySelectorAll('g[aria-label$="voir la vidéo"] circle')].map((c) => c.getBoundingClientRect());
    const labels = [...svg.querySelectorAll('text')].map((t) => ({ text: t.textContent ?? '', box: t.getBoundingClientRect() }));
    const touch = (a: DOMRect, b: DOMRect) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
    return labels.flatMap(({ text, box }, i) => [
      ...(marks.some((m) => touch(m, box)) ? [`${text} sur un repère`] : []),
      ...labels.slice(i + 1).flatMap((o) => (touch(o.box, box) ? [`${text} sur ${o.text}`] : [])),
    ]);
  });
  expect(overlaps).toEqual([]);
});

test('un dépassé pendant mon erreur n’est pas un dépassement subi : l’erreur le compte en places perdues', async ({ page }) => {
  await openWeek(page);
  // Course du 19/12 à 17 h 40, tour 5 : sortie de piste au V2, de P2 à P7 ; les quatre pilotes passés à ce moment-là n'ont pas de triangle.
  const spin = page.getByRole('button', { name: /^Sortie de piste, \+5,9\ss, je perds 5 places, tour 5, .*voir la vidéo$/ });
  await expect(spin).toHaveCount(1);
  await expect(page.getByRole('button', { name: /^Mark Dawson3 me dépasse/ })).toHaveCount(0);
  await spin.click();
  await expect(page.getByRole('dialog', { name: /^Sortie de piste, \+5,9\ss, je perds 5 places, tour 5/ })).toBeVisible();
});

test('un passage se revoit depuis la liste', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Voir la vidéo du passage/ }).first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('button', { name: 'Fermer' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('le résumé de la semaine enchaîne les moments du montage', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Résumé de la semaine/ }).click();
  await expect(page.getByRole('dialog', { name: 'Résumé de la semaine' })).toBeVisible();
});

test('le résumé de la semaine saute d’un moment au suivant, dans la même vidéo puis dans une autre', async ({ page }) => {
  await openWeek(page, { montage: [
    { file: 'a.webm', from: 2, to: 4 },
    { file: 'a.webm', from: 12, to: 14 },
    { file: 'b.webm', from: 7, to: 9 },
  ] });
  await recordPlayback(page);
  await page.getByRole('button', { name: /^Résumé de la semaine/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Résumé de la semaine' });
  await expect(dialog).toContainText('0:06 / 0:06', { timeout: 15_000 });
  await expect(dialog.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  const frames = await playedFrames(page);
  const shown = (file: string, from: number, to: number) => frames.filter((f) => f.file === file && f.t >= from - 0.1 && f.t <= to + 0.3);
  expect(shown('a.webm', 2, 4).length).toBeGreaterThan(0);
  expect(shown('a.webm', 12, 14).length).toBeGreaterThan(0);
  expect(shown('b.webm', 7, 9).length).toBeGreaterThan(0);
  // Rien d'autre que les trois moments.
  expect(frames.filter((f) => !shown('a.webm', 2, 4).includes(f) && !shown('a.webm', 12, 14).includes(f) && !shown('b.webm', 7, 9).includes(f))).toEqual([]);
});

test('dans le lecteur, la carte reste à droite : l’élément ouvert ressort, un autre change la vidéo sans fermer', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Je dépasse Simon Fowler.*voir la vidéo$/ }).first().click();
  const dialog = page.getByRole('dialog');
  const map = dialog.getByRole('img', { name: /^Carte de la semaine/ });
  const opened = map.locator('g[role="button"][aria-pressed="true"]');
  await expect(opened).toHaveAttribute('aria-label', /^Je dépasse Simon Fowler/);
  // La vidéo prend la place qu'elle peut, commandes comprises : rien à faire défiler.
  expect(await dialog.evaluate((d) => d.scrollHeight - d.clientHeight)).toBeLessThanOrEqual(0);
  expect(await layoutProblems(page)).toEqual([]);
  const video = dialog.locator('video');
  const before = await video.getAttribute('src');
  await map.getByRole('button', { name: /^Sortie de piste.*je perds 5 places/ }).click();
  await expect(dialog).toHaveAccessibleName(/^Sortie de piste.*je perds 5 places/);
  await expect(opened).toHaveCount(1);
  await expect(opened).toHaveAttribute('aria-label', /^Sortie de piste/);
  await expect(video).not.toHaveAttribute('src', before ?? '');
  // Le clic n'a pas gardé le clavier : l'espace commande la vidéo, elle ne repart pas du début du moment.
  await expect(map.getByRole('button', { name: /^Sortie de piste.*je perds 5 places/ })).not.toBeFocused();
  await expect(dialog.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible(); // le clip de test, plus court, est fini
  await video.evaluate(
    (v: HTMLVideoElement) =>
      new Promise((done) => {
        v.addEventListener('seeked', done, { once: true });
        v.currentTime = 8;
      }),
  );
  // Rien ne couvre la flèche du sens de la course, et les virages n'y sont qu'un numéro.
  const arrow = await map.locator('[class*="_direction_"]').boundingBox();
  const covering = await map.locator('[class*="_markShape_"]').evaluateAll(
    (shapes, box) => shapes.map((shape) => shape.getBoundingClientRect()).filter((r) => r.right > box.x && r.left < box.x + box.width && r.bottom > box.y && r.top < box.y + box.height).length,
    arrow ?? { x: 0, y: 0, width: 1e4, height: 1e4 },
  );
  expect(covering).toBe(0);
  await expect(map.getByText(/ s$/)).toHaveCount(0);
  await page.mouse.move(2, 2);
  await expectCapture(page, 'la-semaine-lecteur.png', test.info());
});

test('dans le lecteur, mes passages restent à droite et s’enchaînent sans fermer', async ({ page }) => {
  await openWeek(page);
  await page.getByRole('button', { name: /^Voir la vidéo du passage/ }).nth(12).click();
  const dialog = page.getByRole('dialog');
  const list = dialog.getByRole('list', { name: 'Mes passages' });
  const opened = list.locator('li[aria-current="true"]');
  await expect(opened).toHaveCount(1);
  await expect(opened).toBeInViewport();
  // Aucune ligne coupée en haut ni en bas de la liste.
  const cut = () => list.evaluate((ul) => {
    const box = ul.getBoundingClientRect();
    return [...ul.children].map((li) => li.getBoundingClientRect()).filter((r) => (r.top < box.top - 1 && r.bottom > box.top + 5) || (r.bottom > box.bottom + 1 && r.top < box.bottom - 5)).length;
  });
  await expect.poll(cut).toBe(0);
  const first = await opened.innerText();
  expect(await layoutProblems(page)).toEqual([]);
  await list.getByRole('button').nth(11).click();
  await expect(dialog).toBeVisible();
  await expect(opened).toHaveCount(1);
  expect(await opened.innerText()).not.toBe(first);
});

test('un clic sur mon meilleur chrono ouvre ce tour ; le tour moyen et une course sans vidéo ne se cliquent pas', async ({ page }) => {
  await openWeek(page);
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  await expect(chart.getByRole('button')).toHaveCount(7);
  await chart.getByRole('button').first().click();
  const dialog = page.getByRole('dialog', { name: 'Mon meilleur tour, 1:45.229' });
  await expect(dialog).toContainText('tour 3');
  const video = dialog.locator('video');
  await expect(video).toHaveAttribute('src', /rf_1600_oulton_park2\/course_entiere\.webm$/);
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThanOrEqual(5.9);
});

/**
 * Je suis revenu à Oulton Park : la même semaine, ses trois premières courses courues en septembre, telle que le
 * serveur la rend pour toutes mes semaines sur ce circuit (`visits`). `between` : d'autres semaines entre les deux, par
 * leur nombre de courses, à partir du 6 octobre.
 */
async function openReturn(page: Page, { from = '#/semaine/180-163', between = [] }: { from?: string; between?: number[] } = {}): Promise<void> {
  const september = { year: 2026, season: 4, week: 2, start: '2026-09-22', end: '2026-09-28' };
  const december = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
  const gathered = () => {
    const text = read('week.json').toString().replaceAll('2026-12-16T22:25:16', '2026-09-23T22:25:16').replaceAll('2026-12-19T14:13:05', '2026-09-26T14:13:05').replaceAll('2026-12-19T14:48:27', '2026-09-26T14:48:27');
    const view = JSON.parse(text) as WeekMontage & { key: string; visits: unknown };
    const { courses } = view.week.evolution;
    const weather = JSON.parse(read('week-weather.json').toString()) as Record<string, unknown>;
    const races = courses.map((race) => race.course);
    for (const race of courses) Object.assign(race, bestLapVideo(race.course));
    const added = between.map((count, i) => {
      const start = new Date(Date.UTC(2026, 9, 6 + 7 * i)).toISOString().slice(0, 10);
      const ids = Array.from({ length: count }, (_, race) => `${start}-${race}`);
      const [base] = courses;
      if (base) courses.push(...ids.map((course) => ({ ...base, course, date: `${start}T20:00:00` })));
      for (const id of ids) weather[id] = Object.values(weather)[0];
      return { season_week: { ...september, week: 4 + i, start, end: start }, races: ids };
    });
    const gap = (gap_s: number, sure = false) => ({ gap_s, sure });
    return {
      ...view,
      key: '180-163',
      weather,
      visits: {
        weeks: [
          { season_week: september, races: races.slice(0, 3) },
          ...added,
          { season_week: december, races: races.slice(3) },
        ],
        // Les écarts de ces passages, comme les calcule le serveur ; ici, deux dépassent le hasard.
        since_last: { V1: gap(-0.172, true), V2: gap(-0.124), V3: gap(-0.036), V4: gap(-0.098), V5: gap(-0.11), V7: gap(-0.228, true) },
      },
    };
  };
  await page.route('**/api/settings', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ values: { video_lead_s: 5 } }) }));
  await page.route('**/api/weeks', (route) => {
    const list = JSON.parse(read('weeks.json').toString()) as { weeks: object[] };
    const [recent, other] = list.weeks;
    const here = { combo: '180-163', visits: 2 };
    const weeks = [{ ...recent, ...here }, other, { ...recent, ...here, key: '6400-1_180-163', season_week: september, from: '2026-09-23T22:25:16', to: '2026-09-26T14:48:27', races: 3 }];
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...list, weeks }) });
  });
  await page.route('**/api/weeks/*', (route) => {
    const key = decodeURIComponent(route.request().url().split('/').at(-1) ?? '');
    const single = { ...(JSON.parse(read('week.json').toString()) as object), weather: {}, visits: null, key };
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(key === '180-163' ? gathered() : single) });
  });
  await page.route('**/media/**', (route) => fulfillVideo(route, read('clip.webm')));
  await page.goto(`/${from}`);
  await expect(page.getByRole('button', { name: `Mes ${String(2 + between.length)} semaines ici` })).toBeVisible();
  await loadFonts(page);
}

test('de retour sur un circuit, mes semaines réunies : capture de référence, rien ne déborde', async ({ page }) => {
  await openReturn(page);
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'la-semaine-retour.png', test.info());
});

test('de retour sur un circuit, un bouton réunit mes semaines et ramène à celle d’où je viens', async ({ page }) => {
  await openReturn(page, { from: '#/semaine/6400-1_180-163' });
  const all = page.getByRole('button', { name: 'Mes 2 semaines ici' });
  await expect(all).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByRole('button', { name: 'Semaine : Saison 4, semaine 2' })).toBeVisible();
  await expectCapture(page, 'la-semaine-retour-bouton.png', test.info(), { fullPage: false });
  await all.click();
  await expect(page).toHaveURL(/semaine\/180-163$/);
  await expect(all).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('button', { name: 'Semaine', exact: true })).toBeVisible(); // aucune semaine choisie
  await all.click();
  await expect(page).toHaveURL(/semaine\/6400-1_180-163$/);
  await expect(page.getByRole('heading', { name: 'Moment de la semaine' })).toBeVisible();
});

test('sur un circuit où je ne suis pas revenu, rien ne change', async ({ page }) => {
  await openWeek(page);
  await expect(page.getByRole('button', { name: /semaines ici$/ })).toHaveCount(0);
});

test('mes semaines réunies : seuls les virages qui ont nettement changé ont un écart, mes plus beaux dépassements seulement', async ({ page }) => {
  await openReturn(page);
  const map = page.getByRole('img', { name: /^Carte du circuit/ });
  const corner = (name: RegExp) => map.getByRole('button', { name });
  await expect(page.getByRole('heading', { name: 'Mes virages depuis le 22 septembre 2026' })).toBeVisible();
  const lodge = corner(/^Lodge : −0,23\s?s par passage depuis le 22 septembre 2026$/);
  await expect(lodge).toHaveAttribute('data-tone', 'gain');
  await expect(lodge.locator('text')).toHaveText(['7', /^−0,23/]);
  // Le hasard suffit à l'expliquer : le numéro seul, l'écart au survol.
  const cascades = corner(/^Cascades : −0,12\s?s par passage depuis le 22 septembre 2026, peut-être le hasard$/);
  await expect(cascades).toHaveAttribute('data-tone', 'neutral');
  await expect(cascades.locator('text')).toHaveText(['2']);
  await expect(corner(/^Druids : trop peu de passages à comparer$/).locator('text')).toHaveText(['6']);
  // Le virage ouvert d'emblée est l'un de ceux qui ont changé.
  await expect(page.getByRole('heading', { name: 'Mes passages à Old Hall, du meilleur au pire' })).toBeVisible();
  await expect(map.getByRole('button', { name: /voir la vidéo$/ })).toHaveCount(2);
  await expect(page.getByRole('list', { name: 'Légende de la carte' }).getByRole('listitem')).toHaveText(['mes plus beaux dépassements']);
  await page.getByRole('button', { name: /^Mes plus belles actions/ }).click();
  await expect(page.getByRole('dialog', { name: 'Mes plus belles actions' })).toBeVisible();
});

test('mes chronos de plusieurs semaines : la courbe s’interrompt, les courses repartent de 1', async ({ page }) => {
  await openReturn(page);
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  await expect(chart.locator('[class*="_groupLabel_"]')).toHaveText(['22 septembre 2026', '15 décembre 2026']);
  await expect(chart.locator('[class*="_xTick_"]')).toHaveText(['1', '2', '3', '1', '2', '3', '4', '5']);
  await expect(chart.locator('polyline')).toHaveCount(4); // deux courbes, chacune en deux morceaux
  await expect(chart.getByRole('rowheader', { name: 'Course 1, 15 décembre 2026' })).toHaveCount(1);
});

test('avec beaucoup de courses, chronos et météo se lisent au survol, et la page ne s’allonge pas', async ({ page }) => {
  await openReturn(page, { between: [32] });
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  await expect(chart.locator('[class*="_groupLabel_"]')).toHaveText(['22 septembre 2026', '6 octobre 2026', '15 décembre 2026']);
  await expect(chart.locator('[class*="_pointValue_"]')).toHaveCount(0);
  await expect(chart.locator('svg [class*="_xRow_"]')).toHaveCount(0);
  expect(await layoutProblems(page)).toEqual([]);
  // Le tableau des lecteurs d'écran, plus haut que la carte, n'ajoute pas de vide sous la page.
  const [height, bottom] = await Promise.all([page.evaluate(() => document.documentElement.scrollHeight), chart.evaluate((f) => f.getBoundingClientRect().bottom + window.scrollY)]);
  expect(height - bottom).toBeLessThan(80);
  // Le survol donne la course, sa semaine, ses chronos et sa météo ; un clic ouvre mon meilleur tour, comme sur sa valeur écrite.
  const plot = chart.locator('[class*="_hit_"]');
  await plot.hover({ position: { x: 4, y: 60 } });
  await expect(chart.getByRole('status')).toHaveText(/^Course 1, 22 septembre 20261:47\.047Meilleur tour1:47\.674Tour moyenQuelques nuages7\s?km\/h19°19°$/);
  await plot.click({ position: { x: 4, y: 60 } });
  await expect(page.getByRole('dialog', { name: 'Mon meilleur tour, 1:47.047' })).toBeVisible();
});

test('avec beaucoup de semaines, celle dont la date n’a pas la place se lit au survol', async ({ page }) => {
  await openReturn(page, { between: Array.from({ length: 10 }, () => 1) });
  const chart = page.getByRole('figure', { name: 'Mes chronos, course par course' });
  await chart.getByRole('group', { name: /^Mes chronos, course par course\. Flèches/ }).focus();
  for (let race = 1; race <= 4; race++) await page.keyboard.press('ArrowRight');
  await expect(chart.getByRole('status')).toContainText('Course 1, 6 octobre 2026');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: /^Mon meilleur tour/ })).toBeVisible();
});
