import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems } from './layout';

// Version de l'appli et mise à jour, à droite de la barre du haut (choix de Quentin du 21/12).
// Le pont de la fenêtre Electron (window.iretro, electron/preload.cts) est imité ; la page derrière est
// « Mes courses » sur ses données de test (fixtures/courses.json).
const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const read = (name: string) => readFileSync(path.join(fixtures, name));

type Bridge = { status: string; current: string; next?: string; percent?: number; message?: string };

async function openWithUpdate(page: Page, state: Bridge, analysisRunning = false): Promise<{ installs: () => Promise<number> }> {
  await page.addInitScript((initial: Bridge) => {
    const w = window as unknown as { iretro: unknown; __installs: number };
    w.__installs = 0;
    w.iretro = {
      updates: {
        state: () => Promise.resolve(initial),
        install: () => {
          w.__installs += 1;
          return Promise.resolve(null);
        },
        onChange: () => () => undefined,
      },
    };
  }, state);
  await page.clock.setFixedTime(new Date('2026-12-20T10:00:00'));
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body: read('courses.json') }));
  await page.route('**/api/analyses', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ running: analysisRunning ? { id: 'course' } : null }) }),
  );
  await page.route('**/media/**', (route) => route.fulfill({ contentType: 'video/webm', body: read('clip.webm') }));
  await page.goto('/#/courses');
  await page.evaluate(() => document.fonts.ready);
  await expect(page.getByText(`Version ${state.current}`)).toBeVisible();
  return { installs: () => page.evaluate(() => (window as unknown as { __installs: number }).__installs) };
}

test('la version installée se lit à droite de la barre, sans bouton quand tout est à jour', async ({ page }) => {
  await openWithUpdate(page, { status: 'idle', current: '0.1.57' });
  await expect(page.getByRole('button', { name: /^Mettre à jour/ })).toHaveCount(0);
  expect(await layoutProblems(page)).toEqual([]);
});

test('une version prête : le bouton dit vers quelle version et l’installe', async ({ page }) => {
  const { installs } = await openWithUpdate(page, { status: 'ready', current: '0.1.57', next: '0.1.58' });
  const button = page.getByRole('button', { name: 'Mettre à jour vers 0.1.58' });
  await expect(button).toBeEnabled();
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2));
  await expectCapture(page, 'mise-a-jour.png', test.info());
  expect(await layoutProblems(page)).toEqual([]);
  await button.click();
  expect(await installs()).toBe(1);
});

test('pendant le téléchargement, la barre dit la version et où elle en est', async ({ page }) => {
  await openWithUpdate(page, { status: 'downloading', current: '0.1.57', next: '0.1.58', percent: 42 });
  await expect(page.getByRole('progressbar', { name: 'Téléchargement de la version 0.1.58' })).toHaveAttribute('aria-valuenow', '42');
  await expect(page.getByRole('button', { name: /^Mettre à jour/ })).toHaveCount(0);
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2));
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'mise-a-jour-telechargement.png', test.info());
});

test('un échec de mise à jour se voit, le détail au survol', async ({ page }) => {
  await openWithUpdate(page, { status: 'error', current: '0.1.57', message: 'net::ERR_INTERNET_DISCONNECTED' });
  await expect(page.getByText('Mise à jour échouée')).toBeVisible();
  await expect(page.getByText('ERR_INTERNET')).toHaveCount(0);
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every((v) => v.readyState >= 2));
  expect(await layoutProblems(page)).toEqual([]);
  await expectCapture(page, 'mise-a-jour-echec.png', test.info());
});

test('pendant une analyse, le bouton gris dit pourquoi il attend', async ({ page }) => {
  await openWithUpdate(page, { status: 'ready', current: '0.1.57', next: '0.1.58' }, true);
  await expect(page.getByRole('button', { name: 'Après l’analyse' })).toBeDisabled();
});

test('dans un navigateur (sans la fenêtre de l’appli), rien n’est montré', async ({ page }) => {
  await page.route('**/api/races', (route) => route.fulfill({ contentType: 'application/json', body: read('courses.json') }));
  await page.goto('/#/courses');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Mes courses');
  await expect(page.getByText(/^Version /)).toHaveCount(0);
});
