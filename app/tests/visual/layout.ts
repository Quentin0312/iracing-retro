import path from 'node:path';
import { expect, type Locator, type Page, type TestInfo } from '@playwright/test';

/**
 * Capture comparée à sa référence. Les références sont produites par la CI (le rendu du texte dépend
 * de la machine) : la comparaison ne se fait donc qu'en CI. En local, la capture est seulement écrite
 * dans test-results/captures/ pour être regardée.
 */
export async function expectCapture(target: Page | Locator, name: string, info: TestInfo): Promise<void> {
  const options = 'goto' in target ? { fullPage: true } : {};
  // Toutes les polices embarquées chargées avant la capture : Inter est découpée par plages de
  // caractères, chargées à la demande ; sans cela un texte pouvait être capturé tantôt dans la police
  // de secours, tantôt dans la bonne, d'un passage de CI à l'autre.
  const page = 'goto' in target ? target : target.page();
  await page.evaluate(async () => {
    await Promise.all([...document.fonts].map((face) => face.load().catch(() => face)));
    await document.fonts.ready;
    // Mise en page refaite de zéro une fois les polices là : le texte des listes déroulantes
    // (<select>) gardait parfois sa place calculée avec la police de secours, 1 px plus haut ou plus
    // bas selon la vitesse de la machine (« Mes courses » : 393 pixels de différence d'un passage à l'autre).
    const root = document.documentElement;
    root.style.display = 'none';
    void root.offsetHeight;
    root.style.removeProperty('display');
    void root.offsetHeight;
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  if (process.env['CI']) {
    await expect(target).toHaveScreenshot(name, options);
    return;
  }
  const file = path.join(info.project.outputDir, 'captures', name.replace('.png', `-${info.project.name}.png`));
  await target.screenshot({ ...options, path: file, animations: 'disabled' });
}

/** Contrôles de mise en page valables pour toute page de l'appli. */
export async function layoutProblems(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const problems: string[] = [];
    const describe = (element: Element) =>
      `<${element.tagName.toLowerCase()}> « ${(element.textContent ?? '').trim().slice(0, 40)} »`;

    if (document.documentElement.scrollWidth > window.innerWidth) {
      problems.push(`la page déborde en largeur (${document.documentElement.scrollWidth} px pour ${window.innerWidth} px)`);
    }
    const hidden = (element: Element) => {
      const box = element.getBoundingClientRect();
      return box.width <= 1 || box.height <= 1;
    };
    for (const element of document.querySelectorAll('body *')) {
      const ownText = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim());
      if (!ownText || hidden(element) || element.closest('[class*="srOnly"]')) continue;
      const style = getComputedStyle(element);
      // Les polices embarquées couvrent le latin et la ponctuation ; tout autre caractère (flèche, symbole)
      // serait dessiné avec une police du système, différente d'une machine à l'autre : utiliser Icon.
      const foreign = (element.textContent ?? '').match(/[^\s\u0020-\u00ff\u0152\u0153\u2000-\u206f\u20ac\u2212]/);
      if (foreign) problems.push(`caractère « ${foreign[0]} » absent des polices embarquées : ${describe(element)}`);
      if (parseFloat(style.fontSize) < 11) problems.push(`texte de moins de 11 px : ${describe(element)}`);
      const box = element.getBoundingClientRect();
      // Dans une zone qui défile en largeur (la frise d'une course), le texte se rejoint en faisant défiler.
      let inScroller = false;
      for (let parent = element.parentElement; parent && !inScroller; parent = parent.parentElement) {
        const overflow = getComputedStyle(parent).overflowX;
        inScroller = (overflow === 'auto' || overflow === 'scroll') && parent.scrollWidth > parent.clientWidth;
      }
      if (box.right > window.innerWidth + 1 && !inScroller) problems.push(`texte hors de l'écran : ${describe(element)}`);
      if (element instanceof HTMLElement && element.scrollWidth > element.clientWidth + 1 && style.overflowX !== 'visible' && style.overflowX !== 'auto') {
        problems.push(`texte coupé : ${describe(element)}`);
      }
    }
    // Un libellé de carte, d'en-tête de tableau ou de chiffre tient sur une ligne.
    for (const element of document.querySelectorAll('h2, h3, th, [class*="label"]')) {
      if (hidden(element)) continue;
      const style = getComputedStyle(element);
      const lineHeight = parseFloat(style.lineHeight) || 20;
      const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom) + parseFloat(style.borderBottomWidth);
      if (element.getBoundingClientRect().height - padding > lineHeight * 1.9) problems.push(`libellé sur plusieurs lignes : ${describe(element)}`);
    }
    // Les libellés d'un axe ne se chevauchent pas.
    for (const svg of document.querySelectorAll('figure svg')) {
      for (const selector of ['[class*="xTick"]', '[class*="yTick"]']) {
        const boxes = [...svg.querySelectorAll(selector)].map((tick) => tick.getBoundingClientRect());
        boxes.forEach((a, i) => {
          const b = boxes[i + 1];
          if (b && a.right > b.left && a.bottom > b.top && b.bottom > a.top) problems.push(`graduations qui se chevauchent dans « ${svg.getAttribute('aria-labelledby') ?? ''} »`);
        });
      }
    }
    return problems;
  });
}
