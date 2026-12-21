import { defineConfig } from '@playwright/test';

// Tests visuels : le catalogue des composants, aux deux tailles d'écran de Quentin.
// Ils tournent sur la build (vite preview). Les captures ne sont comparées qu'en CI (voir tests/visual/layout.ts).
export default defineConfig({
  testDir: 'tests/visual',
  outputDir: 'test-results',
  snapshotPathTemplate: '{testDir}/__screenshots__/{arg}-{projectName}{ext}',
  fullyParallel: true,
  forbidOnly: !!process.env['CI'],
  // En CI, un test qui échoue est relancé deux fois : un écart de rendu de quelques pixels d'une machine
  // à l'autre (anticrénelage, police chargée un instant trop tard) passe au deuxième essai, signalé « flaky »
  // dans le rapport. Un vrai changement échoue aux trois essais : la CI n'est pas moins stricte.
  retries: process.env['CI'] ? 2 : 0,
  reporter: process.env['CI'] ? [['list'], ['html', { open: 'never' }]] : 'list',
  expect: {
    // Tolérance minime : un libellé qui change ne touche que quelques centaines de pixels, il doit être vu.
    // Les références viennent de la même machine (workflow app-captures.yml), mais la première capture d'un
    // passage varie parfois de quelques dizaines de pixels (anticrénelage) : 100 pixels de marge.
    toHaveScreenshot: { maxDiffPixels: 100, animations: 'disabled' },
  },
  use: {
    baseURL: 'http://127.0.0.1:4173',
    locale: 'fr-FR',
    timezoneId: 'Europe/Paris',
    colorScheme: 'dark',
    reducedMotion: 'reduce',
    deviceScaleFactor: 1,
  },
  projects: [
    { name: '1280x1024', use: { viewport: { width: 1280, height: 1024 } } },
    { name: '1920x1080', use: { viewport: { width: 1920, height: 1080 } } },
  ],
  webServer: {
    command: 'npm run build && npm run preview -- --host 127.0.0.1',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: !process.env['CI'],
    timeout: 120_000,
  },
});
