import path from 'node:path';
import { expect, type Locator, type Page, type TestInfo } from '@playwright/test';

/**
 * La page dans son état final, avant une capture ou une mesure :
 * - toutes les polices embarquées sont chargées : Inter est découpée par plages de caractères, chargées à la demande.
 *   La police de secours est plus large : un écart de la carte paraissait toucher un repère (« La semaine ») ;
 * - la carte et les graphiques se sont redessinés à leur vraie largeur (ResizeObserver) : mesurée trop étroite à
 *   l'ouverture, la carte avait un instant des traits de virage qui coupent la piste.
 */
export async function loadFonts(page: Page): Promise<void> {
  await page.evaluate(async () => {
    await Promise.all([...document.fonts].map((face) => face.load().catch(() => face)));
    await document.fonts.ready;
    // Une image pour la mesure, une pour le nouveau dessin, puis la main rendue à React s'il finit après elle.
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(resolve, 0))));
  });
}

/**
 * Capture comparée à sa référence. Les références sont produites par la CI (le rendu du texte dépend
 * de la machine) : la comparaison ne se fait donc qu'en CI. En local, la capture est seulement écrite
 * dans test-results/captures/ pour être regardée.
 *
 * Un menu ouvert se capture avec `fullPage: false` : pour prendre toute la page, Playwright agrandit la
 * fenêtre, et le menu, replacé à ce moment-là, est dessiné une fraction de pixel plus loin une fois sur deux.
 */
export async function expectCapture(target: Page | Locator, name: string, info: TestInfo, { fullPage = true } = {}): Promise<void> {
  const options = 'goto' in target ? { fullPage } : {};
  const page = 'goto' in target ? target : target.page();
  await loadFonts(page);
  await page.evaluate(async () => {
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
  const emptyFrames = await watchEmptyFrames(page);
  if (process.env['CI']) {
    await expect(target).toHaveScreenshot(name, options);
    expect(await emptyFrames(), `${name} : contenu écrasé dans un cadre vide`).toEqual([]);
    // Le texte affiché, à côté de l'image : le diff de la PR montre chaque mot ajouté à l'écran.
    if (target === page) expect(`${(await visibleTexts(page)).join('\n')}\n`).toMatchSnapshot(name.replace('.png', '.txt'));
    return;
  }
  const file = path.join(info.project.outputDir, 'captures', name.replace('.png', `-${info.project.name}.png`));
  await target.screenshot({ ...options, path: file, animations: 'disabled' });
  expect(await emptyFrames(), `${name} : contenu écrasé dans un cadre vide`).toEqual([]);
}

/**
 * Surveille la page pendant une capture, image par image, et rend ce qui y est écrasé : une vidéo ou un dessin de
 * taille nulle, un texte dans un cadre de taille nulle qui le coupe. Rien d'autre ne le voit quand la référence se
 * régénère : l'image vide devient la référence, et les textes gardent leur ligne dans le `.txt` (PR 98). L'échec
 * tombe avant le commit des captures, et vaut donc aussi pour `--update-snapshots`.
 * Playwright change la taille de la fenêtre pour prendre toute la page : seules comptent les images à la bonne largeur.
 */
async function watchEmptyFrames(page: Page): Promise<() => Promise<string[]>> {
  const watch = await page.evaluateHandle((expectedWidth) => {
    const found = new Set<string>();
    const isEmpty = (element: Element) => {
      const box = element.getBoundingClientRect();
      return box.width < 1 || box.height < 1;
    };
    const isShown = (element: Element) => element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    const look = () => {
      if (window.innerWidth !== expectedWidth) return;
      for (const media of document.querySelectorAll('video, img, canvas, svg')) {
        if (isShown(media) && isEmpty(media)) found.add(`<${media.tagName.toLowerCase()}> ${media.getAttribute('aria-label') ?? media.parentElement?.className ?? ''}`);
      }
      for (const frame of document.querySelectorAll('body *')) {
        if (!isEmpty(frame) || !frame.textContent?.trim() || getComputedStyle(frame).overflowX === 'visible' || !isShown(frame)) continue;
        found.add(`<${frame.tagName.toLowerCase()}> « ${frame.textContent.trim().slice(0, 40)} »`);
      }
    };
    let next = 0;
    const loop = () => {
      look();
      next = requestAnimationFrame(loop);
    };
    loop();
    return {
      stop: () => {
        cancelAnimationFrame(next);
        look();
        return [...found];
      },
    };
  }, page.viewportSize()?.width ?? 0);
  return () => watch.evaluate((watching) => watching.stop());
}

/** Chaque texte visible de la page, dans l'ordre où il est écrit ; les bulles d'aide n'y sont pas. */
async function visibleTexts(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const texts: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const text = (walker.currentNode.textContent ?? '').replace(/\s+/g, ' ').trim();
      const element = walker.currentNode.parentElement;
      if (!text || !element || element.closest('script, style, title, desc, option, [role="tooltip"], [class*="srOnly"]')) continue;
      if (element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) texts.push(text);
    }
    return texts;
  });
}

