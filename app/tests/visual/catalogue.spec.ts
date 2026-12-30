import { expect, test, type Page } from '@playwright/test';
import { expectCapture, layoutProblems, loadFonts } from './layout';

// Deux filets : des captures comparées à une référence (tout changement visuel se voit dans la PR),
// et des contrôles de mise en page qui ne dépendent pas des pixels (débordement, texte trop petit,
// libellé coupé). Les deux tournent en 1280 × 1024 et en 1920 × 1080.

async function openCatalogue(page: Page): Promise<void> {
  await page.goto('/#/catalogue');
  await loadFonts(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Catalogue des composants');
  await expect(page.locator('figure svg').first()).toBeVisible();
}

test('le catalogue correspond à sa capture de référence', async ({ page }) => {
  await openCatalogue(page);
  await expectCapture(page, 'catalogue.png', test.info());
});

test('mise en page : rien ne déborde, rien de trop petit, aucun libellé coupé', async ({ page }) => {
  await openCatalogue(page);
  expect(await layoutProblems(page)).toEqual([]);
  for (const period of ['Semaine', 'Année', 'Tout']) {
    await page.getByRole('group', { name: 'Période' }).getByRole('button', { name: period, exact: true }).click();
    expect(await layoutProblems(page), `période ${period}`).toEqual([]);
  }
});

test('graphique : la valeur de chaque point se lit au survol et au clavier', async ({ page }) => {
  await openCatalogue(page);
  const chart = page.getByRole('group', { name: /^Mon tour moyen face au vainqueur/ });
  const box = await chart.boundingBox();
  if (!box) throw new Error('graphique introuvable');
  await page.mouse.move(box.x + box.width - 20, box.y + box.height / 2);
  const tooltip = chart.getByRole('status');
  await expect(tooltip).toContainText('18 déc. 2026');
  await expect(tooltip).toContainText('1:32.220');
  await expect(tooltip).toContainText('Vainqueur');
  await expectCapture(chart, 'graphique-survol.png', test.info());

  await page.mouse.move(0, 0);
  await chart.focus();
  await page.keyboard.press('ArrowLeft');
  await expect(tooltip).toContainText('18 déc. 2026');
  await page.keyboard.press('ArrowLeft');
  await expect(tooltip).toContainText('16 déc. 2026');
  await page.keyboard.press('Escape');
  await expect(tooltip).toBeHidden();
});

test('graphique : ce qui est écrit près des points ne se recouvre jamais, même sur un écran de téléphone', async ({ page }) => {
  for (const width of [page.viewportSize()?.width ?? 1280, 390]) {
    await page.setViewportSize({ width, height: 1024 });
    await openCatalogue(page);
    const chart = page.getByRole('group', { name: /^Mon chrono face au vainqueur/ });
    const { labels, outside, overlaps } = await chart.evaluate((element) => {
      const room = element.getBoundingClientRect();
      const labels = [...element.querySelectorAll('[data-point-label]')].map((label) => ({ words: label.textContent, box: label.getBoundingClientRect() }));
      const meet = (a: DOMRect, b: DOMRect) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
      return {
        labels: labels.length,
        outside: labels.filter(({ box }) => box.left < room.left - 1 || box.right > room.right + 1).map(({ words }) => words),
        overlaps: labels.flatMap((a, i) => labels.slice(i + 1).filter((b) => meet(a.box, b.box)).map((b) => `${a.words} / ${b.words}`)),
      };
    });
    expect(labels, `largeur ${width}`).toBeGreaterThan(8);
    expect(outside, `largeur ${width}`).toEqual([]);
    expect(overlaps, `largeur ${width}`).toEqual([]);
  }
});

test('icône i : le détail s’ouvre au survol et reste dans l’écran', async ({ page }) => {
  await openCatalogue(page);
  const header = page.getByRole('columnheader', { name: /Écart au meilleur de la course/ });
  await header.getByRole('button', { name: 'Plus d’infos' }).hover();
  const bubble = page.getByRole('tooltip');
  await expect(bubble).toContainText('tous pilotes confondus');
  const box = await bubble.boundingBox();
  const viewport = page.viewportSize();
  expect(box && viewport && box.x >= 0 && box.x + box.width <= viewport.width).toBe(true);
  // La bulle n'est coupée par aucun conteneur (le tableau défile en largeur) : le point en son centre est bien elle.
  const onTop = await bubble.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    return element.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.bottom - 3)) || getComputedStyle(element).pointerEvents === 'none';
  });
  expect(onTop).toBe(true);
  const scrollBox = page.locator('table').first().locator('xpath=..');
  expect(await scrollBox.evaluate((element) => element.scrollHeight <= element.clientHeight)).toBe(true);
});

test('tableau : une ligne s’ouvre au clic et au clavier', async ({ page }) => {
  await openCatalogue(page);
  await page.getByRole('row', { name: /Ouvrir la course Spa-Francorchamps du 7 déc\./ }).click();
  await expect(page.getByText('Course ouverte : Spa-Francorchamps, 7 déc.')).toBeVisible();
  await page.getByRole('row', { name: /Ouvrir la course Oulton Park du 18 déc\./ }).press('Enter');
  await expect(page.getByText('Course ouverte : Oulton Park, 18 déc.')).toBeVisible();
});

test('les pages du menu s’ouvrent et retiennent l’adresse', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Mes courses');
  await page.getByRole('button', { name: 'Analyses' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Analyses');
  await expect(page).toHaveURL(/#\/analyses$/);
  expect(await layoutProblems(page)).toEqual([]);
});