/**
 * Textes déjà acceptés par Quentin où une valeur reste au milieu de mots. En ajouter un ici est un choix
 * à dire dans la PR ; d'abord essayer icône, valeur, unité, et le détail au survol (InfoTip).
 */
const ACCEPTED_VALUES_IN_WORDS = ['Face aux pilotes de mon niveau', ' depuis le ', ' à copier vers ', 'Copie · '];

/** Contrôles de mise en page valables pour toute page de l'appli. */
export async function layoutProblems(page: Page): Promise<string[]> {
  await loadFonts(page);
  return page.evaluate((acceptedValuesInWords) => {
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
      const foreign = (element.textContent ?? '').match(/[^\s\u0020-\u024f\u2000-\u206f\u20ac\u2212]/);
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
    // Un tableau plus large que son cadre est coupé à droite, même s'il se fait défiler : rien ne le dit à l'œil.
    for (const table of document.querySelectorAll('table')) {
      const frame = table.parentElement;
      if (frame && !hidden(table) && !table.closest('[class*="srOnly"]') && frame.scrollWidth > frame.clientWidth + 1) {
        problems.push(`tableau coupé à droite (${frame.scrollWidth} px pour ${frame.clientWidth} px) : ${describe(table)}`);
      }
    }
    // Une information ne s'affiche pas en phrase : une valeur et son unité ne se lisent pas au milieu de mots
    // (« Vent annoncé 18 km/h du nord-ouest », refusé le 22/12). Icône, valeur, unité ; le reste au survol.
    const valueWithUnit = /[+\-\u2212]?\d+(?:[.,]\d+)?\s?(?:km\/h|m\/s|°C|°|%|km|Go|s)(?![A-Za-zÀ-ÿ])/g;
    for (const element of document.querySelectorAll('body *')) {
      const ownText = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim());
      if (!ownText || hidden(element) || element.closest('h1, h2, h3, button, label, select, li, [role="dialog"], [role="tooltip"], [class*="srOnly"]')) continue;
      const text = (element.textContent ?? '').replace(/\s+/g, ' ').trim();
      const words = text.replace(valueWithUnit, ' ').match(/[A-Za-zÀ-ÿ]{2,}/g) ?? [];
      if (text.search(valueWithUnit) >= 0 && words.length > 0 && !acceptedValuesInWords.some((accepted) => text.includes(accepted))) {
        problems.push(`valeur écrite dans une phrase (icône + valeur + unité, détail au survol) : ${describe(element)}`);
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
    // Sur la carte du circuit, le trait d'un virage ne coupe jamais la piste : on croirait le virage là où il la coupe.
    for (const track of document.querySelectorAll<SVGPathElement>('svg > [class*="asphalt"]')) {
      const map = track.ownerSVGElement;
      const toScreen = track.getScreenCTM();
      if (!map || !toScreen) continue;
      const halfWidth = (parseFloat(track.getAttribute('stroke-width') ?? '0') * toScreen.a) / 2;
      const length = track.getTotalLength();
      const onTrack = Array.from({ length: 1000 }, (_, i) => track.getPointAtLength((length * i) / 1000).matrixTransform(toScreen));
      for (const link of map.querySelectorAll<SVGLineElement>('line[class*="cornerLink"]')) {
        const matrix = link.getScreenCTM();
        if (!matrix) continue;
        const a = new DOMPoint(link.x1.baseVal.value, link.y1.baseVal.value).matrixTransform(matrix);
        const b = new DOMPoint(link.x2.baseVal.value, link.y2.baseVal.value).matrixTransform(matrix);
        const cut = Array.from({ length: 41 }, (_, i) => ({ x: a.x + ((b.x - a.x) * i) / 40, y: a.y + ((b.y - a.y) * i) / 40 }))
          .some((p) => onTrack.some((t) => Math.hypot(t.x - p.x, t.y - p.y) < halfWidth));
        if (cut) problems.push(`trait de virage qui coupe la piste : « ${link.parentElement?.querySelector('title')?.textContent ?? ''} »`);
      }
    }
    return problems;
  }, ACCEPTED_VALUES_IN_WORDS);
}
